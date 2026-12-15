"""Theme persistence, temporary HTML files and Markdown conversion helpers."""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
from pathlib import Path

from mark_converter.constants import (
    CACHE_DIR,
    CONFIG_DIR,
    DEFAULT_THEME,
    TEMP_HTML,
    THEME_FILE,
    THEMES,
)
from mark_converter.markdown_to_html5 import MarkdownToHTML
from mark_converter.markdown_to_txt import markdown_to_txt


def _read_config() -> dict:
    """Read theme.json as a dict, falling back to an empty config."""
    with contextlib.suppress(OSError, ValueError, TypeError):
        data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {}


def _write_config(**updates) -> None:
    """Merge *updates* into theme.json, ignoring write failures."""
    with contextlib.suppress(OSError, TypeError, ValueError):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = _read_config()
        data.update(updates)
        THEME_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_theme() -> str:
    """Load the saved appearance mode from the theme config."""
    name = str(_read_config().get("mode", DEFAULT_THEME)).lower()
    return name if name in THEMES else DEFAULT_THEME


def save_theme(name: str) -> None:
    """Save the current appearance mode."""
    _write_config(mode=name)


def ensure_cache_dir() -> Path:
    """Create and return the Mark Converter cache directory."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR


def get_temp_html_path(current_file: Path | None) -> Path:
    """Return the temp HTML path used to render the current document.

    - No file opened: ``~/.cache/mark_converter/Temp.html``
    - File opened: ``<dir>/~<stem>.html`` (kept beside the source so that
      relative image links in the Markdown still resolve in WebKit)
    """
    if current_file is None:
        return ensure_cache_dir() / TEMP_HTML
    return current_file.parent / f"~{current_file.stem}.html"


def save_temp_html(html: str, current_file: Path | None) -> Path:
    """Save HTML content to the temp file and return its path."""
    path = get_temp_html_path(current_file)
    path.write_text(html, encoding="utf-8")
    return path


_converter: MarkdownToHTML | None = None


def get_converter() -> MarkdownToHTML:
    """Return the singleton MarkdownToHTML converter (lazy initialisation)."""
    global _converter
    if _converter is None:
        _converter = MarkdownToHTML()
    return _converter


def md_to_html(text: str, *, page_layout: str = "portrait") -> str:
    """Convert Markdown *text* to styled HTML5.

    ``page_layout`` is ``"portrait"`` (default) or ``"landscape"`` and selects
    the matching print CSS; every document embeds its styles. Empty input
    produces a styled blank page instead of an empty string.
    """
    converter = get_converter()
    html = converter.convert(text, page_layout=page_layout)
    if html:
        return html
    return converter.empty_document(page_layout)


def md_to_plain(text: str) -> str:
    """Convert Markdown *text* to plain text.

    This is a convenience wrapper around :func:`markdown_to_txt`.
    """
    return markdown_to_txt(text)


def render_temp_html(
    text: str, current_file: Path | None, *, page_layout: str = "portrait"
) -> Path:
    """Convert Markdown to HTML5 and write it to the viewer's temp file."""
    return save_temp_html(md_to_html(text, page_layout=page_layout), current_file)


def _pdf_html_path(output: Path, source_file: Path | None) -> Path:
    """Return a free temporary HTML path for Chromium PDF printing."""
    if source_file is None:
        directory, stem = output.parent, "document"
    else:
        directory, stem = source_file.parent.resolve(), source_file.stem
    path = directory / f"{stem}.html"
    if not path.exists():
        return path
    alternate = directory / f"~~{stem}.html"
    if alternate.exists():
        raise FileExistsError(f"Temporary HTML file already exists: {alternate}")
    return alternate


