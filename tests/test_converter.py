#!/usr/bin/env python3
"""Tests for Mark Converter 1.1.1 (GTK4 / WebKitGTK)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mark_converter.constants import (  # noqa: E402
    APP_ID,
    APP_NAME,
    CONVERT_FORMATS,
    DEFAULT_THEME,
    RELEASE,
    THEMES,
    VERSION,
)
from mark_converter.helpers import (  # noqa: E402
    get_temp_html_path,
    md_to_html,
    md_to_plain,
    render_temp_html,
)
from mark_converter.markdown_to_txt import markdown_to_txt  # noqa: E402
from mark_converter.pdf_printer import (  # noqa: E402
    PDF_PRINTER_CHOICES,
    _pdf_html_path,
    detect_pdf_printers,
    find_pdf_printer,
    first_installed_pdf_printer,
    load_pdf_printer,
    load_pdf_printer_command,
    md_to_pdf,
    pdf_printer_command,
    pdf_printer_title,
    resolve_pdf_printer,
    save_pdf_printer,
)
from mark_converter.window import (  # noqa: E402
    MENU_SECTIONS,
    conversion_settings,
)


class _IsolatedConfigMixin:
    """Point Mark Converter's config and cache dirs at a temporary directory."""

    def setUp(self):
        """Redirect config and cache dirs to a fresh temporary directory."""
        import mark_converter.helpers as mh

        self._orig = (
            mh.CONFIG_DIR,
            mh.SETTINGS_FILE,
            mh.LEGACY_THEME_FILE,
            mh.CACHE_DIR,
        )
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        mh.CONFIG_DIR = root / ".config"
        mh.SETTINGS_FILE = mh.CONFIG_DIR / "settings.json"
        mh.LEGACY_THEME_FILE = mh.CONFIG_DIR / "theme.json"
        mh.CACHE_DIR = root / ".cache"

    def tearDown(self):
        """Restore the original config and cache dirs."""
        import mark_converter.helpers as mh

        (
            mh.CONFIG_DIR,
            mh.SETTINGS_FILE,
            mh.LEGACY_THEME_FILE,
            mh.CACHE_DIR,
        ) = self._orig
        self._tmp.cleanup()


class TestAppMetadata(unittest.TestCase):
    """Check static application metadata."""

    def test_identity(self):
        """Name, id, version and release describe Mark Converter 1.1.1."""
        self.assertEqual(APP_NAME, "Mark Converter")
        self.assertEqual(APP_ID, "com.github.mark_converter")
        self.assertEqual(VERSION, "1.1.1")
        self.assertEqual(RELEASE, "2026.12")

    def test_themes(self):
        """Light and dark themes are available, light is the default."""
        self.assertEqual(THEMES, ("light", "dark"))
        self.assertEqual(DEFAULT_THEME, "light")


class TestThemeStorage(_IsolatedConfigMixin, unittest.TestCase):
    """Verify theme and printer persistence in ~/.config/mark_converter."""

    def test_round_trip(self):
        """A saved theme is restored on the next load."""
        from mark_converter.helpers import load_theme, save_theme

        self.assertEqual(load_theme(), DEFAULT_THEME)
        save_theme("dark")
        self.assertEqual(load_theme(), "dark")
        import mark_converter.helpers as mh

        self.assertEqual(
            json.loads(mh.SETTINGS_FILE.read_text(encoding="utf-8")), {"mode": "dark"}
        )

    def test_invalid_value_falls_back(self):
        """Unknown saved modes fall back to the default."""
        from mark_converter.helpers import load_theme, save_theme

        save_theme("blue")
        self.assertEqual(load_theme(), DEFAULT_THEME)

    def test_invalid_json_falls_back(self):
        """A malformed settings.json falls back to the default."""
        import mark_converter.helpers as mh

        mh.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        mh.SETTINGS_FILE.write_text("{broken", encoding="utf-8")
        self.assertEqual(mh.load_theme(), DEFAULT_THEME)

    def test_legacy_theme_json_is_migrated(self):
        """An existing theme.json is read and replaced by settings.json."""
        import mark_converter.helpers as mh

        mh.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        mh.LEGACY_THEME_FILE.write_text(json.dumps({"mode": "dark"}), encoding="utf-8")
        self.assertEqual(mh.load_theme(), "dark")
        save_pdf_printer("chromium", "chromium")
        self.assertFalse(mh.LEGACY_THEME_FILE.exists())
        self.assertEqual(
            json.loads(mh.SETTINGS_FILE.read_text(encoding="utf-8"))["mode"],
            "dark",
        )
        self.assertEqual(mh.load_theme(), "dark")


