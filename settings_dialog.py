"""Settings window and storage. Every option here changes something in the app."""
import json
import os
import urllib.error
import urllib.request

from PyQt5.QtCore import QEvent, QSettings, QSize, QStandardPaths, Qt, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QKeySequence, QPixmap
from PyQt5.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                             QFrame, QGridLayout, QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox,
                             QStackedWidget, QVBoxLayout, QWidget)

import about
import theme
from regional import DATES, LANGUAGES, NUMBERS, TIMES, tr

RELEASES = "https://api.github.com/repos/aruna-kariyawasam/Modern-GUI/releases/latest"
FONTS = ("Segoe UI", "Arial", "Arial Rounded MT Bold", "Bahnschrift", "Calibri", "Candara", "Century Gothic",
         "Corbel", "Inter", "DejaVu Sans", "Roboto", "Tahoma", "Trebuchet MS", "Verdana")
SHORTCUTS = {           # setting: (label, default keys)
    "key_connect": ("Connect / disconnect", "Ctrl+Shift+C"), "key_refresh": ("Refresh ports", "Ctrl+Shift+R"),
    "key_start": ("Start scan", "F5"), "key_stop": ("Stop scan", "F6"), "key_clear": ("Clear graph", "Ctrl+L"),
    "key_zoom": ("Zoom / reset view", "Ctrl+0"), "key_reference": ("Set reference", "Ctrl+B"),
    "key_absorbance": ("Show or hide absorbance", "Ctrl+Shift+A"), "key_save": ("Save now", "Ctrl+S"),
    "key_open": ("Open CSV", "Ctrl+O"),
    "key_csv": ("Export CSV", "Ctrl+E"), "key_graph": ("Export graph", "Ctrl+Shift+S"),
    "key_report": ("Export report", "Ctrl+P"), "key_screen": ("Export screenshot", "F12"),
    "key_theme": ("Switch dark / light", "Ctrl+T"), "key_full_screen": ("Full screen", "F11"),
    "key_settings": ("Open settings", "Ctrl+,"), "key_help": ("Help", "F1"), "key_exit": ("Exit", "Ctrl+Q"),
}
PRESETS = {             # read interval, screen updates, smooth lines, thin out long scans
    "Power saving": (100, 8, False, True), "Balanced": (20, 15, True, True), "Smoothest": (10, 30, True, False)}
