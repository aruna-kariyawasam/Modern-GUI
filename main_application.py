"""SpectroPro Ultra: main window of the spectrophotometer application."""
import datetime
import logging
import os
import sys
import time
import traceback

import numpy as np
import pyqtgraph as pg
import serial
from PyQt5.QtCore import QEvent, QObject, QPropertyAnimation, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (QAbstractButton, QApplication, QDialog, QDialogButtonBox, QFileDialog, QGraphicsOpacityEffect,
                             QLabel, QLayout, QListWidget, QListWidgetItem, QMessageBox, QShortcut, QTabWidget,
                             QTextBrowser, QVBoxLayout, QWidget)

import theme
from about import APP_NAME
from data_processor import RawLog, ScanData, analyse
from ModernSpectro import Ui_Form
from regional import Region, set_language, tr
from report import ReportDialog, draw_graph, write_pdf
from serial_handler import SIMULATED, SerialHandler
from settings_dialog import DELIMITERS, ENCODINGS, LINE_ENDINGS, SHORTCUTS, Settings, SettingsDialog
from spectrum_bar import wavelength_brush

BAUD_RATES = ["9600", "19200", "38400", "57600", "115200", "230400"]
ICONS = {"settingBtn": "settings", "reportBtn": "report", "helpBtn": "help", "refreshBtn": "refresh",
         "connectBtn": "plug", "setRefBtn": "target", "clearRefBtn": "remove", "exportCSV": "table",
         "exportPNG": "image", "exportFullReport": "report", "exportSS": "camera", "openBtn": "table", "zoomBtn": "zoom",
         "clearGrpBtn": "clear", "stopScanBtn": "stop", "startScanBtn": "play"}
ICON_HUES = dict(theme.BUTTON_HUES, settingBtn="cyan", reportBtn="amber", helpBtn="violet")
HELP = """
<h2>Quick guide</h2>
<ol>
<li><b>Connect.</b> Choose the COM port and the baud rate used by your device, then press Connect. If the port is
missing, plug the device in and press Refresh.</li>
<li><b>Scan.</b> <i>Single</i> stops after one sweep. <i>Continuous</i> keeps scanning: each new sweep replaces the last
one, which stays visible as a faint line. If you stop part-way through a later sweep, the last complete one is kept.</li>
<li><b>Absorbance.</b> Scan the blank and press Set Ref. Then scan the sample and tick Show absorbance.</li>
<li><b>Zoom.</b> Press Zoom and drag a box on the graph, or use the mouse wheel. Reset View shows everything again.</li>
<li><b>Export.</b> Save the readings (CSV), the graph, a PDF report or a picture of the screen. Reports lists your PDFs
and autosaved scans.</li>
<li><b>Open CSV.</b> Shows a scan that you saved earlier, also from the first version of the app. To see its
absorbance, open the blank, press Set Ref, then open the sample.</li>
</ol>
<h3>Position or wavelength?</h3>
<p>The device sends positions. They are shown as positions until you enter two known wavelengths in
Settings &gt; Measurement. The coloured strip under the graph then shows the real colour of each wavelength.</p>
<h3>Measurements</h3>
<ul>
<li>Area, width, centroid and SNR are measured above the background light.</li>
<li><b>Width (FWHM)</b> belongs to the tallest peak only. It shows a dash if the peak runs off the end of the scan.</li>
<li><b>SNR</b> is peak height divided by point-to-point noise. Below 5 there is no clear peak, so width and centroid
show a dash.</li>
<li>Red points are at the sensor's maximum. The true peak is higher, so reduce the light or the exposure.</li>
</ul>
<p>No device? Choose <i>Simulated device</i> as the port to try the app. Press Ctrl+S to save a scan straight away.</p>
"""


def measurement_texts(metrics, calibrated, digits, region):
    """Values as shown to the user, by measurement. A dash means it cannot be measured."""
    unit = " nm" if calibrated else ""

    def text(key, decimals, suffix=""):
        value = metrics.get(key)
        return "-" if value is None else region.number(value, decimals) + suffix
    return {"peakValue": text("peak", 1, unit), "centroid": text("centroid", 2, unit),
            "maxIntensity": text("maximum", digits), "auc": text("auc", digits),
            "fwhm": text("fwhm", 2, unit), "snr": text("snr", 1)}


class TooltipSwitch(QObject):
    """Turns every tooltip in the app off when the user does not want them."""
    enabled = True

    def eventFilter(self, _widget, event):
        return event.type() == QEvent.ToolTip and not self.enabled