class TestTempHtml(_IsolatedConfigMixin, unittest.TestCase):
    """Verify temporary HTML files live in the configured cache/folder."""

    def test_path_without_file(self):
        """Without an opened file, Temp.html goes into the cache dir."""
        import mark_converter.helpers as mh

        expected = mh.CACHE_DIR / "Temp.html"
        self.assertEqual(get_temp_html_path(None), expected)

    def test_path_beside_source(self):
        """With an opened file, the temp HTML uses the ~<stem>.html name."""
        source = Path(tempfile.gettempdir()) / "notes.md"
        self.assertEqual(get_temp_html_path(source), source.parent / "~notes.html")

    def test_render_temp_html(self):
        """Rendering writes a full HTML5 document into the temp file."""
        import mark_converter.helpers as mh

        path = render_temp_html("# Hello\n\n**world**", None)
        self.assertEqual(path, mh.CACHE_DIR / "Temp.html")
        html = path.read_text(encoding="utf-8")
        self.assertIn("<!doctype html>", html)
        self.assertIn("<h1", html)
        self.assertIn("Hello", html)

    def test_render_beside_source(self):
        """The rendered temp file is created beside the source document."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "chapter.md"
            source.write_text("# Chapter", encoding="utf-8")
            path = render_temp_html(source.read_text(encoding="utf-8"), source)
            self.assertEqual(path, source.parent / "~chapter.html")
            self.assertTrue(path.exists())


class TestConversion(unittest.TestCase):
    """Verify Markdown conversion and the Convert... mapping."""

    def test_html_conversion(self):
        """Markdown becomes a styled HTML5 document."""
        html = md_to_html("# Title\n\nText with **bold**.")
        self.assertIn("<!doctype html>", html)
        self.assertIn("<style>", html)
        self.assertIn("Title", html)
        self.assertIn("<strong>bold</strong>", html)

    def test_landscape_layout(self):
        """Landscape conversion can be requested via page_layout."""
        portrait = md_to_html("text", page_layout="portrait")
        landscape = md_to_html("text", page_layout="landscape")
        self.assertNotEqual(portrait, landscape)

    def test_plain_conversion(self):
        """Plain-text export uses Mark Editor 1.1.1 TXT conversion rules."""
        source = "# Title\n\n**bold**"
        expected = "Title\n=====\n\nbold\n"
        self.assertEqual(markdown_to_txt(source), expected)
        self.assertEqual(md_to_plain(source), expected)

    def test_pdf_conversion(self):
        """PDF export prints through headless Chromium and removes its HTML."""
        if shutil.which("chromium") is None:
            self.skipTest("chromium is not installed")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "doc.md"
            source.write_text("# PDF\n\nHello", encoding="utf-8")
            out = Path(folder) / "doc.pdf"
            md_to_pdf(
                source.read_text(encoding="utf-8"),
                str(out),
                source_file=source,
                printer="chromium",
            )
            self.assertTrue(out.exists())
            self.assertTrue(out.read_bytes().startswith(b"%PDF"))
            self.assertFalse((Path(folder) / "doc.html").exists())

    def test_pdf_chromium_command(self):
        """PDF export uses headless Chromium without a header or footer."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "doc.md"
            source.write_text("# PDF", encoding="utf-8")
            out = Path(folder) / "doc.pdf"
            html_path = source.parent / "doc.html"
            with mock.patch("mark_converter.pdf_printer.subprocess.run") as run:
                md_to_pdf("# PDF", str(out), source_file=source, printer="chromium")
            self.assertEqual(
                run.call_args.args[0],
                [
                    "chromium",
                    "--headless",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={out.resolve()}",
                    str(html_path),
                ],
            )
            self.assertFalse(html_path.exists())

    def test_pdf_html_path_collision(self):
        """PDF export falls back to a ~~-prefixed HTML file when needed."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "doc.md"
            output = Path(folder) / "doc.pdf"
            primary = source.parent / "doc.html"
            primary.write_text("keep", encoding="utf-8")
            self.assertEqual(
                _pdf_html_path(output, source), source.parent / "~~doc.html"
            )
            (source.parent / "~~doc.html").write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                _pdf_html_path(output, source)

    def test_convert_formats(self):
        """HTML5 landscape is removed; PDF landscape remains."""
        self.assertEqual(
            list(CONVERT_FORMATS),
            [
                "HTML5 file (.html)",
                "Plain text file (.txt)",
                "PDF file portrait (.pdf)",
                "PDF file landscape (.pdf)",
            ],
        )

    def test_conversion_settings(self):
        """Each choice maps to the right extension and page layout."""
        expected = [
            (".html", "portrait"),
            (".txt", "portrait"),
            (".pdf", "portrait"),
            (".pdf", "landscape"),
        ]
        self.assertEqual(
            [conversion_settings(choice) for choice in CONVERT_FORMATS], expected
        )


class TestPDFPrinterConfig(_IsolatedConfigMixin, unittest.TestCase):
    """Verify PDF printer choice persistence and executable detection."""

    def test_first_choice_is_cef_pdf_printer(self):
        """CEF PDF Printer is listed first as the recommended backend."""
        self.assertEqual(
            PDF_PRINTER_CHOICES,
            (
                ("cef-pdf-printer", "CEF PDF Printer"),
                ("chromium", "Chromium"),
                ("google-chrome", "Google Chrome"),
            ),
        )
        self.assertEqual(pdf_printer_title("cef-pdf-printer"), "CEF PDF Printer")

    def test_default_unset_and_roundtrip(self):
        """Printer+command unset by default and persist alongside other settings."""
        import mark_converter.helpers as mh

        self.assertIsNone(load_pdf_printer())
        self.assertIsNone(load_pdf_printer_command())
        mh.save_theme("dark")
        save_pdf_printer("cef-pdf-printer", "cef-pdf-printer")
        self.assertEqual(load_pdf_printer(), "cef-pdf-printer")
        self.assertEqual(load_pdf_printer_command(), "cef-pdf-printer")
        self.assertEqual(mh.load_theme(), "dark")
        data = mh._read_config()
        self.assertEqual(data["pdf_printer"], "cef-pdf-printer")
        self.assertEqual(data["pdf_printer_command"], "cef-pdf-printer")

    def test_invalid_value_is_ignored(self):
        """Unknown saved printer names do not break startup."""
        import mark_converter.helpers as mh

        mh.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        mh.SETTINGS_FILE.write_text(
            json.dumps({"pdf_printer": "not-a-printer"}), encoding="utf-8"
        )
        self.assertIsNone(load_pdf_printer())
        save_pdf_printer("unknown", "unknown")
        self.assertIsNone(load_pdf_printer())

    def test_find_pdf_printer_probes_name_variants(self):
        """Distribution-specific binary names are resolved via shutil.which."""
        with (
            mock.patch(
                "mark_converter.pdf_printer.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/google-chrome-stable"
                    if name == "google-chrome-stable"
                    else None
                ),
            ),
            mock.patch("mark_converter.pdf_printer.Path.is_file", return_value=False),
        ):
            self.assertEqual(find_pdf_printer("google-chrome"), "google-chrome-stable")
            self.assertIsNone(find_pdf_printer("chromium"))
            self.assertIsNone(find_pdf_printer("cef-pdf-printer"))

    def test_resolve_pdf_printer_errors(self):
        """Missing configuration and missing executables produce actionable hints."""
        with self.assertRaisesRegex(RuntimeError, "Menu -> Configure PDF Printer"):
            resolve_pdf_printer()
        with mock.patch(
            "mark_converter.pdf_printer.find_pdf_printer", return_value=None
        ):
            with self.assertRaisesRegex(RuntimeError, "Chromium is not installed"):
                resolve_pdf_printer("chromium")
            with self.assertRaisesRegex(RuntimeError, "cef-pdf-printer"):
                resolve_pdf_printer("cef-pdf-printer")

    def test_resolve_repairs_stale_command_when_printer_still_installed(self):
        """A stale saved command name is repaired by detecting an installed name."""
        save_pdf_printer("chromium", "chromium-old-missing")
        with (
            mock.patch("mark_converter.pdf_printer._is_executable", return_value=False),
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer",
                return_value="chromium-browser",
            ),
        ):
            self.assertEqual(resolve_pdf_printer(), ("chromium", "chromium-browser"))
        self.assertEqual(load_pdf_printer_command(), "chromium-browser")

    def test_resolve_errors_when_saved_printer_was_removed(self):
        """A configured printer that is no longer installed gives an action hint."""
        save_pdf_printer("chromium", "chromium")
        with (
            mock.patch("mark_converter.pdf_printer._is_executable", return_value=False),
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer", return_value=None
            ),
            self.assertRaisesRegex(RuntimeError, "Menu -> Configure PDF Printer"),
        ):
            resolve_pdf_printer()

    def test_detect_and_first_installed(self):
        """Detection returns all keys and picks first installed in menu order."""
        with mock.patch(
            "mark_converter.pdf_printer.find_pdf_printer",
            side_effect=lambda key: "/usr/bin/chromium" if key == "chromium" else None,
        ):
            detected = detect_pdf_printers()
            self.assertEqual(
                list(detected), ["cef-pdf-printer", "chromium", "google-chrome"]
            )
            self.assertEqual(
                first_installed_pdf_printer(detected),
                ("chromium", "/usr/bin/chromium"),
            )

    def test_resolve_pdf_printer_returns_executable(self):
        """A configured and installed printer resolves to its executable."""
        save_pdf_printer("chromium", "chromium-browser")
        with mock.patch("mark_converter.pdf_printer._is_executable", return_value=True):
            self.assertEqual(resolve_pdf_printer(), ("chromium", "chromium-browser"))


class TestPDFPrinterCommands(unittest.TestCase):
    """Verify the command lines built for every supported PDF printer."""

    def test_cef_pdf_printer_keeps_headers_and_selects_orientation(self):
        """CEF PDF Printer gets only the orientation flag, no --no-header-footer."""
        output = Path("/tmp/opencode/out.pdf")
        html = Path("/tmp/opencode/out.html")
        self.assertEqual(
            pdf_printer_command(
                "cef-pdf-printer", "/usr/bin/cef-pdf-printer", output, html
            ),
            ["/usr/bin/cef-pdf-printer", str(html), str(output), "--portrait"],
        )
        self.assertEqual(
            pdf_printer_command(
                "cef-pdf-printer",
                "/usr/bin/cef-pdf-printer",
                output,
                html,
                "landscape",
            ),
            ["/usr/bin/cef-pdf-printer", str(html), str(output), "--landscape"],
        )

    def test_browser_printers_use_headless_args(self):
        """Chromium and Google Chrome use the headless --print-to-pdf invocation."""
        output = Path("/tmp/opencode/out.pdf")
        html = Path("/tmp/opencode/out.html")
        for printer, executable in (
            ("chromium", "/usr/bin/chromium"),
            ("google-chrome", "/usr/bin/google-chrome-stable"),
        ):
            self.assertEqual(
                pdf_printer_command(printer, executable, output, html),
                [
                    executable,
                    "--headless",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={output}",
                    str(html),
                ],
            )


class TestPDFConversion(_IsolatedConfigMixin, unittest.TestCase):
    """Verify the two-step HTML5-to-PDF export pipeline."""

    def setUp(self):
        """Create a source Markdown file and output path for each test."""
        super().setUp()
        self.directory = Path(tempfile.mkdtemp())
        self.source = self.directory / "report.md"
        self.source.write_text("# Hello", encoding="utf-8")
        self.output = self.directory / "report.pdf"
        self.html = self.directory / "report.html"

    def tearDown(self):
        """Remove the temporary test directory."""
        shutil.rmtree(self.directory, ignore_errors=True)
        super().tearDown()

    def test_md_to_pdf_uses_chromium_and_removes_temp_html(self):
        """Chromium prints a temporary landscape HTML file that is then deleted."""
        observed = {}

        def fake_run(args, **_kwargs):
            """Capture Chromium arguments and inspect the temporary HTML."""
            observed["args"] = args
            html_path = Path(args[-1])
            observed["html"] = html_path.read_text(encoding="utf-8")
            observed["exists"] = html_path.exists()
            return mock.MagicMock()

        with (
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer",
                return_value="/usr/bin/chromium",
            ),
            mock.patch(
                "mark_converter.pdf_printer.subprocess.run", side_effect=fake_run
            ) as run,
        ):
            md_to_pdf(
                "# Hello",
                str(self.output),
                source_file=self.source,
                page_layout="landscape",
                printer="chromium",
            )

        run.assert_called_once()
        args = observed["args"]
        self.assertEqual(
            args,
            [
                "/usr/bin/chromium",
                "--headless",
                "--no-pdf-header-footer",
                f"--print-to-pdf={self.output.resolve()}",
                str(self.html),
            ],
        )
        self.assertTrue(observed["exists"])
        self.assertIn("<h1", observed["html"])
        self.assertIn('data-orientation="landscape"', observed["html"])
        self.assertFalse(self.html.exists())

    def test_md_to_pdf_uses_cef_printer_from_settings(self):
        """Saved CEF PDF Printer setting drives the export without header disable."""
        save_pdf_printer("cef-pdf-printer", "cef-pdf-printer")
        observed = {}

        def fake_run(args, **_kwargs):
            """Capture the CEF command and its temporary HTML input."""
            observed["args"] = args
            observed["html"] = Path(args[1]).read_text(encoding="utf-8")
            return mock.MagicMock()

        with (
            mock.patch("mark_converter.pdf_printer._is_executable", return_value=True),
            mock.patch(
                "mark_converter.pdf_printer.subprocess.run", side_effect=fake_run
            ) as run,
        ):
            md_to_pdf(
                "# Hello",
                str(self.output),
                source_file=self.source,
                page_layout="portrait",
            )

        run.assert_called_once()
        self.assertEqual(
            observed["args"],
            [
                "cef-pdf-printer",
                str(self.html),
                str(self.output.resolve()),
                "--portrait",
            ],
        )
        self.assertIn("<h1", observed["html"])

    def test_md_to_pdf_requires_configured_printer(self):
        """Unconfigured export fails with an actionable configuration hint."""
        with self.assertRaisesRegex(RuntimeError, "Menu -> Configure PDF Printer"):
            md_to_pdf("# Hello", str(self.output), source_file=self.source)
        self.assertFalse(self.html.exists())

    def test_md_to_pdf_cleans_html_after_printer_failure(self):
        """A failed PDF run still removes the temporary HTML file."""
        error = subprocess.CalledProcessError(
            1, "chromium", output="", stderr="print failed"
        )
        with (
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer",
                return_value="/usr/bin/chromium",
            ),
            mock.patch("mark_converter.pdf_printer.subprocess.run", side_effect=error),
            self.assertRaisesRegex(RuntimeError, "print failed"),
        ):
            md_to_pdf(
                "# Hello",
                str(self.output),
                source_file=self.source,
                printer="chromium",
            )
        self.assertFalse(self.html.exists())

    def test_md_to_pdf_errors_for_removed_configured_printer(self):
        """Bad/stale configured printer produces an actionable export error."""
        save_pdf_printer("chromium", "chromium-missing")
        with (
            mock.patch("mark_converter.pdf_printer._is_executable", return_value=False),
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer", return_value=None
            ),
            self.assertRaisesRegex(RuntimeError, "Menu -> Configure PDF Printer"),
        ):
            md_to_pdf("# Hello", str(self.output))

    def test_md_to_pdf_uses_fallback_temp_name(self):
        """A colliding HTML export is preserved; PDF uses ~~name.html instead."""
        self.html.write_text("user data", encoding="utf-8")
        fallback = self.directory / "~~report.html"
        observed = {}

        def fake_run(args, **_kwargs):
            """Capture temporary HTML path and existence for Chromium."""
            html_path = Path(args[-1])
            observed["path"] = html_path
            observed["exists"] = html_path.exists()
            return mock.MagicMock()

        with (
            mock.patch(
                "mark_converter.pdf_printer.find_pdf_printer",
                return_value="/usr/bin/chromium",
            ),
            mock.patch(
                "mark_converter.pdf_printer.subprocess.run", side_effect=fake_run
            ),
        ):
            md_to_pdf(
                "# Hello",
                str(self.output),
                source_file=self.source,
                printer="chromium",
            )
        self.assertEqual(observed["path"], fallback)
        self.assertTrue(observed["exists"])
        self.assertEqual(self.html.read_text(encoding="utf-8"), "user data")
        self.assertFalse(fallback.exists())


class TestMenuModel(unittest.TestCase):
    """Check that the only menu contains exactly the six required commands."""

    def test_menu_sections(self):
        """Open, Convert, Toggle Theme, Configure PDF Printer, Quit and About."""
        self.assertEqual(
            tuple(item[:2] for section in MENU_SECTIONS for item in section),
            (
                ("Open...", "app.open"),
                ("Convert...", "app.convert"),
                ("Toggle Theme", "app.toggle-theme"),
                ("Configure PDF Printer...", "app.configure-pdf-printer"),
                ("Quit", "app.quit"),
                ("About", "app.about"),
            ),
        )

    def test_shortcuts(self):
        """The five menu shortcuts are registered on the application."""
        from mark_converter import application as app_module

        with mock.patch.object(app_module, "APP_ID", f"{APP_ID}.test.shortcuts"):
            converter_app = app_module.MarkConverterApp()
        converter_app.register()
        try:
            self.assertEqual(
                converter_app.get_accels_for_action("app.open"), ["<Control>o"]
            )
            self.assertEqual(
                converter_app.get_accels_for_action("app.convert"), ["<Control>e"]
            )
            self.assertEqual(
                converter_app.get_accels_for_action("app.toggle-theme"),
                ["<Control><Alt>g"],
            )
            self.assertEqual(
                converter_app.get_accels_for_action("app.configure-pdf-printer"),
                ["<Control><Alt>p"],
            )
            self.assertEqual(
                converter_app.get_accels_for_action("app.quit"), ["<Control>q"]
            )
        finally:
            converter_app.quit()

    def test_actions(self):
        """All six menu commands are registered as application actions."""
        from mark_converter import application as app_module

        with mock.patch.object(app_module, "APP_ID", f"{APP_ID}.test.actions"):
            converter_app = app_module.MarkConverterApp()
        converter_app.register()
        try:
            self.assertEqual(
                sorted(converter_app.list_actions()),
                [
                    "about",
                    "configure-pdf-printer",
                    "convert",
                    "open",
                    "quit",
                    "toggle-theme",
                ],
            )
        finally:
            converter_app.quit()


class _GtkTestCase(_IsolatedConfigMixin, unittest.TestCase):
    """Base class that creates a real GTK4 viewer window when a display exists."""

    def setUp(self):
        """Create an isolated application and viewer window, or skip."""
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk

        super().setUp()
        try:
            self._app = Gtk.Application(
                application_id=f"{APP_ID}.test.{self.id().replace('.', '_')}"
            )
            self._app.register()
            from mark_converter.window import MarkConverterWindow

            self.window = MarkConverterWindow(application=self._app)
        except Exception as exc:
            self.skipTest(f"GTK4 display not available: {exc}")

    def tearDown(self):
        """Remove the temp file and close the window."""
        if hasattr(self, "window"):
            self.window._viewer.clear_temp()
            self.window.close()
        if hasattr(self, "_app"):
            self._app.quit()
        super().tearDown()

    @staticmethod
    def _labels(widget):
        """Collect the text of every Gtk.Label inside *widget*."""
        from gi.repository import Gtk

        labels: list[str] = []
        if hasattr(widget, "get_child"):
            widget = widget.get_child()
        stack = [widget]
        while stack:
            current = stack.pop()
            if current is None:
                continue
            if isinstance(current, Gtk.Label):
                labels.append(current.get_text())
            child = current.get_first_child()
            while child is not None:
                stack.append(child)
                child = child.get_next_sibling()
        return labels


class TestViewerWindow(_GtkTestCase):
    """Behavioral tests for the real viewer window."""

    def test_no_menu_bar(self):
        """The window has a hamburger menu button but no menu bar or editor."""
        from gi.repository import Gtk

        self.assertFalse(hasattr(self.window, "_menubar"))
        self.assertFalse(hasattr(self.window, "_editor"))
        self.assertNotIsInstance(self.window.get_child(), Gtk.PopoverMenuBar)
        self.assertEqual(self.window.get_title(), f"{APP_NAME} — No file")

    def test_welcome_page_is_html(self):
        """The startup page is rendered from Markdown to a temp HTML file."""
        path = self.window._viewer.html_path
        self.assertIsNotNone(path)
        self.assertTrue(path.exists())
        self.assertIn("Mark Converter", path.read_text(encoding="utf-8"))

    def test_load_file(self):
        """Opening a Markdown file renders it and updates the window title."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "article.md"
            source.write_text("# Article\n\nSome **text**.", encoding="utf-8")
            self.window.load_file(source)
            path = self.window._viewer.html_path
            self.assertEqual(path, source.parent / "~article.html")
            html = path.read_text(encoding="utf-8")
            self.assertIn("Article", html)
            self.assertIn("<strong>text</strong>", html)
            self.assertEqual(self.window.get_title(), f"{APP_NAME} — article.md")

    def test_export_html_and_text(self):
        """Convert... writes HTML5 and plain text using the loaded Markdown."""
        from gi.repository import Gio

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "article.md"
            source.write_text("# Article\n\nSome **text**.", encoding="utf-8")
            self.window.load_file(source)

            class _FakeDialog:
                """Minimal dialog returning a fixed destination file."""

                def __init__(self, path: Path):
                    """Store the destination file for the fake dialog."""
                    self.file = Gio.File.new_for_path(str(path))

                def save_finish(self, _result):
                    """Return the destination as a Gio.File."""
                    return self.file

            html_out = Path(folder) / "article.html"
            with mock.patch("mark_converter.window.show_message"):
                self.window._perform_convert_response(
                    _FakeDialog(html_out), None, ".html", "portrait"
                )
            self.assertIn("Article", html_out.read_text(encoding="utf-8"))
            self.assertIn("<!doctype html>", html_out.read_text(encoding="utf-8"))

            txt_out = Path(folder) / "article.txt"
            with mock.patch("mark_converter.window.show_message"):
                self.window._perform_convert_response(
                    _FakeDialog(txt_out), None, ".txt", "portrait"
                )
            self.assertEqual(
                txt_out.read_text(encoding="utf-8"),
                "Article\n=======\n\nSome text.\n",
            )

    def test_toggle_theme(self):
        """Toggle Theme switches and persists the appearance mode."""
        from gi.repository import Gtk

        from mark_converter.helpers import load_theme

        self.assertEqual(load_theme(), "light")
        self.window._on_toggle_theme()
        self.assertEqual(load_theme(), "dark")
        settings = Gtk.Settings.get_default()
        scheme = getattr(Gtk, "InterfaceColorScheme", None)
        if scheme is not None and settings.find_property("gtk-interface-color-scheme"):
            self.assertEqual(
                settings.get_property("gtk-interface-color-scheme"), scheme.DARK
            )
        else:
            self.assertTrue(settings.get_property("gtk-application-prefer-dark-theme"))

    def test_configure_pdf_printer_auto_selects_first_installed(self):
        """With no saved printer, the first installed option is auto-selected/saved."""
        with (
            mock.patch("mark_converter.window.load_pdf_printer", return_value=None),
            mock.patch(
                "mark_converter.window.detect_pdf_printers",
                return_value={
                    "cef-pdf-printer": None,
                    "chromium": "/usr/bin/chromium",
                    "google-chrome": "/usr/bin/google-chrome-stable",
                },
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._on_configure_pdf_printer()
            save.assert_called_once_with("chromium", "/usr/bin/chromium")
            show.assert_not_called()
            dialog = self.window._pdf_printer_dialog
            self.assertIsNotNone(dialog)
            self.assertEqual(
                list(dialog._toggles), [key for key, _ in PDF_PRINTER_CHOICES]
            )
            self.assertFalse(dialog._toggles["cef-pdf-printer"].get_sensitive())
            self.assertTrue(dialog._toggles["chromium"].get_sensitive())
            self.assertTrue(dialog._toggles["google-chrome"].get_sensitive())
            self.assertTrue(dialog._toggles["chromium"].get_active())
            dialog.close()

    def test_configure_pdf_printer_no_installed_printers_warns(self):
        """When no printer is available, a warning is shown and nothing is saved."""
        with (
            mock.patch("mark_converter.window.load_pdf_printer", return_value=None),
            mock.patch(
                "mark_converter.window.detect_pdf_printers",
                return_value={
                    "cef-pdf-printer": None,
                    "chromium": None,
                    "google-chrome": None,
                },
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._on_configure_pdf_printer()
            self.assertIsNone(getattr(self.window, "_pdf_printer_dialog", None))
            save.assert_not_called()
            show.assert_called_once()
            self.assertEqual(show.call_args.args[1], "Configure PDF Printer")
            self.assertIn("No PDF printer is available", show.call_args.args[2])

    def test_configure_pdf_printer_save_only_installed_choice(self):
        """Save persists an installed choice; unavailable choices cannot be saved."""
        from mark_converter.dialogs import PDFPrinterDialog

        detected = {
            "cef-pdf-printer": "/usr/bin/cef-pdf-printer",
            "chromium": None,
            "google-chrome": "/usr/bin/google-chrome-stable",
        }
        with (
            mock.patch(
                "mark_converter.window.load_pdf_printer",
                return_value="cef-pdf-printer",
            ),
            mock.patch(
                "mark_converter.window.detect_pdf_printers", return_value=detected
            ),
            mock.patch(
                "mark_converter.window.find_pdf_printer",
                side_effect=lambda key: detected.get(key),
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._on_configure_pdf_printer()
            save.assert_not_called()
            dialog = self.window._pdf_printer_dialog
            self.assertIsNotNone(dialog)
            self.assertFalse(dialog._toggles["chromium"].get_sensitive())
            dialog._selected = "google-chrome"
            dialog._toggles["google-chrome"].set_active(True)
            save.assert_not_called()
            dialog._on_save_clicked(None)
            save.assert_called_once_with(
                "google-chrome", "/usr/bin/google-chrome-stable"
            )
            show.assert_not_called()

            save.reset_mock()
            show.reset_mock()
            dialog2 = PDFPrinterDialog(
                "cef-pdf-printer", detected, self.window._save_selected_pdf_printer
            )
            self.window._pdf_printer_dialog = dialog2
            dialog2._selected = "chromium"
            with mock.patch.object(dialog2, "close"):
                dialog2._on_save_clicked(None)
            save.assert_not_called()
            show.assert_called_once()
            self.assertIn("not installed", show.call_args.args[2])

        with (
            mock.patch(
                "mark_converter.window.load_pdf_printer",
                return_value="cef-pdf-printer",
            ),
            mock.patch(
                "mark_converter.window.detect_pdf_printers", return_value=detected
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
        ):
            self.window._on_configure_pdf_printer()
            dialog = self.window._pdf_printer_dialog
            self.assertIsNotNone(dialog)
            dialog._selected = "google-chrome"
            dialog._toggles["google-chrome"].set_active(True)
            dialog.close()
            save.assert_not_called()

    def test_configure_pdf_printer_stale_config_requires_save(self):
        """Stale configured printer is not auto-replaced; Save confirms replacement."""
        detected = {
            "cef-pdf-printer": None,
            "chromium": "/usr/bin/chromium",
            "google-chrome": None,
        }
        with (
            mock.patch(
                "mark_converter.window.load_pdf_printer",
                return_value="cef-pdf-printer",
            ),
            mock.patch(
                "mark_converter.window.detect_pdf_printers", return_value=detected
            ),
            mock.patch(
                "mark_converter.window.find_pdf_printer",
                side_effect=lambda key: detected.get(key),
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._on_configure_pdf_printer()
            save.assert_not_called()
            show.assert_not_called()
            dialog = self.window._pdf_printer_dialog
            self.assertIsNotNone(dialog)
            self.assertFalse(dialog._toggles["cef-pdf-printer"].get_sensitive())
            self.assertTrue(dialog._toggles["chromium"].get_sensitive())
            self.assertTrue(dialog._toggles["chromium"].get_active())
            dialog._on_save_clicked(None)
            save.assert_called_once_with("chromium", "/usr/bin/chromium")

    def test_configure_pdf_printer_invalid_saved_value_autoselects(self):
        """Invalid saved printer value is treated as missing and auto-repaired."""
        with (
            mock.patch("mark_converter.window.load_pdf_printer", return_value=None),
            mock.patch(
                "mark_converter.window.detect_pdf_printers",
                return_value={
                    "cef-pdf-printer": "/usr/bin/cef-pdf-printer",
                    "chromium": None,
                    "google-chrome": None,
                },
            ),
            mock.patch("mark_converter.window.save_pdf_printer") as save,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._on_configure_pdf_printer()
            save.assert_called_once_with("cef-pdf-printer", "/usr/bin/cef-pdf-printer")
            show.assert_not_called()
            dialog = self.window._pdf_printer_dialog
            self.assertIsNotNone(dialog)
            self.assertTrue(dialog._toggles["cef-pdf-printer"].get_active())
            dialog.close()

    def test_convert_pdf_without_printer_shows_configuration_hint(self):
        """Converting to PDF with no configured printer never opens a save dialog."""
        with (
            mock.patch("mark_converter.pdf_printer._read_config", return_value={}),
            mock.patch("mark_converter.window.Gtk.FileDialog") as dialog_cls,
            mock.patch("mark_converter.window.show_message") as show,
        ):
            self.window._convert_after_choice("PDF file portrait (.pdf)")
            dialog_cls.assert_not_called()
            show.assert_called_once()
            self.assertEqual(show.call_args.args[1], "Convert")
            self.assertIn("Menu -> Configure PDF Printer...", show.call_args.args[2])

    def test_about_version(self):
        """The About dialog shows version 1.1.1 (2026.12)."""
        from mark_converter.dialogs import AboutDialog

        dlg = AboutDialog(APP_NAME, VERSION, RELEASE)
        text = " ".join(self._labels(dlg))
        self.assertIn("Mark Converter", text)
        self.assertIn("version 1.1.1 (2026.12)", text)


if __name__ == "__main__":
    unittest.main()