def md_to_pdf(
    text: str,
    path: str,
    *,
    source_file: Path | None = None,
    page_layout: str = "portrait",
) -> None:
    """Save Markdown *text* as PDF via a temporary HTML5 file printed by Chromium."""
    output = Path(path).resolve()
    html_path = _pdf_html_path(output, source_file)
    try:
        html_path.write_text(
            md_to_html(text, page_layout=page_layout), encoding="utf-8"
        )
        subprocess.run(
            [
                "chromium",
                "--headless",
                "--no-pdf-header-footer",
                f"--print-to-pdf={output}",
                str(html_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Chromium is required for PDF export") from exc
    except subprocess.CalledProcessError as exc:
        message = exc.stderr.strip() or exc.stdout.strip()
        raise RuntimeError(
            message or f"Chromium failed with code {exc.returncode}"
        ) from exc
    finally:
        html_path.unlink(missing_ok=True)


TOC_BEGIN_MARKER = "[TOC: Begin]: #"
TOC_END_MARKER = "[TOC: End]: #"
TOC_HEADING_LABEL = "Table of Contents"

_TOC_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_TOC_ID_RE = re.compile(r"\s*\{#[^{}]*\}\s*$")
_TOC_ID_TEXT_RE = re.compile(r"\{#([^{}]*)\}\s*$")
_AUTO_ID_RE = re.compile(r"h\d+-\d+")


def _find_toc_block(lines: list[str], fold_lead: bool = True) -> tuple[int, int] | None:
    """Return the ``[begin, end]`` line indices of the TOC block in *lines*.

    The block spans from the ``[TOC: Begin]: #`` marker to the ``[TOC: End]: #``
    marker plus its separating ``***`` rule and one following blank line. When
    *fold_lead* is set, one adjacent blank line before the marker is included
    too. Returns None when no marker pair is found.
    """
    begin = next(
        (i for i, ln in enumerate(lines) if ln.rstrip() == TOC_BEGIN_MARKER), None
    )
    if begin is None:
        return None
    if fold_lead and begin > 0 and not lines[begin - 1].strip():
        begin -= 1
    end = next(
        (
            i
            for i in range(begin + 1, len(lines))
            if lines[i].rstrip() == TOC_END_MARKER
        ),
        None,
    )
    if end is None:
        return None
    j = end + 1
    if j < len(lines) and not lines[j].strip():
        j += 1
    if j < len(lines) and lines[j].strip() == "***":
        end = j
        j += 1
        if j < len(lines) and not lines[j].strip():
            end = j
    return begin, end


def _process_headings(
    lines: list[str],
    refresh_auto: bool,
    skip: tuple[int, int] | None = None,
) -> tuple[list[tuple[int, str, str]], int | None]:
    """Assign heading IDs in-place and return TOC entries and the H1 anchor.

    Skips headings between *skip* (a ``(begin, end)`` line range, e.g. an
    existing TOC block). Level 1 headings get no ID and are not listed; the
    returned anchor is the line *after* the first Level 1 heading. Existing IDs
    are kept (and reused in TOC links); auto IDs ``#hX-Y`` are renumbered when
    *refresh_auto* is True.
    """
    counters: dict[int, int] = {}
    entries: list[tuple[int, str, str]] = []
    insert_idx: int | None = None
    in_fence = False
    for i, line in enumerate(lines):
        if skip is not None and skip[0] <= i <= skip[1]:
            continue
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _TOC_HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        if insert_idx is None and level == 1:
            insert_idx = i + 1
        if level < 2:
            continue
        counters[level] = counters.get(level, 0) + 1
        title = _TOC_ID_RE.sub("", m.group(2)).strip()
        existing = _TOC_ID_TEXT_RE.search(line)
        if existing is not None:
            hid = existing.group(1).strip() or f"h{level}"
            if refresh_auto and _AUTO_ID_RE.fullmatch(hid):
                hid = f"h{level}-{counters[level]}"
                lines[i] = _TOC_ID_RE.sub("", line) + f" {{#{hid}}}"
        else:
            hid = f"h{level}-{counters[level]}"
            lines[i] = line.rstrip() + f" {{#{hid}}}"
        entries.append((level, title, hid))
    return entries, insert_idx


def _toc_block_text(
    entries: list[tuple[int, str, str]], heading: str = TOC_HEADING_LABEL
) -> str:
    """Build the marked TOC block text (title, links, separator) for *entries*."""
    lines = [TOC_BEGIN_MARKER, "", f"## {heading} {{#toc}}", ""]
    for _, title, hid in entries:
        lines.append(f"- [{title}](#{hid})")
    lines.extend(["", TOC_END_MARKER, "", "***"])
    return "\n".join(lines)


def _insert_toc(
    lines: list[str],
    entries,
    anchor: int | None,
    heading: str | None = None,
) -> list[str]:
    """Insert the TOC block into *lines* after *anchor*, front matter or start.

    The block owns its blank padding (one line before the marker and one line
    after the ``***`` rule), so inserts and replacements are spacing-stable.
    """
    if not entries:
        return lines
    if anchor is None:
        if lines and lines[0].strip() == "---":
            closing = next(
                (i for i in range(1, len(lines)) if lines[i].strip() == "---"), None
            )
            anchor = closing + 1 if closing is not None else len(lines)
        else:
            anchor = 0
    block = _toc_block_text(entries, heading or TOC_HEADING_LABEL).split("\n")
    if anchor == 0:
        block.append("")
        lines[anchor:anchor] = block
        return lines
    block = [""] + block + [""]
    if anchor < len(lines) and not lines[anchor].strip():
        lines[anchor : anchor + 1] = block
    else:
        lines[anchor:anchor] = block
    return lines


def remove_toc(text: str) -> str:
    """Return *text* without the auto-generated table of contents block.

    Heading IDs are left untouched.
    """
    lines = text.split("\n")
    block = _find_toc_block(lines, fold_lead=False)
    if block is None:
        return text
    begin, end = block
    del lines[begin : end + 1]
    return "\n".join(lines)


def add_toc(text: str, heading: str | None = None) -> str:
    """Return *text* with a table of contents inserted after an existing one is removed.

    Level-2+ headings are assigned ``{#hX-Y}`` IDs (only when missing), and a
    ``## <heading> {#toc}`` block with ``- [Text](#hX-Y)`` links is inserted
    after the first Level 1 heading, else at the document start after any YAML
    front matter. *heading* defaults to ``Table of Contents``. The block is
    separated from the following text by ``***``.
    """
    lines = text.split("\n")
    block = _find_toc_block(lines)
    if block is not None:
        del lines[block[0] : block[1] + 1]
    entries, anchor = _process_headings(lines, refresh_auto=False)
    return "\n".join(_insert_toc(lines, entries, anchor, heading))


def regenerate_toc(text: str, heading: str | None = None) -> str:
    """Return *text* with the TOC rebuilt and auto ``#hX-Y`` headings renumbered.

    *heading* sets the ``## <heading> {#toc}`` title, defaulting to
    ``Table of Contents``.
    """
    lines = text.split("\n")
    block = _find_toc_block(lines)
    if block is not None:
        del lines[block[0] : block[1] + 1]
    entries, anchor = _process_headings(lines, refresh_auto=True)
    return "\n".join(_insert_toc(lines, entries, anchor, heading))


def add_heading_ids(text: str) -> str:
    """Return *text* with ``{#hX-Y}`` IDs added to level-2+ headings that lack one.

    The TOC block (if present) and Level 1 headings are left untouched.
    """
    lines = text.split("\n")
    skip = _find_toc_block(lines)
    _process_headings(lines, refresh_auto=False, skip=skip)
    return "\n".join(lines)