PRESET_KEYS = ("read_interval", "refresh_rate", "antialias", "thin_out")
ENCODINGS = {"UTF-8": "utf-8", "UTF-8 for Excel": "utf-8-sig", "Windows-1252": "cp1252"}
LINE_ENDINGS = {"Windows (CRLF)": "\r\n", "Linux / macOS (LF)": "\n"}
DELIMITERS = {"Comma": ",", "Semicolon": ";", "Tab": "\t"}
CHOICES = {
    "theme": ["Dark", "Light", "Follow system"], "accent": list(theme.ACCENTS) + ["Custom"],
    "export_format": ["CSV", "Graph", "Both"], "delimiter": list(DELIMITERS),
    "data_bits": ["8", "7", "6", "5"], "parity": ["None", "Even", "Odd", "Mark", "Space"],
    "stop_bits": ["1", "1.5", "2"], "flow": ["None", "RTS/CTS", "XON/XOFF", "DSR/DTR"],
    "decimal_point": [".", ","], "encoding": list(ENCODINGS), "line_ending": list(LINE_ENDINGS),
    "csv_type": [".csv", ".txt"], "graph_format": ["PNG", "JPEG", "SVG"],
    "preset": list(PRESETS) + ["Custom"],
    "density": ["Compact", "Comfortable", "Spacious"], "corners": ["Slight", "Rounded", "Extra"],
    "color_blind": list(theme.COLOR_BLIND), "language": list(LANGUAGES),
    "number_format": list(NUMBERS) + ["System"], "date_format": list(DATES) + ["System"],
    "time_format": list(TIMES) + ["System"], "notifications": ["Banner", "Dialog", "None"],
    "log_level": ["Off", "Errors", "Verbose"],
}
LIMITS = {
    "read_interval": (10, 1000), "timeout": (100, 30000), "x_min": (-1e6, 1e6), "x_max": (-1e6, 1e6),
    "y_min": (-1e6, 1e6), "y_max": (-1e6, 1e6), "line_width": (1, 6), "position1": (-1e6, 1e6),
    "position2": (-1e6, 1e6), "wavelength1": (1, 1e5), "wavelength2": (1, 1e5), "saturation": (1, 2 ** 31 - 1),
    "decimals": (0, 6), "png_width": (600, 4000), "png_height": (0, 3000), "png_dpi": (72, 600),
    "refresh_every": (2, 60), "quiet_time": (500, 60000), "marker_size": (2, 20), "grid_strength": (5, 100),
    "refresh_rate": (4, 60), "raw_days": (0, 365), "keep_sessions": (1, 500), "scale": (80, 200), "font_size": (8, 14), "icon_size": (16, 60),
}
DEFAULTS = {
    # general
    "theme": "Dark", "accent": "Blue", "accent_custom": "#00bcd4", "restore_window": True, "auto_scale": True,
    # device
    "auto_connect": False, "remember_port": True, "auto_reconnect": False, "auto_refresh": False, "refresh_every": 5,
    "simulated": True, "data_bits": "8", "parity": "None", "stop_bits": "1", "flow": "None", "dtr": True, "rts": True,
    "auto_start": False, "timeout": 5000, "quiet_time": 2000,
    # graph
    "autoscale": True, "x_min": 100.0, "x_max": 200.0, "y_min": 0.0, "y_max": 4095.0, "line_width": 2,
    "grid": True, "crosshair": False, "peak_marker": True, "grid_strength": 25,
    "axis_labels": True, "marker_size": 6, "curve_color": "", "absorbance_color": "", "fill": True, "previous": True,
    # measurement
    "calibrated": False, "position1": 100.0, "wavelength1": 400.0, "position2": 200.0, "wavelength2": 700.0,
    "saturation": 4095,
    # data and export
    "export_format": "CSV", "folder": "", "prefix": "Spectrum", "append_time": True, "auto_save": False,
    "overwrite": False, "open_folder": False, "csv_type": ".csv", "decimal_point": ".", "encoding": "UTF-8",
    "line_ending": "Windows (CRLF)", "graph_format": "PNG", "header": True, "delimiter": "Comma", "decimals": 0, "png_width": 1600, "png_height": 0, "png_dpi": 96,
    "png_transparent": False,
    # safety
    "confirm_disconnect": False, "confirm_clear": True, "warn_replace": True, "warn_quit": True,
    "keep_history": False, "keep_sessions": 20,
    # interface
    "scale": 100, "font": "Segoe UI", "font_size": 10, "density": "Comfortable", "icon_size": 18,
    "corners": "Rounded", "large_targets": False,
    # accessibility
    "high_contrast": False, "focus_outline": True, "reduce_motion": False, "color_blind": "None",
    # language and region
    "language": "English", "number_format": "Plain (1234.56)", "date_format": "YYYY-MM-DD", "time_format": "24-hour",
    # feedback
    "tooltips": True, "notifications": "Banner", "status_badge": True,
    # performance
    "preset": "Balanced", "read_interval": 20, "refresh_rate": 15, "antialias": True, "thin_out": True,
    # diagnostics
    "raw_log": False, "raw_time": True, "raw_days": 30,
    "log_level": "Errors", "log_file": "",
    # remembered between runs, not shown in the window
    "port": "", "baud": "9600", "scan_mode": "Continuous", "plot_mode": "Line", "reports": "",
}
DEFAULTS.update({key: keys for key, (_, keys) in SHORTCUTS.items()})


class Settings:
    """Typed access to the stored values. Damaged or impossible values fall back to the default."""

    def __init__(self, store=None):
        self.store = store or QSettings("SpectroLab", "SpectroProUltra")
        self._preview = {}          # values being tried out, not saved
        self._known = {}            # already checked values, so drawing never reads the disk or registry

    @property
    def preview(self):
        return self._preview

    @preview.setter
    def preview(self, values):
        self._preview = values
        self._known.clear()

    def __getitem__(self, key):
        if key not in self._known:
            self._known[key] = self._read(key)
        return self._known[key]

    def _read(self, key):
        default = DEFAULTS[key]
        value = self._preview.get(key, self.store.value("v2/" + key, default))
        if key == "export_format" and value == "PNG":       # its name in version 2.0
            value = "Graph"
        try:
            if isinstance(default, bool):
                return str(value).lower() in ("true", "1")
            value = type(default)(value)
        except (TypeError, ValueError):
            return default
        if key in CHOICES and value not in CHOICES[key]:
            return default
        if key in LIMITS and not LIMITS[key][0] <= value <= LIMITS[key][1]:
            return default
        if (key == "accent_custom" or key.endswith("_color")) and value and not QColor(value).isValid():
            return default
        return value

    def __setitem__(self, key, value):
        self.store.setValue("v2/" + key, value)
        self._known.pop(key, None)

    def calibration(self):
        if not self["calibrated"] or self["position1"] == self["position2"]:
            return None
        return (self["position1"], self["wavelength1"]), (self["position2"], self["wavelength2"])

    def folder(self):
        return self["folder"] or QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)

    @staticmethod
    def app_folder():
        base = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
        return os.path.join(base, "SpectroProUltra")

    def history_folder(self):
        return os.path.join(self.app_folder(), "history")

    def raw_folder(self):
        return os.path.join(self.app_folder(), "raw")

    def log_file(self):
        return self["log_file"] or os.path.join(self.app_folder(), "spectropro.log")