class MainApp(QWidget):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings()
        self.ui = Ui_Form()
        self.ui.setupUi(self)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(theme.resource_path("Icons/letter-s.png")))
        self.serial = SerialHandler(self)
        self.data = ScanData()
        self.unsaved = False
        self.simulated = False
        self.reference_simulated = False
        self.scan_time = None
        self.opened_file = ""
        self.zoomed = False
        self.scan_finished = False
        self._metric_columns = 6
        self._open_widths = (0, 0)      # Open CSV as an icon only, and with its text
        self._no_reply = 5.0            # seconds
        self.region = Region()
        self.raw_log = None
        self._watching_screen = False
        self._side_height = 0
        self._drawn = {}                # what is on screen already, to skip needless drawing
        self._measured = 0.0
        self._wanted_port = ""          # port to return to after a lost connection
        self.metrics = {}
        self._dirty = False
        self._last_data = 0.0
        self._longest_gap = 0.0
        self._setup_controls()
        self._setup_plot()
        self._setup_banner()
        self._connect_signals()
        self.apply_settings()
        if self.settings["restore_window"]:
            geometry = self.settings.store.value("v2/geometry")
            if geometry:
                self.restoreGeometry(geometry)
        self.refresh_ports()
        self.show_connection(False, "")
        if self.settings["auto_connect"] and self.settings["port"] == self.ui.comPort.currentData():
            QTimer.singleShot(0, self.open_connection)

    # ------------------------------------------------------------------ set-up

    def _setup_controls(self):
        ui = self.ui
        ui.spectrumBar.follow(ui.plotWidget)
        ui.baudRate.addItems(BAUD_RATES)
        # What the layout file says, before scaling, density and language are applied.
        self._base_layouts = [(layout, layout.getContentsMargins(), layout.spacing())
                              for layout in self.findChildren(QLayout)]
        self._english = [(widget, widget.text()) for widget in self.findChildren((QLabel, QAbstractButton))
                         if widget.text() and widget not in (ui.titleLabel, ui.statusLabel)]
        ui.scanMode.addItems(["Continuous", "Single"])
        ui.plotMode.addItems(["Line", "Scatter"])
        for box, key in ((ui.baudRate, "baud"), (ui.scanMode, "scan_mode"), (ui.plotMode, "plot_mode")):
            box.setCurrentText(self.settings[key])
        for box in (ui.comPort, ui.baudRate, ui.scanMode, ui.plotMode):
            box.installEventFilter(self)
        ui.warningLabel.hide()

    def eventFilter(self, box, event):
        """Scrolling the side bar must not change a dropdown that happens to be under the mouse."""
        if event.type() == QEvent.Wheel:
            event.ignore()
            return True
        return super().eventFilter(box, event)

    def _tint_icons(self):
        c = self.colors
        special = {"startScanBtn": "#ffffff", "stopScanBtn": c["danger"],
                   "connectBtn": c["danger"] if self.serial.is_connected() else "#ffffff"}
        for name, file in ICONS.items():
            button = getattr(self.ui, name)
            button.setIcon(theme.icon(file, special.get(name) or c[ICON_HUES[name]], c["disabled"], self.look.icon))
            button.setIconSize(QSize(self.look.icon, self.look.icon))

    def _setup_plot(self):
        plot = self.ui.plotWidget
        plot.setMenuEnabled(False)
        for side in ("left", "bottom"):
            plot.getAxis(side).enableAutoSIPrefix(False)        # show 0.8, not 800 (x0.001)
        plot.hideButtons()
        self.previous_curve = plot.plot(connect="finite")
        self.curve = plot.plot(connect="finite")
        self.saturated_points = plot.plot(pen=None, symbol="o", symbolSize=7, symbolBrush="#ff3b3b", symbolPen=None)
        self.peak_line = pg.InfiniteLine(angle=90)
        self.cross_x, self.cross_y = pg.InfiniteLine(angle=90), pg.InfiniteLine(angle=0)
        self.cross_text = pg.TextItem(anchor=(0, 1))
        for item in (self.peak_line, self.cross_x, self.cross_y, self.cross_text):
            plot.addItem(item, ignoreBounds=True)
            item.hide()
        plot.scene().sigMouseMoved.connect(self.move_crosshair)
        plot.getViewBox().sigRangeChangedManually.connect(self.view_changed)

    def _connect_signals(self):
        ui = self.ui
        for button, slot in ((ui.connectBtn, self.toggle_connection), (ui.refreshBtn, self.refresh_ports),
                             (ui.startScanBtn, self.start_scan), (ui.stopScanBtn, self.stop_scan),
                             (ui.clearGrpBtn, self.clear_graph), (ui.openBtn, self.open_csv), (ui.zoomBtn, self.toggle_zoom),
                             (ui.setRefBtn, self.set_reference), (ui.clearRefBtn, self.clear_reference),
                             (ui.exportCSV, self.export_csv), (ui.exportPNG, self.export_png),
                             (ui.exportSS, self.export_screenshot), (ui.exportFullReport, self.export_report),
                             (ui.settingBtn, self.open_settings), (ui.reportBtn, self.show_reports),
                             (ui.helpBtn, self.show_help)):
            button.clicked.connect(lambda _checked, slot=slot: slot())
        ui.absorbanceCheck.toggled.connect(self.toggle_absorbance)
        ui.plotMode.currentTextChanged.connect(self.change_plot_mode)
        ui.scanMode.currentTextChanged.connect(lambda text: self._remember("scan_mode", text))
        ui.baudRate.currentTextChanged.connect(lambda text: self._remember("baud", text))
        self.serial.points_received.connect(self.add_points)
        self.serial.connection_changed.connect(self.show_connection)
        self.serial.connection_lost.connect(self.connection_lost)
        self.serial.on_raw = self._log_raw
        self.shortcuts = {}
        for key, action in {
                "key_connect": ui.connectBtn.click, "key_refresh": ui.refreshBtn.click,
                "key_start": ui.startScanBtn.click, "key_stop": ui.stopScanBtn.click,
                "key_clear": ui.clearGrpBtn.click, "key_zoom": ui.zoomBtn.click, "key_reference": ui.setRefBtn.click,
                "key_absorbance": ui.absorbanceCheck.click, "key_save": self.save_default,
                "key_open": ui.openBtn.click, "key_csv": ui.exportCSV.click, "key_graph": ui.exportPNG.click,
                "key_report": ui.exportFullReport.click, "key_screen": ui.exportSS.click,
                "key_theme": self.switch_theme, "key_full_screen": self.toggle_full_screen,
                "key_settings": ui.settingBtn.click, "key_help": ui.helpBtn.click, "key_exit": self.close}.items():
            self.shortcuts[key] = QShortcut(self)
            self.shortcuts[key].activated.connect(action)
        self.port_timer = QTimer(self)
        self.port_timer.timeout.connect(self._look_for_ports)
        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.setInterval(2000)
        self.reconnect_timer.timeout.connect(self._try_to_reconnect)
        self.tooltip_switch = TooltipSwitch(self)
        QApplication.instance().installEventFilter(self.tooltip_switch)
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self.tick)

    def _remember(self, key, value):
        self.settings[key] = value

    def apply_settings(self):
        settings, app = self.settings, QApplication.instance()
        self.look = look = theme.Look(settings, self.screen().availableSize())
        self.dark, self.colors = look.dark, look.c
        set_language(settings["language"])
        self.region = Region(settings["number_format"], settings["date_format"], settings["time_format"])
        sheet = theme.stylesheet(look)
        if app.styleSheet() != sheet:           # restyling every control is the slow part, so only when needed
            app.setPalette(theme.palette(look.c))
            app.setStyleSheet(sheet)
        TooltipSwitch.enabled = settings["tooltips"]
        for effect in (Qt.UI_AnimateCombo, Qt.UI_AnimateMenu, Qt.UI_FadeMenu, Qt.UI_AnimateTooltip):
            app.setEffectEnabled(effect, not settings["reduce_motion"])
        self.serial.configure(settings["read_interval"], settings["timeout"])
        self.serial.options = {key: settings[key] for key in ("data_bits", "parity", "stop_bits", "flow", "dtr", "rts")}
        self.tick_timer.setInterval(round(1000 / settings["refresh_rate"]))
        for key, shortcut in self.shortcuts.items():
            shortcut.setKey(QKeySequence(settings[key], QKeySequence.PortableText))
        self._show_shortcuts()
        if settings["auto_refresh"]:
            self.port_timer.start(settings["refresh_every"] * 1000)
        else:
            self.port_timer.stop()
        for curve in (self.curve, self.previous_curve):
            curve.setDownsampling(auto=settings["thin_out"], method="peak")
            curve.setClipToView(settings["thin_out"])
        self._drawn.clear()
        self._no_reply = settings["timeout"] / 1000
        self.data.calibration = settings.calibration()
        self.data.saturation = settings["saturation"]
        set_up_log(settings)
        self._translate()
        self._resize_controls()
        self._style_plot()
        self.ui.spectrumBar.setVisible(self.data.calibrated)
        self.ui.connectionStatus.setVisible(settings["status_badge"])
        self._tint_icons()
        theme.match_title_bar(self, self.dark)
        self.reset_view()
        self.redraw()
        self._fit_side_bar()

    def _show_shortcuts(self):
        """Add the keys to each button's tooltip."""
        for key, name in (("key_connect", "connectBtn"), ("key_refresh", "refreshBtn"), ("key_start", "startScanBtn"),
                          ("key_stop", "stopScanBtn"), ("key_clear", "clearGrpBtn"), ("key_zoom", "zoomBtn"),
                          ("key_reference", "setRefBtn"), ("key_open", "openBtn"), ("key_csv", "exportCSV"), ("key_graph", "exportPNG"),
                          ("key_report", "exportFullReport"), ("key_screen", "exportSS"),
                          ("key_settings", "settingBtn"), ("key_help", "helpBtn")):
            keys = QKeySequence(self.settings[key]).toString(QKeySequence.NativeText)
            getattr(self.ui, name).setToolTip(SHORTCUTS[key][0] + (f"  ({keys})" if keys else ""))

    def switch_theme(self):
        self.settings["theme"] = "Light" if self.dark else "Dark"
        self.apply_settings()

    def toggle_full_screen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def _translate(self):
        for widget, english in self._english:
            widget.setText(tr(english))
        self.ui.connectBtn.setText(tr("Disconnect" if self.serial.is_connected() else "Connect"))
        if not self.serial.is_connected():
            self.ui.connectionStatus.setText("○  " + tr("Disconnected"))
        else:
            self.ui.connectionStatus.setText("●  " + self.connected_to)

    def _resize_controls(self):
        """Apply scale, density, icon size and larger hit targets to every control."""
        look, ui = self.look, self.ui
        for layout, margins, spacing in self._base_layouts:
            layout.setContentsMargins(*(round(margin * look.space) for margin in margins))
            layout.setSpacing(round(spacing * look.space))
        for widget in [getattr(ui, name) for name in ICONS] + [ui.comPort, ui.baudRate, ui.scanMode, ui.plotMode]:
            widget.setMinimumHeight(look.row)
        size, ratio = round(30 * look.scale), self.devicePixelRatioF()
        logo = QPixmap(theme.resource_path("Icons/letter-s.png")).scaled(
            QSize(size, size) * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        logo.setDevicePixelRatio(ratio)
        ui.logoLabel.setPixmap(logo)

    def _fit_side_bar(self):
        """Wide enough for the longest label, whatever the language, font and icon size."""
        ui = self.ui
        for widget in ui.sideContents.findChildren(QWidget) + [getattr(ui, name) for name in ICONS]:
            widget.ensurePolished()
            widget.updateGeometry()
        self._space_side_bar(1)
        for layout, _, _ in self._base_layouts:
            layout.invalidate()
        ui.sideLayout.activate()
        self._side_height = ui.sideContents.minimumSizeHint().height()
        needed = ui.sideContents.minimumSizeHint().width() + 14
        ui.sideBar.setFixedWidth(max(needed, round(292 * self.look.scale)))
        widths = []
        for text in ("", tr("Open CSV")):
            ui.openBtn.setText(text)
            widths.append(ui.openBtn.sizeHint().width() + ui.plotToolbar.spacing())
        self._open_widths = tuple(widths)
        ui.openBtn.setAccessibleName(tr("Open CSV"))
        self._arrange_metrics()
        space = self.screen().availableSize()
        self.setMinimumSize(min(ui.sideBar.width() + self._toolbar_width() + round(90 * self.look.scale),
                                space.width()),
                            min(round(430 * self.look.scale), space.height()))

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_side_bar()
        if not self._watching_screen:
            self._watching_screen = True
            self.windowHandle().screenChanged.connect(lambda _screen: self.apply_settings())

    def _style_plot(self):
        plot = self.ui.plotWidget
        plot.setBackground(self.colors["card"])
        plot.showGrid(self.settings["grid"], self.settings["grid"], self.settings["grid_strength"] / 100)
        for side in ("left", "bottom"):
            plot.getAxis(side).setPen(self.colors["disabled"])
            plot.getAxis(side).setTextPen(self.colors["muted"])
        self.peak_line.setPen(pg.mkPen(self.colors["warning"], style=Qt.DashLine))
        for line in (self.cross_x, self.cross_y):
            line.setPen(pg.mkPen(self.colors["muted"], style=Qt.DotLine))
        self.cross_text.setColor(self.colors["text"])

    # ----------------------------------------------------------- notifications

    def _setup_banner(self):
        self.banner = QLabel(self)
        self.banner.setObjectName("banner")
        self.banner.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.banner.hide()
        effect = QGraphicsOpacityEffect(self.banner)
        self.banner.setGraphicsEffect(effect)
        self._fade = QPropertyAnimation(effect, b"opacity", self)
        self._fade.setDuration(350)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self.banner.hide)
        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self._close_banner)

    def notify(self, text):
        """Tell the user about something that worked, in the way chosen in the settings."""
        self.say(text)
        style = self.settings["notifications"]
        if style == "Dialog":
            QMessageBox.information(self, APP_NAME, text)
        elif style == "Banner":
            self._fade.stop()
            self.banner.graphicsEffect().setOpacity(1.0)
            self.banner.setText(self.banner.fontMetrics().elidedText(text, Qt.ElideMiddle, self.ui.plotCard.width() - 80))
            self.banner.adjustSize()
            card = self.ui.plotCard
            corner = card.mapTo(self, card.rect().bottomLeft())
            self.banner.move(corner.x() + (card.width() - self.banner.width()) // 2,
                             corner.y() - self.banner.height() - round(40 * self.look.scale))
            self.banner.show()
            self.banner.raise_()
            self._banner_timer.start(2600)

    def _close_banner(self):
        if self.settings["reduce_motion"]:
            self.banner.hide()
        else:
            self._fade.start()

    # -------------------------------------------------------------- connection

    def _fill_ports(self):
        """Update the port list, keeping the chosen port. Returns the real ports found."""
        box, ports = self.ui.comPort, self.serial.available_ports()
        wanted = box.currentData() or (self.settings["port"] if self.settings["remember_port"] else "")
        names = [device for device, _ in ports] + ([SIMULATED] if self.settings["simulated"] else [])
        if names != [box.itemData(row) for row in range(box.count())]:
            box.clear()
            for device, description in ports:
                box.addItem(device, device)
                box.setItemData(box.count() - 1, description, Qt.ToolTipRole)
            if self.settings["simulated"]:
                box.addItem(SIMULATED, SIMULATED)
            box.setCurrentIndex(max(box.findData(wanted), 0))
        return ports

    def refresh_ports(self):
        ports = self._fill_ports()
        self.say(f"Found {len(ports)} port{'' if len(ports) == 1 else 's'}." if ports else
                 "No device found. Plug it in and press Refresh.")

    def _look_for_ports(self):
        if not self.serial.is_connected() and not self.ui.comPort.view().isVisible():
            self._fill_ports()

    def toggle_connection(self):
        if self.reconnect_timer.isActive():
            self._stop_reconnecting()
            self.say("Stopped trying to reconnect.")
            return
        if not self.serial.is_connected():
            self.open_connection()
            return
        if self.settings["confirm_disconnect"] and QMessageBox.question(
                self, "Disconnect", "Disconnect the device? Your readings stay on screen.",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Yes) != QMessageBox.Yes:
            return
        self.stop_scan()
        self.serial.close()
        self.notify("Disconnected. Your last scan is still here.")

    def open_connection(self):
        port, baud = self.ui.comPort.currentData(), self.ui.baudRate.currentText()
        if not port:
            QMessageBox.warning(self, "No port selected", "Plug in the device, press Refresh, then choose its port.")
            return
        try:
            self.serial.open(port, baud)
        except (serial.SerialException, OSError, ValueError) as error:
            hint = ("Another program may be using this port. Close it and try again."
                    if "denied" in str(error).lower() else "Check the cable, then press Refresh and try again.")
            logging.error("Could not open %s: %s", port, error)
            QMessageBox.critical(self, "Could not connect", f"{port} could not be opened. {hint}\n\n{error}")
            return
        self._connected(port)

    def _connected(self, port):
        self.settings["port"] = port
        if self.settings["auto_start"]:
            self.start_scan()
        else:
            self.notify("Connected. Press Start scan.")

    def _try_to_reconnect(self):
        """Quietly look for the lost device every two seconds, until it is back or the user gives up."""
        if self._wanted_port not in [device for device, _ in self.serial.available_ports()]:
            return
        try:
            self.serial.open(self._wanted_port, self.ui.baudRate.currentText())
        except (serial.SerialException, OSError, ValueError):
            return
        self.reconnect_timer.stop()
        self._connected(self._wanted_port)

    def _stop_reconnecting(self):
        self.reconnect_timer.stop()
        self.show_connection(False, "")

    def show_connection(self, connected, description):
        ui = self.ui
        self.connected_to = description
        ui.connectionStatus.setText(("●  " if connected else "○  ") + (description if connected else tr("Disconnected")))
        ui.connectBtn.setText(tr("Disconnect" if connected else "Connect"))
        for widget in (ui.connectionStatus, ui.connectBtn):
            widget.setProperty("connected", connected)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self._tint_icons()
        for widget in (ui.comPort, ui.baudRate, ui.refreshBtn):
            widget.setEnabled(not connected)
        self.update_buttons()

    def connection_lost(self, message):
        self._scan_ended(finished=False)
        if self.settings["auto_reconnect"] and self.serial.port_name != SIMULATED:
            self._wanted_port = self.serial.port_name
            self.reconnect_timer.start()
            self.ui.connectBtn.setText(tr("Cancel"))
            self.say(f"Connection lost. Your readings are kept. Waiting for {self._wanted_port} to come back...")
            return
        self.say("Connection lost. The readings received so far are kept.")
        QMessageBox.critical(self, "Connection lost", message)

    # ---------------------------------------------------------------- scanning

    def start_scan(self):
        if not self.serial.is_connected():
            QMessageBox.warning(self, "Not connected", "Choose a port and press Connect first.")
            return
        if self.serial.scan_active or not self.may_discard("start a new scan", "warn_replace"):
            return
        self.data.clear()
        self.unsaved = False
        self.simulated, self.opened_file = self.serial.port_name == SIMULATED, ""
        self.scan_finished = False
        self._last_data, self._longest_gap = time.monotonic(), 0.0
        self._open_raw_log()
        if self.serial.start_scan():
            self.say("Scanning. Waiting for the first reading...")
            self.tick_timer.start()
        self.redraw()

    def stop_scan(self):
        if self.serial.scan_active:
            self.serial.stop_scan()
            self._scan_ended(finished=False)

    def _scan_ended(self, finished):
        if self.scan_finished:
            return
        self.scan_finished = True
        self._close_raw_log()
        kept_earlier = not finished and bool(self.data.complete)
        self.data.end_scan(finished)
        self.redraw()
        count = len(self.data.points)
        self.say("The scan ended without any readings." if not count else
                 f"Stopped. Showing the last complete sweep ({count} points)." if kept_earlier else
                 f"Scan finished: {count} points.")
        if count and self.settings["keep_history"]:
            self._store_in_history()
        if count and self.settings["auto_save"]:
            self.save_default()

    def add_points(self, points):
        now = time.monotonic()
        if self.data.points:
            self._longest_gap = max(self._longest_gap, now - self._last_data)
        self._last_data = now
        for x, y in points:
            if self.data.starts_new_sweep(x):
                if self.ui.scanMode.currentText() == "Single":
                    self._finish_single()
                    return
                self.data.finish_sweep()
            self.data.add(x, y)
        self.unsaved = True
        self.scan_time = datetime.datetime.now()
        logging.debug("Received %d readings", len(points))
        self._dirty = True
        if not self.tick_timer.isActive():
            self.tick_timer.start()

    def _open_raw_log(self):
        self._close_raw_log()
        if self.settings["raw_log"]:
            try:
                self.raw_log = RawLog(self.settings.raw_folder(), self.settings["raw_time"], self.settings["raw_days"])
            except OSError as error:
                logging.error("The raw data log could not be started: %s", error)

    def _log_raw(self, lines):
        if self.raw_log:
            try:
                self.raw_log.write(lines)
            except OSError as error:            # a full disk must not stop the scan
                logging.error("The raw data log stopped: %s", error)
                self._close_raw_log()

    def _close_raw_log(self):
        log, self.raw_log = self.raw_log, None
        if log:
            try:
                log.close()
            except OSError as error:
                logging.error("The raw data log is incomplete: %s", error)

    def _finish_single(self):
        self.serial.stop_scan()
        self._scan_ended(finished=True)

    def tick(self):
        """Runs only during a scan: draw new readings, and notice when the device has finished or gone quiet."""
        if self._dirty:
            self.redraw(measure=not self.serial.scan_active or time.monotonic() - self._measured > 0.25)
            sweep = f"Sweep {self.data.sweeps + 1}: " if self.data.sweeps else ""
            if self.serial.scan_active:
                self.say(f"Scanning. {sweep}{len(self.data.points)} points")
        if not self.serial.scan_active:
            self.tick_timer.stop()
            return
        quiet = time.monotonic() - self._last_data
        if self.data.points and quiet > max(self.settings["quiet_time"] / 1000, 10 * self._longest_gap):
            if self.ui.scanMode.currentText() == "Single":
                self._finish_single()
            else:                           # the device stops after each sweep, so ask for the next one
                self.data.finish_sweep()
                self._last_data = time.monotonic()
                self.serial.start_scan()
        elif not self.data.points and quiet > self._no_reply:
            self.say("No readings from the device. Check that the baud rate matches and the device is ready.")

    def clear_graph(self):
        if self.serial.scan_active:
            self.stop_scan()
        if not self.may_discard("clear the graph", "confirm_clear"):
            return
        self.data.clear()
        self.unsaved = False
        self.reset_view()
        self.redraw()
        self.say("Graph cleared." + (" The reference is still set." if self.data.reference else ""))

    def may_discard(self, action, setting):
        """Ask before readings are lost, if the user wants that. Returns False if the user cancels."""
        if not self.data.points or not self.settings[setting]:
            return True
        if not self.unsaved:
            return setting != "confirm_clear" or QMessageBox.question(
                self, "Clear graph", "Clear the graph? This scan has already been saved.",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Yes) == QMessageBox.Yes
        answer = QMessageBox.question(
            self, "Unsaved scan", f"This scan has not been saved. Save it before you {action}?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        return self.export_csv() if answer == QMessageBox.Save else answer == QMessageBox.Discard

    # --------------------------------------------------- reference, absorbance

    def set_reference(self):
        if self.serial.scan_active or not self.data.points:
            QMessageBox.information(self, "Set reference", "Scan the blank first, wait for it to finish, "
                                                           "then press Set Ref.")
            return
        self.data.set_reference()
        self.reference_simulated = self.simulated
        self.redraw()
        self.say(f"Reference set from this scan ({len(self.data.points)} points). Now scan your sample.")

    def clear_reference(self):
        self.data.reference = None
        self.ui.absorbanceCheck.setChecked(False)
        self.redraw()
        self.say("Reference cleared.")

    def toggle_absorbance(self, checked):
        if checked and self.data.reference is None:
            self.ui.absorbanceCheck.setChecked(False)
            QMessageBox.information(self, "Show absorbance", "Absorbance compares a sample with a blank. "
                                                             "Scan the blank and press Set Ref. first.")
            return
        self.reset_view()
        self.redraw()

    # -------------------------------------------------------------------- plot

    @property
    def absorbance_shown(self):
        return self.ui.absorbanceCheck.isChecked() and self.data.reference is not None

    def change_plot_mode(self, mode):
        self.settings["plot_mode"] = mode
        self.redraw()

    def _draw_curve(self, curve, x, y, color, filled):
        settings = self.settings
        if self.ui.plotMode.currentText() == "Scatter":
            curve.setData(x, y, pen=None, symbol="o", symbolSize=settings["marker_size"], symbolBrush=color,
                          symbolPen=None, fillLevel=None, antialias=settings["antialias"])
            return
        filled = filled and settings["fill"] and len(y) > 1 and np.isfinite(y).all()
        curve.setData(x, y, pen=pg.mkPen(color, width=settings["line_width"]), symbol=None,
                      antialias=settings["antialias"], fillLevel=float(y.min()) if filled else None,
                      fillBrush=wavelength_brush(110) if self.data.calibrated else pg.mkBrush(color + "38"))

    def redraw(self, measure=True):
        """Show the current readings. During a scan, measure=False leaves the slower numbers for a later turn."""
        self._dirty = False
        data, plot = self.data, self.ui.plotWidget
        absorbance = self.absorbance_shown
        values = data.absorbance if absorbance else data.intensity
        labels = (tr("Absorbance (A)" if absorbance else "Intensity"),
                  tr("Wavelength (nm)" if data.calibrated else "Position (not calibrated)"),
                  self.settings["axis_labels"])
        if self._drawn.get("labels") != labels:
            self._drawn["labels"] = labels
            for side, text in zip(("left", "bottom"), labels):
                plot.setLabel(side, text)
                plot.showLabel(side, labels[2])
        earlier = data.complete if self.settings["previous"] else []
        state = (id(earlier), len(earlier), absorbance, id(data.reference), self.ui.plotMode.currentText())
        if self._drawn.get("previous") != state:
            self._drawn["previous"] = state
            self._draw_curve(self.previous_curve, *values(earlier), self.colors["previous"], False)
        x, y = values()
        self._draw_curve(self.curve, x, y, self.colors["absorbance" if absorbance else "curve"], True)
        full = data.saturated_mask()
        if full.any() or self._drawn.get("saturated"):
            self.saturated_points.setData(x[full], y[full])
        self._drawn["saturated"] = bool(full.any())
        if not measure:
            return
        self._measured = time.monotonic()
        self.metrics = analyse(x, y, noise_floor=1e-4) if absorbance else analyse(x, y)
        self._show_metrics(absorbance)
        peak = self.metrics["peak"]
        show_peak = self.settings["peak_marker"] and self.metrics["centroid"] is not None
        self.peak_line.setVisible(show_peak)
        if show_peak:
            self.peak_line.setPos(peak)
        warning = " ".join(self.warnings())
        self.ui.warningLabel.setText(warning)
        self.ui.warningLabel.setVisible(bool(warning))
        self.ui.referenceLabel.setText(f"{len(data.reference[0])} points" if data.reference else tr("Not set"))
        self.update_buttons()

    def _show_metrics(self, absorbance):
        for name, value in measurement_texts(self.metrics, self.data.calibrated, 3 if absorbance else 0,
                                             self.region).items():
            getattr(self.ui, name).setText(value)
        self.ui.maxIntensityLabel.setText(tr("Max absorbance" if absorbance else "Max intensity"))

    def _saturation_text(self, points, kind=""):
        count = sum(y >= self.data.saturation for _, y in points)
        return (f"{count} of {len(points)} {kind}readings are at the sensor limit ({self.data.saturation}), so the true "
                "peak is higher. Reduce the light.") if count else ""

    def warnings(self):
        found = [text for text in [self._saturation_text(self.data.points)] if text]
        snr = self.metrics.get("snr")
        if self.scan_finished and snr is not None and self.metrics["centroid"] is None:
            found.append("No clear peak: this scan is mostly noise.")
        return found

    def update_buttons(self):
        ui, scanning, has_data = self.ui, self.serial.scan_active, bool(self.data.points)
        ui.startScanBtn.setEnabled(not scanning)
        ui.stopScanBtn.setEnabled(scanning)
        ui.scanMode.setEnabled(not scanning)
        ui.openBtn.setEnabled(not scanning)
        ui.clearGrpBtn.setEnabled(has_data or scanning)
        ui.clearRefBtn.setEnabled(self.data.reference is not None)
        for button in (ui.exportPNG, ui.exportCSV, ui.exportFullReport):
            button.setEnabled(has_data and not scanning)

    def toggle_zoom(self):
        if self.zoomed:
            self.reset_view()
            return
        self.ui.plotWidget.getViewBox().setMouseMode(pg.ViewBox.RectMode)
        self.view_changed()
        self.say("Drag a box on the graph to zoom in. Press Reset View to see everything.")

    def view_changed(self, *_):
        if self.zoomed:
            return
        self.zoomed = True
        self.ui.zoomBtn.setText(tr("Reset View"))
        self._arrange_metrics()

    def reset_view(self):
        """Show all data again and keep following new readings."""
        box, settings = self.ui.plotWidget.getViewBox(), self.settings
        box.setMouseMode(pg.ViewBox.PanMode)
        if not settings["autoscale"] and not self.absorbance_shown:
            box.setRange(xRange=(settings["x_min"], settings["x_max"]), yRange=(settings["y_min"], settings["y_max"]),
                         padding=0)
        else:
            box.enableAutoRange()
        self.zoomed = False
        self.ui.zoomBtn.setText(tr("Zoom"))
        self._arrange_metrics()

    def move_crosshair(self, where):
        plot = self.ui.plotWidget
        visible = self.settings["crosshair"] and plot.sceneBoundingRect().contains(where)
        for item in (self.cross_x, self.cross_y, self.cross_text):
            item.setVisible(visible)
        if visible:
            point = plot.getViewBox().mapSceneToView(where)
            self.cross_x.setPos(point.x())
            self.cross_y.setPos(point.y())
            self.cross_text.setPos(point)
            number = self.region.number
            self.cross_text.setText(f"{number(point.x(), 1)} | {number(point.y(), 3 if self.absorbance_shown else 0)}")

    # ----------------------------------------------------------------- exports

    def _file_name(self, extension):
        """Suggested path. Without a date in the name, a number keeps it from replacing an earlier file."""
        parts = [self.settings["prefix"] or "Spectrum"] + (["SIMULATED"] if self.simulated else [])
        if self.settings["append_time"]:
            parts.append(datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
        base = path = os.path.join(self.settings.folder(), "_".join(parts))
        number = 2
        while os.path.exists(path + extension) and not self.settings["overwrite"]:
            path, number = f"{base}_{number}", number + 1
        return path + extension

    def _ask_path(self, title, extension):
        kind = extension[1:].upper()
        path, _ = QFileDialog.getSaveFileName(self, title, self._file_name(extension), f"{kind} files (*{extension})")
        return path if not path or path.lower().endswith(extension) else path + extension

    def _save(self, title, extension, write):
        """Ask where to save, write the file, and only report success if it worked."""
        path = self._ask_path(title, extension)
        if not path:
            return False
        try:
            write(path)
        except OSError as error:
            QMessageBox.critical(self, "Not saved", f"The file could not be saved. If it is open in another program, "
                                                    f"close it and try again.\n\n{error}")
            return False
        self._saved(path)
        return True

    def _saved(self, *paths):
        self.notify("Saved " + " and ".join(paths))
        if self.settings["open_folder"]:
            self.open_file(os.path.dirname(paths[0]))

    def _write_csv(self, path):
        self.data.save_csv(path, DELIMITERS[self.settings["delimiter"]], self.settings["decimals"],
                           self.settings["header"], self.settings["decimal_point"],
                           ENCODINGS[self.settings["encoding"]], LINE_ENDINGS[self.settings["line_ending"]])
        self.unsaved = False

    def _write_image(self, path):
        settings, data, absorbance = self.settings, self.data, self.absorbance_shown
        plot = self.ui.plotWidget
        width = settings["png_width"]
        height = settings["png_height"] or round(width * plot.height() / plot.width())
        view = None if settings["autoscale"] and not self.zoomed else plot.viewRange()
        draw_graph(path, *(data.absorbance() if absorbance else data.intensity()),
                   self.colors["absorbance" if absorbance else "curve"],
                   tr("Absorbance (A)" if absorbance else "Intensity"),
                   tr("Wavelength (nm)" if data.calibrated else "Position (not calibrated)"), data.calibrated,
                   None if absorbance else data.saturation, c=self.colors, size=(width, height),
                   dpi=settings["png_dpi"], transparent=settings["png_transparent"], view=view,
                   scatter=self.ui.plotMode.currentText() == "Scatter", line_width=settings["line_width"],
                   grid=settings["grid"], peak=settings["peak_marker"], marker=settings["marker_size"],
                   opacity=settings["grid_strength"] / 100, axis_labels=settings["axis_labels"],
                   fill=settings["fill"])

    def _graph_type(self):
        return {"JPEG": ".jpg", "SVG": ".svg"}.get(self.settings["graph_format"], ".png")

    def save_default(self):
        """Save straight to the chosen folder, in the default format (Ctrl+S and auto-save)."""
        if not self.data.points or self.serial.scan_active:
            return
        saved = []
        try:
            os.makedirs(self.settings.folder(), exist_ok=True)
            for kind, extension, write in (("CSV", self.settings["csv_type"], self._write_csv),
                                           ("Graph", self._graph_type(), self._write_image)):
                if self.settings["export_format"] in (kind, "Both"):
                    path = self._file_name(extension)
                    write(path)
                    saved.append(path)
        except OSError as error:
            logging.error("Saving failed: %s", error)
            QMessageBox.warning(self, "Not saved", f"The scan is still here, but it could not be saved.\n\n{error}")
        else:
            self._saved(*saved)

    def _store_in_history(self):
        folder = self.settings.history_folder()
        name = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f") + ("_SIMULATED" if self.simulated else "")
        try:
            os.makedirs(folder, exist_ok=True)
            self.data.save_csv(os.path.join(folder, name + ".csv"), decimals=4)
            for old in sorted(os.listdir(folder))[:-self.settings["keep_sessions"]]:
                os.remove(os.path.join(folder, old))
        except OSError as error:
            logging.error("The autosave history could not be updated: %s", error)

    def open_session(self, path):
        if self.serial.scan_active or not self.may_discard("open another one", "warn_replace"):
            return False
        try:
            sweeps = self.data.load_csv(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not open the scan", str(error))
            return False
        self.unsaved, self.scan_finished = False, True
        self.simulated = "SIMULATED" in os.path.basename(path)
        self.scan_time = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        self.opened_file = ""
        self.reset_view()
        self.redraw()
        self.say(f"Opened a saved scan with {len(self.data.points)} points." if sweeps == 1 else
                 f"The file holds {sweeps} sweeps. Showing the last complete one ({len(self.data.points)} points).")
        return True

    def open_csv(self):
        """Open a scan that the user saved, also one from the first version of the app."""
        if self.serial.scan_active:
            return False
        path, _ = QFileDialog.getOpenFileName(self, tr("Open CSV"), self.settings.folder(),
                                              "Saved scans (*.csv *.txt)")
        if not path or not self.open_session(path):
            return False
        self.scan_time = None           # a file's date is not always the date of the scan
        self.opened_file = os.path.basename(path)
        return True

    def export_csv(self):
        if not self.data.points:
            QMessageBox.information(self, "Nothing to save", "Run a scan first.")
            return False
        return self._save("Export CSV", self.settings["csv_type"], self._write_csv)

    def export_png(self):
        return self._save("Export graph", self._graph_type(), self._write_image)

    def export_screenshot(self):
        self.banner.hide()
        picture = self.grab()

        def write(path):
            if not picture.save(path, "PNG"):
                raise OSError(f"Could not write {path}")
        return self._save("Export screenshot", ".png", write)

    def _separate_reference(self):
        """True when there is a reference and the scan on screen is not that same scan."""
        reference = self.data.reference
        return reference is not None and sorted(self.data.points) != list(zip(*map(list, reference)))

    def export_report(self):
        data = self.data
        if not data.points:
            QMessageBox.information(self, "Nothing to report", "Run a scan first.")
            return False
        compared = self._separate_reference()
        notice = "" if compared else (
            "The scan on screen is the reference itself. Scan the sample first to get the absorbance graph."
            if data.reference is not None else
            "No reference is set, so the report will show the sample only. For the reference and absorbance graphs, "
            "scan the blank, press Set Ref, then scan the sample.")
        dialog = ReportDialog(notice, self)
        if not self._run(dialog):
            return False
        simulated = self.simulated or (compared and self.reference_simulated)
        details = dialog.details() + [
            ("Scanned", self.region.date_time(self.scan_time) if self.scan_time else ""),
            ("Source", "Simulated device (not a real measurement)" if simulated else
             f"Saved scan: {self.opened_file}" if self.opened_file else "Spectrophotometer"),
            ("Horizontal axis", "Wavelength, calibrated from {} and {} nm".format(
                *(f"{point[1]:g}" for point in data.calibration)) if data.calibrated
             else "Device position, not calibrated to wavelength")]
        scans = {"Sample": data.intensity()}
        warnings = [text for text in [self._saturation_text(data.points, "sample ")] if text]
        if compared:
            position, i0 = data.reference
            points = list(zip(position, i0))
            scans["Reference"] = data.intensity(points)
            scans["Absorbance"] = data.absorbance()
            warnings += [text for text in [self._saturation_text(points, "reference ")] if text]
            if np.isnan(scans["Absorbance"][1]).any():
                warnings.append("Some positions have no usable reading in both scans, so they have no absorbance.")
        titles = [title for title in ("Reference", "Sample", "Absorbance") if title in scans]
        columns = [measurement_texts(analyse(*scans[title], *((1e-4,) if title == "Absorbance" else ())),
                                     data.calibrated, 3 if title == "Absorbance" else 0, self.region) for title in titles]
        names = {"peakValue": "Peak", "maxIntensity": "Highest value", "fwhm": "Width (FWHM)", "centroid": "Centroid",
                 "auc": "Area (AUC)", "snr": "SNR"}
        table = [[""] + titles] + [[label] + [column[key] for column in columns] for key, label in names.items()]
        x, y = scans["Sample"]
        header, rows = ["nm" if data.calibrated else "Position", "I"], [
            [f"{a:.1f}", f"{b:.0f}"] for a, b in zip(x, y)]
        if compared:
            header.append("A")
            for row, a in zip(rows, scans["Absorbance"][1]):
                row.append("-" if np.isnan(a) else f"{round(a, 3) + 0.0:.3f}")
        x_label = "Wavelength (nm)" if data.calibrated else "Position (not calibrated)"

        def write(path):
            write_pdf(path, details, scans, table, (header, rows), warnings, data.calibrated, data.saturation, x_label)
            known = [line for line in self.settings["reports"].split("\n") if line and line != path]
            self.settings["reports"] = "\n".join([path] + known[:49])
        return self._save("Export full report", ".pdf", write)

    # ----------------------------------------------------------------- windows

    def show_reports(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Reports"))
        dialog.resize(620, 420)
        tabs = QTabWidget()
        reports = [path for path in self.settings["reports"].split("\n") if path and os.path.exists(path)]
        folder = self.settings.history_folder()
        sessions = [os.path.join(folder, name) for name in sorted(os.listdir(folder), reverse=True)
                    if name.endswith(".csv")] if os.path.isdir(folder) else []

        def open_session(path):
            if self.open_session(path):
                dialog.accept()
        for title, paths, name, slot, empty in (
                ("PDF reports", reports, os.path.basename, self.open_file,
                 "No reports yet. Run a scan, then press Report."),
                ("Autosaved scans", sessions, self._session_name, open_session,
                 "No autosaved scans. Turn on Keep autosave history in Settings > Safety.")):
            items = QListWidget()
            for path in paths:
                item = QListWidgetItem(name(path))
                item.setData(Qt.UserRole, path)
                item.setToolTip(path)
                items.addItem(item)
            items.itemActivated.connect(lambda item, slot=slot: slot(item.data(Qt.UserRole)))
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(QLabel("Double-click to open." if paths else empty))
            layout.addWidget(items)
            tabs.addTab(page, title)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        button = buttons.addButton(tr("Open CSV"), QDialogButtonBox.ActionRole)
        button.setEnabled(not self.serial.scan_active)
        button.clicked.connect(lambda: self.open_csv() and dialog.accept())
        layout = QVBoxLayout(dialog)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        self._run(dialog)

    def _session_name(self, path):
        when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        return self.region.date_time(when) + ("  (simulated)" if "SIMULATED" in os.path.basename(path) else "")

    @staticmethod
    def open_file(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def show_help(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Help"))
        dialog.resize(640, 560)
        text = QTextBrowser()
        text.setHtml(HELP)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addWidget(text)
        layout.addWidget(buttons)
        self._run(dialog)

    def _run(self, dialog):
        theme.match_title_bar(dialog, self.dark)
        result = dialog.exec_()
        dialog.deleteLater()
        return result

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)

        def update():
            self.apply_settings()
            if not self.serial.is_connected():
                self._fill_ports()
            theme.match_title_bar(dialog, self.dark)
        dialog.applied.connect(update)
        self._run(dialog)

    def say(self, text):
        self.ui.statusLabel.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange_metrics()

    def _space_side_bar(self, tightness):
        """Move the side bar's cards closer together (below 1) so that they fit a low window without scrolling."""
        ui, space = self.ui, self.look.space
        self._drawn["side"] = tightness
        for layout in (ui.connectionLayout, ui.acquisitionLayout, ui.referenceLayout, ui.exportLayout):
            layout.setContentsMargins(round(14 * space), round(12 * space * tightness), round(14 * space),
                                      round(14 * space * tightness))
            layout.setSpacing(round((8 if layout is ui.exportLayout else 6) * space * tightness))
        ui.sideLayout.setSpacing(round(10 * space * tightness))

    def _arrange_metrics(self):
        """Fit the window: two rows of measurements when narrow, less padding when low, no title when very narrow."""
        ui, scale = self.ui, self.look.scale
        width = self.width() - ui.sideBar.width()
        columns = 3 if width < 828 * scale else 6
        if columns != self._metric_columns:
            self._metric_columns = columns
            for i, name in enumerate(theme.METRICS):
                ui.metricCards.addWidget(getattr(ui, name + "Card"), i // columns, i % columns)
        tightness = 1 if ui.sideBar.viewport().height() >= self._side_height else 0.5
        if tightness != self._drawn.get("side"):
            self._space_side_bar(tightness)
        low = self.height() < (620 if columns == 3 else 540) * scale
        if low != self._drawn.get("low"):
            self._drawn["low"] = low
            space = self.look.space * (0.4 if low else 1)
            for name in theme.METRICS:
                getattr(ui, name + "CardLayout").setContentsMargins(
                    round(14 * self.look.space), round(10 * space), round(10 * self.look.space), round(10 * space))
            ui.plotCardLayout.setContentsMargins(*(round(margin * (space if row else self.look.space))
                                                   for row, margin in ((0, 16), (1, 12), (0, 16), (1, 12))))
        room = width - round(70 * scale) - self._toolbar_width()
        icon_only, with_text = self._open_widths
        text = tr("Open CSV") if room >= with_text else ""
        if ui.openBtn.text() != text:
            ui.openBtn.setText(text)
        ui.openBtn.setVisible(room >= icon_only)        # it is also in the Reports window
        ui.plotTitle.setVisible(room > with_text + ui.plotTitle.sizeHint().width())

    def _toolbar_width(self):
        """Width of the buttons that are always above the graph."""
        ui = self.ui
        return sum(button.sizeHint().width() + ui.plotToolbar.spacing()
                   for button in (ui.zoomBtn, ui.clearGrpBtn, ui.stopScanBtn, ui.startScanBtn))

    def closeEvent(self, event):
        self.stop_scan()
        if not self.may_discard("close the app", "warn_quit"):
            event.ignore()
            return
        for timer in (self.tick_timer, self.port_timer, self.reconnect_timer):
            timer.stop()
        self.serial.close()
        self.settings.store.setValue("v2/geometry", self.saveGeometry())
        event.accept()


def set_up_log(settings):
    """Write problems (or everything, if Verbose) to the log file chosen in the settings."""
    root = logging.getLogger()
    level = {"Errors": logging.ERROR, "Verbose": logging.DEBUG}.get(settings["log_level"])
    wanted = (settings.log_file(), level) if level else None
    if getattr(root, "spectro_log", None) == wanted:
        return
    root.spectro_log = wanted
    for handler in [handler for handler in root.handlers if getattr(handler, "spectro", False)]:
        root.removeHandler(handler)
        handler.close()
    if level is None:
        return
    try:
        os.makedirs(os.path.dirname(settings.log_file()) or ".", exist_ok=True)
        handler = logging.FileHandler(settings.log_file(), encoding="utf-8", delay=True)
    except OSError:
        return
    handler.spectro = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root.addHandler(handler)
    root.setLevel(level)


def show_unexpected_error(kind, error, trace):
    logging.error("Unexpected error", exc_info=(kind, error, trace))
    traceback.print_exception(kind, error, trace)
    QMessageBox.critical(None, APP_NAME, f"Something went wrong. Your scan is still open, so save it if you can."
                                         f"\n\n{kind.__name__}: {error}")


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    sys.excepthook = show_unexpected_error
    window = MainApp()
    window.resize(window.size().boundedTo(window.screen().availableSize() * 0.95))
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
