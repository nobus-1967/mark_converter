# Mark Converter

![](./assets/images/mark_converter_1_0.png)

This is a simplified version of [Mark Editor](https://github.com/nobus-1967/mark_editor) and [Mark Office](https://github.com/nobus-1967/mark_office).

Mark Converter is **not an editor**: it opens a Markdown file, converts it to styled HTML5 using Mark Editor's bundled conversion logic, and shows the result immediately in a WebKitGTK window. The window has no menu bar — only a hamburger menu with six commands.

`Mark Converter` version **1.1.1 (2026.12)** updates PDF printer configuration and plain-text export to match Mark Office behavior.

## Functions

- open `.md` / `.markdown` files from the command line, a file manager or the `Open...` dialog;
- render Markdown as HTML5 in the built-in viewer at startup and on every open;
- export the current document to HTML5, plain text or PDF (portrait/landscape) using the configured PDF printer;
- configure the PDF printer via `Configure PDF Printer...` (`Ctrl + Alt + P`);
- toggle light/dark theme instantly and persist the choice in `settings.json`;
- show `About` with the application version;
- clean up the temporary HTML file when the window closes.

## Commands

All commands live in the hamburger menu (no menu bar).

| Command                  | Shortcut         |
| :---                     | :---             |
| Open...                  | `Ctrl + O`       |
| Convert...               | `Ctrl + E`       |
| Toggle Theme             | `Ctrl + Alt + G` |
| Configure PDF Printer... | `Ctrl + Alt + P` |
| Quit                     | `Ctrl + Q`       |
| About                    | —                |

### Convert...

The export formats are based on Mark Editor 1.1.1:

1. `HTML5 file (.html)` — use the built-in `markdown_to_html5` converter derived from [markdown2html5-base](https://github.com/nobus-1967/markdown2html5-base);
2. `Plain text file (.txt)` — strip Markdown syntax using the built-in `markdown_to_txt` module;
3. `PDF file portrait (.pdf)` — printed through the configured PDF printer;
4. `PDF file landscape (.pdf)` — landscape CSS is applied to the temporary HTML5 file before printing.

PDF export writes a temporary styled HTML5 file named after the source document (or `~~<name>.html` if that name is taken), prints it with the configured printer, then removes the temporary file. The file chooser suggests the name of the currently viewed document with the target extension.

## PDF printer configuration

Open `Configure PDF Printer...` (`Ctrl + Alt + P`) in the hamburger menu and select one of three toggles: `CEF PDF Printer` (recommended), `Chromium`, or `Google Chrome`. Mark Converter detects installed executables across common distribution-specific names and shows their status in the dialog. Not-installed printers are disabled. Use **Save** to persist the selected printer, or **Cancel** to leave settings unchanged. If a configured printer is missing, the first installed printer is preselected but saved only when you press Save. The choice is stored in `~/.config/mark_converter/settings.json` as `pdf_printer` and `pdf_printer_command`; command presets for portrait/landscape are built into `mark_converter/pdf_printer.py`.

For the recommended backend, install [`cef-pdf-printer`](https://github.com/nobus-1967/cef-pdf-printer) (`sudo make install` installs `/usr/local/bin/cef-pdf-printer` and `man cef-pdf-printer`). For Chromium / Google Chrome, headless `--print-to-pdf` is used without header/footer: `chromium --headless --no-pdf-header-footer --print-to-pdf=<output.pdf> <input.html>`. If no printer is configured or installed, `Convert...` to PDF suggests installing one and configuring it via `Menu -> Configure PDF Printer...`.

## Project structure

| File | Purpose |
| :--- | :--- |
| `mark_converter/__init__.py` | Package marker |
| `mark_converter/main.py` | Entry point |
| `mark_converter/application.py` | `Gtk.Application`: actions and keyboard shortcuts |
| `mark_converter/window.py` | Menu-only window, open/load and Convert... logic |
| `mark_converter/viewer.py` | WebKitGTK view backed by a temporary HTML5 file |
| `mark_converter/dialogs.py` | Format choice, PDF printer, About and message dialogs |
| `mark_converter/pdf_printer.py` | PDF printer selection, executable detection, HTML→PDF export |
| `mark_converter/constants.py` | Application metadata and cache/config paths |
| `mark_converter/helpers.py` | Settings, temp HTML and Markdown conversion helpers |
| `mark_converter/markdown_to_html5.py` | Markdown-to-HTML5 converter (Mark Editor logic) |
| `mark_converter/markdown_to_html5_document.css` | HTML5 document styles |
| `mark_converter/markdown_to_txt.py` | Markdown-to-plain-text conversion (Mark Editor logic) |

## Configuration and temporary files

- Settings (theme + PDF printer): `~/.config/mark_converter/settings.json` (an existing `theme.json` is read and migrated on the first write)
- Temp HTML without an opened file: `~/.cache/mark_converter/Temp.html`
- Temp HTML for an opened file: `<source directory>/~<stem>.html`

The temp HTML is rewritten on every open and deleted when the viewer closes. It is kept beside the source file so relative image links still resolve.

## Requirements

- Python >= 3.10
- GTK 4 (>= 4.12)
- libadwaita 1 (>= 1.4)
- WebKitGTK 6.0 (GIR typelib `WebKit-6.0`)
- PyGObject >= 3.50
- One PDF printer for PDF export (recommended: [`cef-pdf-printer`](https://github.com/nobus-1967/cef-pdf-printer); alternatives: Chromium / Google Chrome)

## Running the application

```bash
cd application

# Empty viewer with the startup page
python3 -m mark_converter.main

# Open a Markdown file immediately
python3 -m mark_converter.main document.md
```

## Packages

```bash
python3 -m build --outdir dist
```

Produces `dist/mark_converter-1.1.1-py3-none-any.whl` and `dist/mark_converter-1.1.1.tar.gz`.

## Building AppImage

```bash
python3 build_appimage.py
```

Output: `MarkConverter-1.1.1-x86_64.AppImage`

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](./LICENSE).
