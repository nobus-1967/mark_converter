"""Dialogs used by Mark Converter (GTK4 / libadwaita)."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk

from mark_converter.pdf_printer import PDF_PRINTER_CHOICES


def _make_dialog_box(spacing: int = 8) -> Gtk.Box:
    """Create a vertical dialog content box with standard margins."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.set_margin_top(24)
    box.set_margin_bottom(24)
    box.set_margin_start(24)
    box.set_margin_end(24)
    return box


def _make_button(
    label: str, callback: Callable[[Gtk.Button], None], *, suggested: bool = False
) -> Gtk.Button:
    """Create a button connected to *callback* with an optional suggested style."""
    btn = Gtk.Button(label=label)
    if suggested:
        btn.add_css_class("suggested-action")
    btn.connect("clicked", callback)
    return btn


def _make_button_box(*buttons: Gtk.Button) -> Gtk.Box:
    """Create a horizontally centered box containing the given buttons."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    box.set_halign(Gtk.Align.CENTER)
    box.set_margin_top(12)
    for btn in buttons:
        box.append(btn)
    return box


def show_message(
    parent: Gtk.Window, title: str, message: str, icon: str = "info"
) -> None:
    """Display an alert dialog with an *icon* role (info, warning or error)."""
    alert = Adw.AlertDialog()
    alert.set_heading(title)
    alert.set_body(message)
    alert.add_response("ok", "_OK")
    if icon == "error":
        alert.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
    elif icon == "warning":
        alert.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
    alert.present(parent)


class ChoiceDialog(Adw.Dialog):
    """Dialog for selecting an item from a drop-down list."""

    def __init__(self, prompt: str, items: list[str], initial: str) -> None:
        """Initialize the Choice dialog with prompt, items and initial selection."""
        super().__init__()
        self.set_title("Select")
        self.set_content_width(380)

        self.result: str | None = None

        box = _make_dialog_box(spacing=12)

        lbl = Gtk.Label(label=prompt)
        lbl.set_xalign(0.0)
        box.append(lbl)

        self._dropdown = Gtk.DropDown()
        model = Gtk.StringList()
        for item in items:
            model.append(item)
        self._dropdown.set_model(model)
        idx = items.index(initial) if initial in items else 0
        self._dropdown.set_selected(idx)
        box.append(self._dropdown)

        ok_btn = _make_button("OK", self._on_ok, suggested=True)
        cancel_btn = _make_button("Cancel", lambda _: self.close())
        box.append(_make_button_box(ok_btn, cancel_btn))
        self.set_child(box)

    def _on_ok(self, *_args) -> None:
        """Store the selected item and close the dialog."""
        model = self._dropdown.get_model()
        idx = self._dropdown.get_selected()
        if idx is not None and idx < model.get_n_items():
            self.result = model.get_string(idx)
        self.close()


class PDFPrinterDialog(Adw.Dialog):
    """Interactive menu with three toggles for choosing the PDF printer."""

    def __init__(
        self,
        current: str | None,
        detected: dict[str, str | None],
        on_save: Callable[[str], bool],
    ) -> None:
        """Initialize printer toggles with detected installation status."""
        super().__init__()
        self.set_title("Configure PDF Printer")
        self.set_content_width(420)
        self._on_save = on_save
        self._current = current
        self._selected = current
        self._detected = dict(detected)
        self._updating = False
        self._toggles: dict[str, Gtk.CheckButton] = {}
        self._statuses: dict[str, Gtk.Label] = {}

        box = _make_dialog_box(spacing=10)
        lbl = Gtk.Label(label="Select the program used to export PDF:")
        lbl.set_xalign(0.0)
        box.append(lbl)

        group: Gtk.CheckButton | None = None
        for key, title in PDF_PRINTER_CHOICES:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            toggle = Gtk.CheckButton(label=title)
            if group is not None:
                toggle.set_group(group)
            else:
                group = toggle
            status = Gtk.Label()
            status.set_xalign(0.0)
            status.set_hexpand(True)
            status.add_css_class("dim-label")
            self._toggles[key] = toggle
            self._statuses[key] = status
            toggle.connect("toggled", self._on_toggle, key)
            row.append(toggle)
            row.append(status)
            box.append(row)

        save_btn = _make_button("Save", self._on_save_clicked, suggested=True)
        cancel_btn = _make_button("Cancel", lambda _: self.close())
        box.append(_make_button_box(save_btn, cancel_btn))
        self.set_child(box)
        self.refresh()

    def refresh(self, detected: dict[str, str | None] | None = None) -> None:
        """Update installation status labels and the active toggle."""
        if detected is not None:
            self._detected = dict(detected)
        self._updating = True
        try:
            active = self._selected or self._current
            if not active or not self._detected.get(active):
                active = next(
                    (
                        key
                        for key, _title in PDF_PRINTER_CHOICES
                        if self._detected.get(key)
                    ),
                    PDF_PRINTER_CHOICES[0][0],
                )
            self._selected = active
            for key, _title in PDF_PRINTER_CHOICES:
                executable = self._detected.get(key)
                installed = bool(executable)
                toggle = self._toggles[key]
                toggle.set_sensitive(installed)
                self._statuses[key].set_text(
                    f"installed: {executable}" if installed else "not installed"
                )
                toggle.set_active(key == active and installed)
        finally:
            self._updating = False

    def set_selected(self, key: str | None) -> None:
        """Set the currently selected printer and refresh toggles."""
        self._selected = key
        self.refresh()

    def selected_printer(self) -> str | None:
        """Return the currently selected printer key."""
        if self._selected and self._selected in self._toggles:
            return self._selected
        for key, _title in PDF_PRINTER_CHOICES:
            toggle = self._toggles.get(key)
            if toggle is not None and toggle.get_active():
                return key
        return self._selected

    def _on_toggle(self, toggle: Gtk.CheckButton, key: str) -> None:
        """Record the activated printer choice without saving it."""
        if self._updating or not toggle.get_active():
            return
        self._selected = key

    def _on_save_clicked(self, _button: Gtk.Button) -> None:
        """Ask the controller to save the selected printer, then close."""
        selected = self.selected_printer()
        if selected and self._on_save(selected):
            self._current = selected
        self.close()


class AboutDialog(Adw.Dialog):
    """Dialog showing application name, version and release information."""

    def __init__(self, app_name: str, version: str, release: str) -> None:
        """Initialize the About dialog with app name, version and release."""
        super().__init__()
        self.set_title("About")
        self.set_content_width(360)

        box = _make_dialog_box(spacing=12)
        box.set_halign(Gtk.Align.CENTER)

        lbl = Gtk.Label(label=f"{app_name}, version {version} ({release})")
        box.append(lbl)

        close_btn = _make_button("Close", lambda _: self.close())
        close_btn.set_size_request(100, -1)
        box.append(close_btn)

        self.set_child(box)