class UpdateCheck(QThread):
    """Asks GitHub for the newest release. Runs only when the user presses the button."""
    answered = pyqtSignal(str)

    def run(self):
        try:
            request = urllib.request.Request(RELEASES, headers={"User-Agent": "SpectroProUltra"})
            with urllib.request.urlopen(request, timeout=8) as reply:
                newest = str(json.load(reply)["tag_name"]).lstrip("vV")
        except urllib.error.HTTPError as error:
            self.answered.emit("No release has been published yet." if error.code == 404 else
                               f"GitHub could not answer (error {error.code}). Try again later.")
        except (OSError, ValueError, KeyError):
            self.answered.emit("Could not check. Is this computer online?")
        else:
            self.answered.emit(self.compare(newest))

    @staticmethod
    def compare(newest):
        def parts(version):
            return [int(piece) if piece.isdigit() else 0 for piece in version.split(".")]
        if parts(newest) > parts(about.APP_VERSION):
            return f"Version {newest} is available. You have {about.APP_VERSION}."
        return f"You have the newest version ({about.APP_VERSION})."


class ColorField(QWidget):
    """A colour, or "" for the automatic one if that is allowed."""

    def __init__(self, automatic):
        super().__init__()
        self._value = ""
        self.button = QPushButton()
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.pick)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.button, 1)
        if automatic:
            reset = QPushButton("Automatic")
            reset.setAutoDefault(False)
            reset.clicked.connect(lambda: self.setValue(""))
            row.addWidget(reset)

    def pick(self):
        color = QColorDialog.getColor(QColor(self._value or "#5b9dff"), self)
        if color.isValid():
            self.setValue(color.name())

    def value(self):
        return self._value

    def setValue(self, value):
        self._value = value
        self.button.setText(value or "Choose...")
        text = "#000000" if value and theme.contrast(value, "#000000") > theme.contrast(value, "#ffffff") else "#ffffff"
        self.button.setStyleSheet(f"background: {value}; color: {text};" if value else "")


class KeyField(QWidget):
    """One keyboard shortcut. Empty means the shortcut is off."""

    def __init__(self):
        super().__init__()
        self.edit = QKeySequenceEdit()
        self.edit.keySequenceChanged.connect(self._only_first)
        self.setFocusProxy(self.edit)
        clear = QPushButton("Off")
        clear.setAutoDefault(False)
        clear.setToolTip("Turn this shortcut off")
        clear.clicked.connect(self.edit.clear)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.edit, 1)
        row.addWidget(clear)

    def _only_first(self, keys):
        if keys.count() > 1:
            self.edit.setKeySequence(QKeySequence(keys[0]))

    def value(self):
        return self.edit.keySequence().toString(QKeySequence.PortableText)

    def setValue(self, value):
        self.edit.setKeySequence(QKeySequence(value, QKeySequence.PortableText))


