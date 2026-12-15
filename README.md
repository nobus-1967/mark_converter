# Mark Converter

![](./assets/images/mark_converter_1_0.png)

This is a simplified version of [Mark Editor](https://github.com/nobus-1967/mark_editor).

Mark Converter is **not an editor**: it opens a Markdown file, converts it to styled HTML5 using Mark Editor's bundled conversion logic, and shows the result immediately in a WebKitGTK window. The window has no menu bar — only a hamburger menu with five commands.

## Functions

- open `.md` / `.markdown` files from the command line, a file manager or the `Open...` dialog;
- render Markdown as HTML5 in the built-in viewer at startup and on every open;
- export the current document to HTML5, plain text or PDF (portrait/landscape);
- toggle light/dark theme instantly and persist the choice;
- show `About` with version `1.0.0 (2026.12)`;
- clean up the temporary HTML file when the window closes.

## Commands

All commands live in the hamburger menu (no menu bar).

| Command      | Shortcut         |
| :---         | :---             |
| Open...      | `Ctrl + O`       |
| Convert...   | `Ctrl + E`       |
| Toggle Theme | `Ctrl + Alt + G` |
| Quit         | `Ctrl + Q`       |
| About        | —                |

### Convert...

The export formats are based on Mark Editor 1.1.0:

1. `HTML5 file (.html)` — use the built-in `markdown_to_html5` converter derived from [markdown2html5-base](https://github.com/nobus-1967/markdown2html5-base);
2. `Plain text file (.txt)` — strip Markdown syntax using the built-in `markdown_to_txt` module;
3. `PDF file portrait (.pdf)` — printed by headless Chromium;
4. `PDF file landscape (.pdf)` — landscape CSS is applied to the temporary HTML5 file before printing.

PDF export writes a temporary styled HTML5 file named after the source document (or `~~<name>.html` if that name is taken), prints it with `chromium --headless --no-pdf-header-footer --print-to-pdf=<output.pdf> <input.html>`, then removes the temporary file. The file chooser suggests the name of the currently viewed document with the target extension.

## Project structure

```
mark_converter/
  __init__.py        # Package marker
  main.py            # Entry point
  application.py     # Gtk.Application: actions and keyboard shortcuts
  window.py          # Menu-only window, open/load and Convert... logic
  viewer.py          # WebKitGTK view backed by a temporary HTML5 file
  dialogs.py         # Format choice, About and message dialogs
  constants.py       # Application metadata and cache/config paths
  helpers.py         # Theme, temp HTML, HTML5/PDF export helpers
  markdown_to_html5.py # Markdown-to-HTML5 converter (Mark Editor logic)
  markdown_to_html5_document.css # HTML5 document styles
  markdown_to_txt.py # Markdown-to-plain-text conversion (Mark Editor logic)
```

## Configuration and temporary files

- Theme: `~/.config/mark_converter/theme.json`
- Temp HTML without an opened file: `~/.cache/mark_converter/Temp.html`
- Temp HTML for an opened file: `<source directory>/~<stem>.html`

The temp HTML is rewritten on every open and deleted when the viewer closes. It is kept beside the source file so relative image links still resolve.

## Requirements

- Python >= 3.10
- GTK 4 (>= 4.12)
- libadwaita 1 (>= 1.4)
- WebKitGTK 6.0 (GIR typelib `WebKit-6.0`)
- PyGObject >= 3.50
- Chromium (headless PDF printing)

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

Produces `dist/mark_converter-1.0.0-py3-none-any.whl` and `dist/mark_converter-1.0.0.tar.gz`.

## Building AppImage

```bash
python3 build_appimage.py
```

Output: `MarkConverter-1.0.0-x86_64.AppImage`

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](./LICENSE).
