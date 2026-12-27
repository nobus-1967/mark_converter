"""Settings, cache/temp files and Markdown conversion helpers."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

from mark_converter.constants import (
    CACHE_DIR,
    CONFIG_DIR,
    DEFAULT_THEME,
    LEGACY_THEME_FILE,
    SETTINGS_FILE,
    TEMP_HTML,
    THEMES,
)
from mark_converter.markdown_to_html5 import MarkdownToHTML
from mark_converter.markdown_to_txt import markdown_to_txt


def _read_config() -> dict:
    """Read settings.json as a dict, falling back to a legacy theme.json."""
    for path in (SETTINGS_FILE, LEGACY_THEME_FILE):
        with contextlib.suppress(OSError, ValueError, TypeError):
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    return {}


def _write_config(**updates) -> None:
    """Merge *updates* into settings.json, preserving mode and other settings."""
    with contextlib.suppress(OSError, TypeError, ValueError):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = _read_config()
        data.update(updates)
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        LEGACY_THEME_FILE.unlink(missing_ok=True)


def load_theme() -> str:
    """Load the saved appearance mode from settings.json."""
    name = str(_read_config().get("mode", DEFAULT_THEME)).lower()
    return name if name in THEMES else DEFAULT_THEME


def save_theme(name: str) -> None:
    """Save the current appearance mode."""
    _write_config(mode=name)


def apply_color_scheme(name: str) -> None:
    """Apply the ``light`` or ``dark`` GTK color scheme without deprecation warnings."""
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    settings = Gtk.Settings.get_default()
    scheme = getattr(Gtk, "InterfaceColorScheme", None)
    if scheme is not None and settings.find_property("gtk-interface-color-scheme"):
        settings.set_property(
            "gtk-interface-color-scheme",
            scheme.DARK if name == "dark" else scheme.LIGHT,
        )
    elif settings.find_property("gtk-application-prefer-dark-theme") is not None:
        settings.set_property("gtk-application-prefer-dark-theme", name == "dark")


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