class SettingsDialog(QDialog):
    applied = pyqtSignal()          # settings or preview values changed: update the app

    def __init__(self, settings, parent=None, page="General"):
        super().__init__(parent)
        self.settings = settings
        self.fields = {}
        self.update_check = None
        self.titles = []
        self.icons = []
        self.setWindowTitle(tr("Settings"))
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.navigation = QListWidget()
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        for title, icon, build in (
                ("General", "settings", self._general), ("Device", "plug", self._device),
                ("Graph", "chart", self._graph), ("Measurement", "target", self._measurement),
                ("Data & export", "table", self._export), ("Safety", "shield", self._safety),
                ("Interface", "window", self._interface), ("Accessibility", "eye", self._accessibility),
                ("Language & region", "globe", self._region), ("Feedback & hints", "bell", self._feedback),
                ("Shortcuts", "keyboard", self._shortcuts), ("Performance", "gauge", self._performance),
                ("Diagnostics", "log", self._diagnostics), ("About", "info", self._about)):
            self._add_page(title, icon, build)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.navigation)
        body.addWidget(self.pages, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        layout.addLayout(body)
        layout.addLayout(self._buttons())
        self._load({key: settings[key] for key in self.fields})
        for field in list(self.fields.values()) + self.findChildren(QSlider):
            field.setFocusPolicy(Qt.StrongFocus)
            field.installEventFilter(self)
        self.restyle()
        self.open_page(page)
        space = self.screen().availableSize() * 0.92
        self.setMinimumSize(QSize(600, 380).boundedTo(space))
        self.resize(self.sizeHint().expandedTo(QSize(900, 640)).boundedTo(space))

    def open_page(self, title):
        self.navigation.setCurrentRow(self.titles.index(title))

    def restyle(self):
        """Icons and sizes that follow the theme and scale."""
        look = theme.Look(self.settings, self.screen().availableSize())
        for row, (icon, hue) in enumerate(self.icons):
            self.navigation.item(row).setIcon(theme.icon(icon, look.c[hue], look.c["disabled"], look.icon))
        self.navigation.setIconSize(QSize(look.icon, look.icon))
        self.navigation.ensurePolished()
        self.navigation.setFixedWidth(self.navigation.sizeHintForColumn(0) + 46)

    def eventFilter(self, field, event):
        """Scrolling a page must not change the setting that happens to be under the mouse."""
        if event.type() == QEvent.Wheel and not field.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(field, event)

    def _buttons(self):
        row = QGridLayout()
        self.reset_button, self.preview_button, self.ok_button, self.cancel_button, self.apply_button = buttons = [
            QPushButton(tr(text)) for text in ("Reset to defaults", "Preview changes", "OK", "Cancel", "Apply")]
        self.ok_button.setDefault(True)
        for button, slot in zip(buttons, (lambda: self._load(DEFAULTS), self.show_preview, self.accept, self.reject,
                                          self.apply)):
            button.clicked.connect(lambda _checked, slot=slot: slot())
            if button is not self.ok_button:
                button.setAutoDefault(False)
        self.preview_button.setToolTip("Try the changes without saving them. Cancel puts everything back.")
        row.addWidget(self.reset_button, 0, 0)
        row.setColumnStretch(1, 1)
        for column, button in enumerate(buttons[1:], 2):
            row.addWidget(button, 0, column)
        return row

    # -------------------------------------------------------------- page parts

    def _add_page(self, title, icon, build):
        self._cards = QVBoxLayout()
        self._cards.setContentsMargins(0, 0, 6, 0)
        self._cards.setSpacing(10)
        hue = theme.SPECTRUM[len(self.titles) % len(theme.SPECTRUM)]
        self._hues = [hue] + [other for other in theme.SPECTRUM if other != hue]
        build()
        self._cards.addStretch()
        page = QWidget()
        page.setLayout(self._cards)
        area = QScrollArea()
        area.setObjectName("pageArea")
        area.setFrameShape(QFrame.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(page)
        self.pages.addWidget(area)
        self.titles.append(title)
        self.icons.append((icon, hue))
        self.navigation.addItem(QListWidgetItem(tr(title)))

    def _card(self, title):
        """A panel like those in the main window. Returns the form inside it."""
        card = QFrame()
        card.setProperty("card", True)
        form = QFormLayout(card)
        form.setContentsMargins(16, 12, 16, 14)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(9)
        form.setRowWrapPolicy(QFormLayout.DontWrapRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        heading = QLabel(tr(title))
        heading.setProperty("hue", self._hues[self._cards.count() % len(self._hues)])
        form.addRow(heading)
        self._cards.addWidget(card)
        return form

    @staticmethod
    def _hint(form, text):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        form.addRow(label)

    def _check(self, form, key, text):
        self.fields[key] = QCheckBox(tr(text))
        form.addRow(self.fields[key])
        return self.fields[key]

    def _choice(self, form, key, text):
        self.fields[key] = box = QComboBox()
        box.addItems(CHOICES[key])
        form.addRow(tr(text), box)
        return box

    def _number(self, key, suffix="", decimals=0, step=1):
        box = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            box.setDecimals(decimals)
        box.setRange(*LIMITS[key])
        box.setSuffix(suffix)
        box.setSingleStep(step)
        self.fields[key] = box
        return box

    def _color(self, form, key, text, automatic=True):
        self.fields[key] = ColorField(automatic)
        form.addRow(tr(text), self.fields[key])
        return self.fields[key]

    def _button(self, text, slot):
        button = QPushButton(tr(text))
        button.setAutoDefault(False)
        if slot:
            button.clicked.connect(lambda _checked: slot())
        return button

    @staticmethod
    def _row(*widgets):
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(QLabel(widget) if isinstance(widget, str) else widget)
        row.addStretch()
        return row

    @staticmethod
    def _enable_with(check, *widgets, when=True):
        def update(checked):
            for widget in widgets:
                widget.setEnabled(checked is when)
        check.toggled.connect(update)
        update(check.isChecked())

    def _browse_row(self, field, slot):
        row = QHBoxLayout()
        row.addWidget(field)
        row.addWidget(self._button("Browse", slot))
        return row

    # ------------------------------------------------------------------- pages

    def _general(self):
        form = self._card("Theme")
        self._choice(form, "theme", "Theme")
        accent = self._choice(form, "accent", "Accent colour")
        custom = self._color(form, "accent_custom", "Custom colour", automatic=False)
        accent.currentTextChanged.connect(lambda text: custom.setEnabled(text == "Custom"))
        custom.setEnabled(False)
        form = self._card("Size")
        self._check(form, "restore_window", "Restore window size")
        self._check(form, "auto_scale", "Fit to large screens")
        self._hint(form, "Enlarges the app on screens wider than Full HD, such as 1440p and 4K.")

    def _device(self):
        form = self._card("Startup & ports")
        self._check(form, "auto_connect", "Connect when the app starts")
        self._check(form, "remember_port", "Remember last port")
        self._check(form, "auto_reconnect", "Reconnect automatically")
        refresh = self._check(form, "auto_refresh", "Look for new ports automatically")
        every = self._number("refresh_every", " s")
        form.addRow(tr("Every"), every)
        self._enable_with(refresh, every)
        self._check(form, "simulated", "Use simulated device")
        self._hint(form, "Adds \"Simulated device\" to the port list, to try the app without hardware.")
        form = self._card("Line settings")
        for key, text in (("data_bits", "Data bits"), ("parity", "Parity"), ("stop_bits", "Stop bits"),
                          ("flow", "Flow control")):
            self._choice(form, key, text)
        self._check(form, "dtr", "DTR")
        self._check(form, "rts", "RTS")
        self._hint(form, "These apply the next time you connect. Turning DTR and RTS off can keep an ESP32 or Arduino "
                         "from restarting when you connect.")
        form = self._card("Scanning")
        self._check(form, "auto_start", "Auto-start scan on connect")
        form.addRow(tr("Serial timeout"), self._number("timeout", " ms", step=100))
        form.addRow(tr("Sweep ends after silence"), self._number("quiet_time", " ms", step=100))
        self._hint(form, "Serial timeout is how long the device may stay silent before the app tells you. A sweep counts "
                         "as finished after the second time without a new reading. Slow devices get longer.")

    def _graph(self):
        form = self._card("Axes")
        auto = self._check(form, "autoscale", "Autoscale axes")
        cells = [self._number(key, decimals=2) for key in ("x_min", "x_max", "y_min", "y_max")]
        form.addRow(tr("Horizontal range"), self._row(cells[0], "-", cells[1]))
        form.addRow(tr("Vertical range"), self._row(cells[2], "-", cells[3]))
        self._enable_with(auto, *cells, when=False)
        self._check(form, "axis_labels", "Show axis labels")
        grid = self._check(form, "grid", "Show grid lines")
        strength = self._number("grid_strength", " %", step=5)
        form.addRow(tr("Grid strength"), strength)
        self._enable_with(grid, strength)
        form = self._card("Lines & colours")
        form.addRow(tr("Line thickness"), self._number("line_width", " px"))
        form.addRow(tr("Marker size"), self._number("marker_size", " px"))
        self._color(form, "curve_color", "Intensity colour")
        self._color(form, "absorbance_color", "Absorbance colour")
        self._check(form, "fill", "Fill under the curve")
        form = self._card("Overlays")
        for key, text in (("peak_marker", "Show peak marker"), ("crosshair", "Show crosshair"),
                          ("previous", "Show previous sweep")):
            self._check(form, key, text)

    def _measurement(self):
        form = self._card("Wavelength calibration")
        self._hint(form, "The device sends positions, not wavelengths. Scan two light sources whose wavelengths you "
                         "know (two lasers, for example), read each peak position, and enter both pairs here.")
        check = self._check(form, "calibrated", "Convert positions to nanometres")
        cells = []
        for n in "12":
            pair = self._number("position" + n, decimals=2), self._number("wavelength" + n, " nm", 2)
            form.addRow(tr("Point " + n), self._row(pair[0], "=", pair[1]))
            cells += pair
        self._enable_with(check, *cells)
        form = self._card("Sensor")
        form.addRow(tr("Sensor maximum"), self._number("saturation"))
        self._hint(form, "Readings at the sensor maximum are marked in red. A 12-bit sensor stops at 4095.")

    def _export(self):
        form = self._card("Files")
        self._choice(form, "export_format", "Default export")
        self._hint(form, "Used by auto-save and by Save now (Ctrl+S).")
        self.fields["folder"] = QLineEdit()
        self.fields["folder"].setPlaceholderText(self.settings.folder())
        form.addRow(tr("Save location"), self._browse_row(self.fields["folder"], self._pick_folder))
        self.fields["prefix"] = QLineEdit()
        form.addRow(tr("Filename prefix"), self.fields["prefix"])
        for key, text in (("append_time", "Append date-time"), ("overwrite", "Overwrite existing files"),
                          ("auto_save", "Auto-save on Stop"), ("open_folder", "Open folder after export")):
            self._check(form, key, text)
        form = self._card("CSV")
        self._check(form, "header", "Include column headers")
        for key, text in (("csv_type", "File type"), ("delimiter", "CSV delimiter"),
                          ("decimal_point", "Decimal separator")):
            self._choice(form, key, text)
        form.addRow(tr("Decimal precision"), self._number("decimals"))
        self._choice(form, "encoding", "Encoding")
        self._choice(form, "line_ending", "Line ending")
        form = self._card("Graph picture")
        self._choice(form, "graph_format", "Picture format")
        form.addRow(tr("PNG width"), self._number("png_width", " px", step=100))
        height = self._number("png_height", " px", step=100)
        height.setSpecialValueText("Automatic")
        form.addRow(tr("PNG height"), height)
        form.addRow(tr("PNG DPI"), self._number("png_dpi", step=10))
        self._check(form, "png_transparent", "Transparent background")
        self._hint(form, "SVG stays sharp at any size, so it ignores DPI. JPEG cannot be transparent.")

    def _safety(self):
        form = self._card("Warnings")
        for key, text in (("confirm_disconnect", "Confirm before disconnect"),
                          ("confirm_clear", "Confirm before clear graph"),
                          ("warn_replace", "Warn before a new scan replaces unsaved data"),
                          ("warn_quit", "Warn on quit if unsaved")):
            self._check(form, key, text)
        form = self._card("History")
        history = self._check(form, "keep_history", "Keep autosave history")
        count = self._number("keep_sessions")
        form.addRow(tr("Keep last sessions"), count)
        self._enable_with(history, count)
        self._hint(form, "Every finished scan is stored, and the oldest are removed. Open them again from Reports.")

    def _interface(self):
        form = self._card("Size")
        scale, slider = self._number("scale", " %", step=5), QSlider(Qt.Horizontal)
        slider.setRange(*LIMITS["scale"])
        slider.setPageStep(10)
        slider.valueChanged.connect(scale.setValue)
        scale.valueChanged.connect(slider.setValue)
        row = QHBoxLayout()
        row.addWidget(slider, 1)
        row.addWidget(scale)
        form.addRow(tr("UI scale"), row)
        self._hint(form, "The scale is limited so that the window always fits on your screen.")
        form.addRow(tr("Icon size"), self._number("icon_size", " px", step=2))
        self._choice(form, "density", "UI density")
        self._check(form, "large_targets", "Larger hit targets")
        form = self._card("Style")
        self.fields["font"] = fonts = QComboBox()
        installed = set(QFontDatabase().families())
        for name in FONTS:
            if name in installed or name == DEFAULTS["font"]:
                fonts.addItem(name)
                fonts.setItemData(fonts.count() - 1, QFont(name), Qt.FontRole)
        form.addRow(tr("Base font"), fonts)
        form.addRow(tr("Text size"), self._number("font_size", " pt"))
        self._choice(form, "corners", "Corner radius")

    def _accessibility(self):
        form = self._card("Accessibility")
        self._check(form, "high_contrast", "High-contrast mode")
        self._check(form, "focus_outline", "Show focus outline")
        self._check(form, "reduce_motion", "Reduce animations")
        self._choice(form, "color_blind", "Colour-blind mode")
        self._hint(form, "Changes the colours of buttons, cards and warnings. The wavelength strip keeps its real "
                         "colours.")

    def _region(self):
        form = self._card("Language")
        self._choice(form, "language", "Language")
        self._hint(form, "Translates the main window and these settings. Messages, help and PDF reports stay in "
                         "English. Reopen this window to see it in the new language.")
        form = self._card("Formats")
        self._choice(form, "number_format", "Number format")
        self._choice(form, "date_format", "Date format")
        self._choice(form, "time_format", "Time format")
        self._hint(form, "CSV files have their own number settings, under Data & export.")

    def _feedback(self):
        form = self._card("Feedback & hints")
        self._check(form, "tooltips", "Show tooltips")
        self._check(form, "status_badge", "Show connection status badge")
        self._choice(form, "notifications", "Notification style")

    def _shortcuts(self):
        form = self._card("Shortcuts")
        self._hint(form, "Click a field and press the new keys. Two actions cannot share the same keys.")
        for key, (text, _) in SHORTCUTS.items():
            self.fields[key] = KeyField()
            form.addRow(tr(text), self.fields[key])

    def _performance(self):
        form = self._card("Performance")
        preset = self._choice(form, "preset", "Preset")
        form.addRow(tr("Read interval"), self._number("read_interval", " ms", step=10))
        form.addRow(tr("Screen updates"), self._number("refresh_rate", " per second"))
        self._check(form, "antialias", "Antialias lines")
        self._check(form, "thin_out", "Thin out very long scans on screen")
        self._hint(form, "Fewer screen updates use less battery. Thinning out only affects drawing: measurements and "
                         "files always use every reading.")

        def use_preset(name):
            for key, value in zip(PRESET_KEYS, PRESETS.get(name, ())):
                self._set(key, value)

        def match_preset(*_):
            values = tuple(self._get(key) for key in PRESET_KEYS)
            name = next((name for name, preset_values in PRESETS.items() if preset_values == values), "Custom")
            preset.blockSignals(True)
            preset.setCurrentText(name)
            preset.blockSignals(False)
        preset.textActivated.connect(use_preset)
        self.use_preset = use_preset
        for key in PRESET_KEYS:
            field = self.fields[key]
            (field.toggled if isinstance(field, QCheckBox) else field.valueChanged).connect(match_preset)

    def _diagnostics(self):
        form = self._card("Raw data log")
        raw = self._check(form, "raw_log", "Record everything the device sends")
        stamp = self._check(form, "raw_time", "Add the time to each line")
        days = self._number("raw_days", " days")
        days.setSpecialValueText("Never")
        form.addRow(tr("Delete logs older than"), days)
        self._enable_with(raw, stamp, days)
        form.addRow(self._row(self._button("Open log folder", self._open_raw_folder)))
        self._hint(form, "One text file for each scan. Useful when the readings look wrong.")
        form = self._card("App log")
        self._choice(form, "log_level", "Log level")
        self.fields["log_file"] = QLineEdit()
        self.fields["log_file"].setPlaceholderText(self.settings.log_file())
        form.addRow(tr("Log file"), self._browse_row(self.fields["log_file"], self._pick_log))

    def _about(self):
        card = QFrame()
        card.setProperty("card", True)
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 16, 16, 16)
        row.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(QPixmap(theme.resource_path("Icons/letter-s.png")).scaled(
            64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        title = QLabel(about.APP_NAME)
        title.setObjectName("appTitle")
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(title)
        for text in ("Spectrophotometer software", f"Version {about.APP_VERSION}"):
            label = QLabel(text)
            label.setObjectName("hint")
            words.addWidget(label)
        row.addWidget(logo)
        row.addLayout(words, 1)
        self._cards.addWidget(card)
        for heading, facts in (("Application", about.application()), ("System", about.system()),
                               ("Libraries", about.libraries())):
            form = self._card(heading)
            for name, value in facts.items():
                label = QLabel(value)
                label.setWordWrap(True)
                label.setTextInteractionFlags(Qt.TextSelectableByMouse)
                form.addRow(name, label)
        self.copy_button = self._button("Copy system information", self._copy_info)
        form.addRow(self._row(self.copy_button))
        form = self._card("Support")
        self.support_button = self._button("Contact Support", None)
        self.bug_button = self._button("Report Bug", None)
        about.mail_menu(self.support_button, "Support request")
        about.mail_menu(self.bug_button, "Bug report")
        form.addRow(self._row(self.support_button, self.bug_button))
        form = self._card("Updates")
        self.update_button = self._button("Check for updates", self.check_updates)
        self.update_label = QLabel(f"You have version {about.APP_VERSION}.")
        self.update_label.setObjectName("hint")
        self.update_label.setWordWrap(True)
        form.addRow(self._row(self.update_button))
        form.addRow(self.update_label)
        self._hint(form, f"Copyright \u00a9 2026 {about.DEVELOPER}")

    # ----------------------------------------------------------------- actions

    def _copy_info(self):
        about.copy_system_info()
        self.copy_button.setText("Copied")

    def _open_raw_folder(self):
        os.makedirs(self.settings.raw_folder(), exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.settings.raw_folder()))

    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Save location"), self.settings.folder())
        if path:
            self.fields["folder"].setText(path)

    def _pick_log(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Log file"), self.settings.log_file(), "Log files (*.log)")
        if path:
            self.fields["log_file"].setText(path)

    def check_updates(self):
        self.update_button.setEnabled(False)
        self.update_label.setText("Checking...")
        self.update_check = UpdateCheck(self)
        self.update_check.answered.connect(self._show_update)
        self.update_check.start()

    def _show_update(self, text):
        self.update_label.setText(text)
        self.update_button.setEnabled(True)

    # ------------------------------------------------------------------ values

    def _set(self, key, value):
        field = self.fields[key]
        if isinstance(field, QCheckBox):
            field.setChecked(value)
        elif isinstance(field, QComboBox):
            field.setCurrentText(value)
        elif isinstance(field, QLineEdit):
            field.setText(value)
        else:
            field.setValue(value)

    def _get(self, key):
        field = self.fields[key]
        if isinstance(field, QCheckBox):
            return field.isChecked()
        if isinstance(field, QComboBox):
            return field.currentText()
        return field.text().strip() if isinstance(field, QLineEdit) else field.value()

    def _load(self, values):
        for key in self.fields:
            self._set(key, values[key])

    def values(self):
        return {key: self._get(key) for key in self.fields}

    @staticmethod
    def _problem(values):
        """The page to open and what to fix, or None."""
        if values["calibrated"] and (values["position1"] == values["position2"]
                                     or values["wavelength1"] == values["wavelength2"]):
            return "Measurement", "The two calibration points must have different positions and different wavelengths."
        if not values["autoscale"] and (values["x_min"] >= values["x_max"] or values["y_min"] >= values["y_max"]):
            return "Graph", "In the graph ranges, the first value must be smaller than the second."
        if set(values["prefix"]) & set('\\/:*?"<>|'):
            return "Data & export", 'The file name cannot contain any of these: \\ / : * ? " < > |'
        if 0 < values["png_height"] < 400:
            return "Data & export", "PNG height must be at least 400 px, or 0 for automatic."
        if values["decimal_point"] == "," and values["delimiter"] == "Comma":
            return "Data & export", ("The decimal separator and the CSV delimiter cannot both be a comma. "
                                     "Choose Semicolon as the delimiter.")
        used = {}
        for key, (text, _) in SHORTCUTS.items():
            if values[key] and values[key] in used:
                return "Shortcuts", f"{values[key]} is used for both \"{used[values[key]]}\" and \"{text}\"."
            used[values[key]] = text
        return None

    def _checked_values(self):
        values = self.values()
        problem = self._problem(values)
        if problem:
            self.open_page(problem[0])
            QMessageBox.warning(self, "Check the settings", problem[1])
            return None
        return values

    def show_preview(self):
        values = self._checked_values()
        if values is not None:
            self.settings.preview = values
            self.applied.emit()
            self.restyle()

    def apply(self):
        values = self._checked_values()
        if values is None:
            return False
        self.settings.preview = {}
        for key, value in values.items():
            self.settings[key] = value
        self.applied.emit()
        self.restyle()
        return True

    def accept(self):
        if self.apply():
            super().accept()

    def reject(self):
        if self.settings.preview:
            self.settings.preview = {}
            self.applied.emit()
        super().reject()

    def done(self, result):
        if self.update_check is not None:
            self.update_check.wait(9000)
        super().done(result)
