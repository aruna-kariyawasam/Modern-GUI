"""Run with:  python -m pytest tests"""
import csv
import os
import sys
import time

import numpy as np
import pytest
import serial
from PyQt5.QtCore import QCoreApplication, QEvent, QSettings, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAbstractButton, QApplication, QDialog, QFileDialog, QLabel, QMessageBox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import main_application as main                                     # noqa: E402
import report                                                        # noqa: E402
import serial_handler                                               # noqa: E402
import theme                                                        # noqa: E402
from data_processor import ScanData, analyse                        # noqa: E402
from serial_handler import CMD_START, CMD_STOP, SIMULATED, parse_line   # noqa: E402
from settings_dialog import DEFAULTS, Settings, SettingsDialog      # noqa: E402

app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
X = np.arange(400, 701)


def gauss(center, height, sigma=10):
    return height * np.exp(-(X - center) ** 2 / 2 / sigma ** 2)


class FakePort:
    """A serial port that the test controls."""

    def __init__(self, *_args, **_kwargs):
        self.incoming, self.written, self.broken, self.closed = b"", [], False, False

    def open(self):
        self._check()

    def _check(self):
        if self.broken:
            raise serial.SerialException("device disconnected")

    @property
    def in_waiting(self):
        self._check()
        return len(self.incoming)

    def read(self, count):
        self._check()
        data, self.incoming = self.incoming[:count], self.incoming[count:]
        return data

    def write(self, data):
        self._check()
        self.written.append(data)

    def flush(self):
        self._check()

    def reset_input_buffer(self):
        self._check()
        self.incoming = b""

    def close(self):
        self.closed = True


@pytest.fixture
def popups(monkeypatch):
    shown = []
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *a, k=kind: shown.append((k, title, text)))
    return shown


@pytest.fixture
def window(tmp_path, monkeypatch, popups):
    monkeypatch.setattr(serial_handler.serial, "Serial", FakePort)
    monkeypatch.setattr(serial_handler.SerialHandler, "available_ports", staticmethod(lambda: [("COM3", "Test")]))
    settings = Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat))
    settings["folder"] = str(tmp_path)
    settings["auto_scale"] = False          # tested on its own, whatever the size of the test screen
    monkeypatch.setattr(Settings, "app_folder", staticmethod(lambda: str(tmp_path / "app")))
    window = main.MainApp(settings)
    window.show()
    yield window
    settings["warn_quit"] = False
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def readings(first, last, y=500):
    return b"".join(b"d#%d#%d\n" % (x, y + x) for x in range(first, last + 1))


def start(window, mode="Single"):
    window.ui.scanMode.setCurrentText(mode)
    if not window.serial.is_connected():
        window.ui.connectBtn.click()
    window.ui.startScanBtn.click()
    return window.serial.port


def wait_for(condition, seconds=4):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QTest.qWait(10)
    assert condition()


# ------------------------------------------------------------------ measurements

@pytest.mark.parametrize("background", [0, 400, 2000])
def test_background_light_does_not_change_the_measurements(background):
    result = analyse(X, np.round(gauss(550, 2000) + background))
    assert result["peak"] == 550 and result["centroid"] == pytest.approx(550, abs=0.1)
    assert result["fwhm"] == pytest.approx(23.55, abs=0.2)
    assert result["auc"] == pytest.approx(2000 * 10 * np.sqrt(2 * np.pi), rel=0.01)


def test_width_belongs_to_the_tallest_peak():
    result = analyse(X, gauss(450, 3000) + gauss(650, 2500))
    assert result["peak"] == 450 and result["fwhm"] == pytest.approx(23.55, abs=0.2)


def test_snr_is_measured_with_background_and_noise_is_not_called_a_peak():
    random = np.random.default_rng(1)
    assert analyse(X, gauss(550, 2400) + 220 + random.normal(0, 8, X.size))["snr"] == pytest.approx(300, rel=0.35)
    noise = analyse(X, 1850 + random.normal(0, 130, X.size))
    assert noise["snr"] < 5 and noise["fwhm"] is None and noise["centroid"] is None


def test_peak_cut_off_by_the_edge_has_no_width():
    assert analyse(X, gauss(400, 3000))["fwhm"] is None


def test_real_saved_scan():
    with open(os.path.join(ROOT, "CSV", "08 real plot data under room light.csv")) as file:
        x, y = np.array([[float(v) for v in row] for row in list(csv.reader(file))[1:]]).T
    result = analyse(x, y)
    assert result["peak"] == 150 and result["snr"] > 50 and 30 < result["fwhm"] < 37


@pytest.mark.parametrize("points", [[], [(1, 5)], [(1, 5), (2, 5)], [(x, 0) for x in range(50)]])
def test_tiny_and_flat_scans_are_safe(points):
    analyse([p[0] for p in points], [p[1] for p in points])


def test_calibration_and_absorbance():
    data = ScanData()
    for x in range(100, 200):
        data.add(x, 1000)
    data.set_reference()
    data.clear()
    for x, y in ((100, 100), (150, 1000), (199, 0), (250, 500)):
        data.add(x, y)
    data.calibration = ((100, 400), (200, 700))
    x, a = data.absorbance()
    assert list(x) == pytest.approx([400, 550, 697, 850])
    assert a[:2] == pytest.approx([1, 0]) and np.isnan(a[2:]).all()


def test_parse_line():
    assert parse_line(b"d#101.5#300\r") == (101.5, 300)
    for bad in (b"", b"d#1", b"d#a#2", b"x#1#2", b"d#1#2#3", b"d#nan#1", b"\xff\xfe"):
        assert parse_line(bad) is None


# ---------------------------------------------------------------------- scanning

def test_a_new_scan_replaces_the_old_one_and_ignores_leftovers(window):
    port = start(window)
    port.incoming = readings(100, 199) + b"d#100#1\n"
    wait_for(lambda: not window.serial.scan_active)
    assert len(window.data.points) == 100 and port.written == [CMD_START, CMD_STOP]
    port.incoming = b"d#777#777\n"
    window.settings["warn_replace"] = False
    start(window).incoming = readings(100, 120)
    wait_for(lambda: len(window.data.points) == 21)
    assert window.data.points[0] == (100, 600)


def test_single_stops_when_the_device_goes_quiet(window):
    start(window).incoming = readings(100, 199)
    wait_for(lambda: not window.serial.scan_active)
    assert len(window.data.points) == 100


def test_continuous_keeps_scanning_and_shows_the_newest_sweep(window):
    port = start(window, "Continuous")
    port.incoming = readings(100, 199, 0) + readings(100, 199, 900) + readings(100, 104, 50)
    wait_for(lambda: len(window.data.points) == 5 and not window._dirty)
    assert window.serial.scan_active and window.data.sweeps == 2
    assert len(window.previous_curve.getData()[0]) == 100
    window.ui.stopScanBtn.click()
    assert window.data.points[0] == (100, 1000) and len(window.data.points) == 100


def test_continuous_asks_again_if_the_device_stops_after_each_sweep(window):
    port = start(window, "Continuous")
    port.incoming = readings(100, 199)
    wait_for(lambda: port.written.count(CMD_START) == 2)
    assert window.serial.scan_active and len(window.data.complete) == 100


def test_fast_data_is_not_queued(window):
    start(window).incoming = readings(100, 5099)
    wait_for(lambda: len(window.data.points) == 5000, 1)


def test_incomplete_line_does_not_block(window):
    port = start(window)
    port.incoming = b"d#1"
    begin = time.monotonic()
    window.serial._poll()
    assert time.monotonic() - begin < 0.1 and not window.data.points
    port.incoming = b"50#42\n"
    wait_for(lambda: window.data.points == [(150, 42)])


def test_unplugging_gives_one_message_and_keeps_the_data(window, popups):
    port = start(window)
    port.incoming = readings(100, 130)
    wait_for(lambda: window.data.points)
    port.broken = True
    QTest.qWait(400)
    assert [p[1] for p in popups] == ["Connection lost"]
    assert "Disconnected" in window.ui.connectionStatus.text() and window.ui.connectBtn.text() == "Connect"
    assert len(window.data.points) == 31 and port.closed


def test_unplugging_while_idle_is_noticed(window, popups):
    window.ui.connectBtn.click()
    window.serial.port.broken = True
    QTest.qWait(200)
    assert len(popups) == 1 and not window.serial.is_connected()


def test_closing_the_window_stops_the_device(window):
    port = start(window)
    window.close()
    assert port.written[-1] == CMD_STOP and port.closed


def test_simulated_device(window, tmp_path):
    window.ui.comPort.setCurrentIndex(window.ui.comPort.findData(SIMULATED))
    start(window)
    wait_for(lambda: not window.serial.scan_active, 6)
    assert len(window.data.points) == 100 and window.metrics["peak"] == pytest.approx(150, abs=2)
    assert "SIMULATED" in window._file_name(".csv")


# ---------------------------------------------------------------------- controls

def test_side_bar_is_never_clipped(window):
    window.resize(1366, 640)
    window.ui.connectBtn.click()
    QTest.qWait(80)
    assert window.ui.sideContents.width() <= window.ui.sideBar.viewport().width()


def test_every_button_does_something(window):
    dead = [b.objectName() for b in window.findChildren(QAbstractButton)
            if b.objectName().endswith("Btn") or b.objectName().startswith("export")
            if not b.receivers(b.clicked)]
    assert not dead


def test_refresh_does_not_repeat_options(window):
    for _ in range(3):
        window.ui.refreshBtn.click()
    for box in (window.ui.comPort, window.ui.baudRate, window.ui.scanMode, window.ui.plotMode):
        texts = [box.itemText(i) for i in range(box.count())]
        assert len(texts) == len(set(texts)) and texts


def test_connect_problems_are_explained(window, popups, monkeypatch):
    window.ui.comPort.clear()
    window.ui.connectBtn.click()
    assert popups.pop()[1] == "No port selected"
    window.refresh_ports()

    def refuse(*_a, **_k):
        raise serial.SerialException("PermissionError(13, 'Access is denied.')")
    monkeypatch.setattr(serial_handler.serial, "Serial", refuse)
    window.ui.connectBtn.click()
    assert "Another program" in popups.pop()[2]


def test_mouse_wheel_does_not_change_dropdowns(window):
    from PyQt5.QtCore import QPoint, QPointF
    from PyQt5.QtGui import QWheelEvent
    before = window.ui.baudRate.currentText()
    QCoreApplication.sendEvent(window.ui.baudRate, QWheelEvent(
        QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
    assert window.ui.baudRate.currentText() == before


def test_plot_mode_changes_at_once(window):
    window.add_points([(1, 2), (2, 3)])
    window.ui.plotMode.setCurrentText("Scatter")
    assert window.curve.opts["symbol"] == "o" and window.curve.opts["pen"] is None
    window.ui.plotMode.setCurrentText("Line")
    assert window.curve.opts["symbol"] is None


def test_zoom_and_reset_view_follow_new_data(window):
    window.add_points([(x, x) for x in range(50)])
    window.redraw()
    box = window.ui.plotWidget.getViewBox()
    window.ui.zoomBtn.click()
    assert window.ui.zoomBtn.text() == "Reset View" and box.state["mouseMode"] == box.RectMode
    box.setRange(xRange=(10, 20), yRange=(10, 20))
    window.ui.zoomBtn.click()
    window.add_points([(x, x * 10) for x in range(50, 200)])
    window.redraw()
    QTest.qWait(50)
    (_, right), (_, top) = box.viewRange()
    assert window.ui.zoomBtn.text() == "Zoom" and right >= 199 and top >= 1990


def test_reference_and_absorbance(window, popups):
    window.ui.absorbanceCheck.setChecked(True)
    assert popups and not window.ui.absorbanceCheck.isChecked()
    window.add_points([(x, 1000) for x in range(100, 200)])
    window.ui.setRefBtn.click()
    window.data.clear()
    window.add_points([(x, 100) for x in range(100, 200)])
    window.ui.absorbanceCheck.setChecked(True)
    assert not window.ui.plotWidget.getAxis("left").autoSIPrefix
    assert np.allclose(window.curve.getData()[1], 1) and window.ui.maxIntensity.text() == "1.000"
    window.ui.clearRefBtn.click()
    assert not window.absorbance_shown and window.data.reference is None


def test_saturation_is_flagged(window):
    window.add_points([(x, 4095 if x > 190 else 100) for x in range(100, 200)])
    window.redraw()
    assert "9 of 100 readings are at the sensor limit" in window.ui.warningLabel.text()
    assert len(window.saturated_points.getData()[0]) == 9


def test_units_follow_the_calibration(window):
    window.add_points([(x, 100 + 3000 * (x == 150)) for x in range(100, 200)])
    window.redraw()
    assert "nm" not in window.ui.peakValue.text()
    assert "not calibrated" in window.ui.plotWidget.getAxis("bottom").labelText
    window.settings["calibrated"] = True
    window.apply_settings()
    assert window.ui.peakValue.text() == "550.0 nm"


def test_exports_report_success_only_when_saved(window, popups, tmp_path, monkeypatch):
    window.add_points([(x, x) for x in range(100, 200)])
    window.redraw()
    monkeypatch.setattr(main.ReportDialog, "exec_", lambda self: self.sample.setText("Dye <1>") or 1)
    for button, name in (("exportCSV", "a.csv"), ("exportPNG", "a.png"), ("exportSS", "b.png"),
                         ("exportFullReport", "a.pdf")):
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, n=name: (str(tmp_path / "missing" / n), ""))
        getattr(window.ui, button).click()
        assert popups.pop()[1] == "Not saved", button
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, n=name: (str(tmp_path / n), ""))
        getattr(window.ui, button).click()
        assert not popups and (tmp_path / name).stat().st_size > 400, button
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")
    assert (tmp_path / "a.csv").read_text().splitlines()[:2] == ["Position,Intensity", "100,100"]
    assert window.settings["reports"] == str(tmp_path / "a.pdf") and not window.unsaved


def make_report(window, monkeypatch, path, sample="Red dye"):
    notices = []

    def fill(self):
        notices.extend(label.text() for label in self.findChildren(QLabel) if label.objectName() == "warningLabel")
        self.sample.setText(sample)
        return 1
    monkeypatch.setattr(main.ReportDialog, "exec_", fill)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    seen = {}
    original = report.write_pdf

    def spy(*args):
        seen.update(details=dict(args[1]), scans=args[2], table=args[3], rows=args[4][1], warnings=args[5])
        original(*args)
    monkeypatch.setattr(main, "write_pdf", spy)
    assert window.export_report()
    return seen, notices


def test_full_report_has_all_three_graphs(window, monkeypatch, tmp_path):
    window.add_points([(x, 3000) for x in range(100, 200)])
    window.ui.setRefBtn.click()
    seen, notices = make_report(window, monkeypatch, tmp_path / "blank.pdf")
    assert list(seen["scans"]) == ["Sample"] and "reference itself" in notices[0]
    window.data.clear()
    window.add_points([(x, 3000 * 10 ** -np.exp(-(x - 150) ** 2 / 50)) for x in range(100, 200)])
    seen, notices = make_report(window, monkeypatch, tmp_path / "full.pdf")
    assert set(seen["scans"]) == {"Reference", "Sample", "Absorbance"} and not notices
    assert seen["table"][0] == ["", "Reference", "Sample", "Absorbance"] and len(seen["rows"]) == 100
    pdf = (tmp_path / "full.pdf").read_bytes()
    assert pdf.count(b"/Type /Page\n") == 3 and pdf.count(b"/Subtype /Image") >= 4


def test_report_without_reference_says_so(window, monkeypatch, tmp_path):
    window.add_points([(x, 4095) for x in range(100, 200)])
    seen, notices = make_report(window, monkeypatch, tmp_path / "a.pdf")
    assert "No reference is set" in notices[0] and "100 of 100 sample readings" in seen["warnings"][0]


def test_findings_match_the_sample():
    random = np.random.default_rng(3)
    flat = np.full(X.size, 3000.0)
    band = np.exp(-(X - 525) ** 2 / 2 / 15 ** 2)
    text = " ".join(report.describe("Red dye", (X, flat), (X, flat), (X, band), True))
    assert "Red dye absorbs most strongly at 525.0 nm, where the absorbance is 1.000. About 10.0%" in text
    assert "green light usually looks purple" in text and "do not identify" in text
    assert "unreliable" in " ".join(report.describe("", (X, flat), (X, flat), (X, band * 2.5), True))
    noise = random.normal(0, 0.04, X.size)
    text = " ".join(report.describe("Tap water", (X, flat), (X, flat), (X, noise), False))
    assert "No absorption was detected" in text and "absorbs most" not in text and "nm" not in text
    assert "about the same amount everywhere" in " ".join(
        report.describe("", (X, flat), (X, flat), (X, noise + 0.4), True))
    assert "not measured" in report.describe("", (X, flat), None, None, True)[-1]
    for scan in ((X[:3], flat[:3]), (X, np.full(X.size, np.nan))):
        report.describe("", (X, flat), (X, flat), scan, True)


def test_unsaved_scan_is_protected(window, monkeypatch):
    window.add_points([(1, 1), (2, 2)])
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Cancel)
    window.clear_graph()
    assert not window.close() and len(window.data.points) == 2
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Discard)
    window.clear_graph()
    assert not window.data.points


def test_auto_save(window, tmp_path):
    window.settings["auto_save"] = True
    start(window).incoming = readings(100, 199) + b"d#100#1\n"
    wait_for(lambda: not window.serial.scan_active)
    assert len(list(tmp_path.glob("*.csv"))) == 1 and not window.unsaved


def test_fill_under_the_curve_does_not_change_the_view(window):
    window.add_points([(x, 1000 + x) for x in range(100, 200)])
    window.redraw()
    QTest.qWait(30)
    assert window.curve.opts["fillLevel"] == 1100 and window.ui.plotWidget.viewRange()[1][0] > 1000
    window.ui.plotMode.setCurrentText("Scatter")
    assert window.curve.opts["fillLevel"] is None


def test_help_and_reports_open(window, monkeypatch):
    opened = []
    monkeypatch.setattr(QDialog, "exec_", lambda self: opened.append(self.windowTitle()) or 0)
    for button in (window.ui.helpBtn, window.ui.reportBtn, window.ui.settingBtn):
        button.click()
    assert opened == ["Help", "Reports", "Settings"]


# -------------------------------------------------------------------- settings
# One check per setting. test_every_setting_is_tested fails if a setting is added without one.

def change(window, **values):
    for key, value in values.items():
        window.settings[key] = value
    window.apply_settings()
    QTest.qWait(10)


def scan(window):
    window.add_points([(x, 200 + 3000 * np.exp(-(x - 150) ** 2 / 50)) for x in range(100, 200)])
    window.redraw()


def finish_a_scan(window):
    window.settings["warn_replace"] = False
    start(window).incoming = readings(100, 199) + b"d#100#1\n"
    wait_for(lambda: not window.serial.scan_active)


def questions(monkeypatch, answer):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[1]) or answer)
    return asked


def check_theme(w, **_):
    change(w, theme="Light")
    assert not w.dark
    change(w, theme="Follow system")
    assert w.dark == theme.system_is_dark()


def check_accent(w, **_):
    change(w, accent="Purple")
    assert w.colors["accent"] == "#7c3aed" and "#7c3aed" in app.styleSheet()


def check_accent_custom(w, **_):
    for color in ("#ffff00", "#101010", "#00bcd4"):
        for name in ("Light", "Dark"):
            change(w, accent="Custom", accent_custom=color, theme=name)
            assert theme.contrast(w.colors["accent"], "#ffffff") >= 4.4
            assert theme.contrast(w.colors["accent_text"], w.colors["card"]) >= 4.4


def check_auto_scale(w, **_):
    class Screen:
        def __init__(self, width, height):
            self.width, self.height = lambda: width, lambda: height
    w.settings["auto_scale"] = True
    scales = [theme.Look(w.settings, Screen(*size)).scale
              for size in ((800, 480), (1366, 728), (1920, 1040), (2560, 1400), (3440, 1400), (3840, 2120))]
    assert scales[:3] == [1, 1, 1] and 1.3 < scales[3] < 1.4 and 1.3 < scales[4] < 1.4 and scales[5] == 2


def check_auto_connect(w, **_):
    w.settings["port"], w.settings["auto_connect"] = "COM3", True
    again = main.MainApp(w.settings)
    QTest.qWait(50)
    assert again.serial.is_connected()
    again.close()


def check_remember_port(w, monkeypatch, **_):
    monkeypatch.setattr(w.serial, "available_ports", lambda: [("COM1", ""), ("COM3", "")])
    w.settings["port"] = "COM3"
    for remember, port in ((True, "COM3"), (False, "COM1")):
        w.settings["remember_port"] = remember
        w.ui.comPort.clear()
        w.refresh_ports()
        assert w.ui.comPort.currentData() == port


def check_auto_reconnect(w, popups, monkeypatch, **_):
    change(w, auto_reconnect=True)
    start(w).broken = True
    wait_for(lambda: not w.serial.is_connected())
    assert not popups and w.reconnect_timer.isActive() and w.ui.connectBtn.text() == "Cancel"
    monkeypatch.setattr(w.serial, "available_ports", lambda: [])
    w._try_to_reconnect()
    assert not w.serial.is_connected()
    w.ui.connectBtn.click()
    assert not w.reconnect_timer.isActive() and w.ui.connectBtn.text() == "Connect"
    w.ui.connectBtn.click()
    w.serial.port.broken = True
    wait_for(lambda: w.reconnect_timer.isActive())
    monkeypatch.setattr(w.serial, "available_ports", lambda: [("COM3", "")])
    w._try_to_reconnect()
    assert w.serial.is_connected() and not w.reconnect_timer.isActive()


def check_auto_refresh(w, monkeypatch, **_):
    change(w, auto_refresh=True, refresh_every=2)
    assert w.port_timer.isActive() and w.port_timer.interval() == 2000
    monkeypatch.setattr(w.serial, "available_ports", lambda: [("COM3", ""), ("COM9", "")])
    w._look_for_ports()
    assert w.ui.comPort.findData("COM9") >= 0 and w.ui.comPort.currentData() == "COM3"
    change(w, auto_refresh=False)
    assert not w.port_timer.isActive()


def check_line_settings(w, **_):
    change(w, data_bits="7", parity="Even", stop_bits="1.5", flow="RTS/CTS", dtr=False, rts=False)
    w.ui.connectBtn.click()
    port = w.serial.port
    assert (port.bytesize, port.parity, port.stopbits) == (7, serial.PARITY_EVEN, 1.5)
    assert port.rtscts and not port.xonxoff and not port.dsrdtr and port.dtr is False and port.rts is False


def check_quiet_time(w, **_):
    change(w, quiet_time=600)
    start(w).incoming = readings(100, 199)
    wait_for(lambda: not w.serial.scan_active, 1.5)
    assert len(w.data.points) == 100


def check_grid_strength(w, **_):
    change(w, grid_strength=80)
    assert w.ui.plotWidget.getAxis("left").grid == pytest.approx(0.8 * 255, abs=1)


def check_axis_labels(w, **_):
    assert w.ui.plotWidget.getAxis("left").label.isVisible()
    change(w, axis_labels=False)
    assert not w.ui.plotWidget.getAxis("left").label.isVisible()


def check_marker_size(w, **_):
    w.ui.plotMode.setCurrentText("Scatter")
    change(w, marker_size=12)
    scan(w)
    assert w.curve.opts["symbolSize"] == 12


def check_curve_colors(w, **_):
    scan(w)
    change(w, curve_color="#ff00ff", absorbance_color="#00ff00")
    assert w.curve.opts["pen"].color().name() == "#ff00ff"
    w.ui.setRefBtn.click()
    w.ui.absorbanceCheck.setChecked(True)
    assert w.curve.opts["pen"].color().name() == "#00ff00"


def check_fill(w, **_):
    change(w, fill=False)
    scan(w)
    assert w.curve.opts["fillLevel"] is None


def check_previous(w, **_):
    scan(w)
    w.data.finish_sweep()
    scan(w)
    assert len(w.previous_curve.getData()[0]) == 100
    change(w, previous=False)
    assert w.previous_curve.getData()[0] is None or not len(w.previous_curve.getData()[0])


def check_overwrite_and_open(w, folder, monkeypatch, **_):
    opened = []
    monkeypatch.setattr(w, "open_file", opened.append)
    change(w, append_time=False, overwrite=True, open_folder=True)
    scan(w)
    w.save_default()
    w.save_default()
    assert len(list(folder.glob("*.csv"))) == 1 and opened == [str(folder)] * 2


def check_csv_format(w, folder, **_):
    scan(w)
    change(w, csv_type=".txt", delimiter="Semicolon", decimal_point=",", decimals=2, encoding="UTF-8 for Excel",
           line_ending="Linux / macOS (LF)")
    w.save_default()
    data = next(folder.glob("*.txt")).read_bytes()
    assert data.startswith(b"\xef\xbb\xbfPosition;Intensity\n100;200,00\n") and b"\r" not in data


def check_graph_format(w, folder, **_):
    from PyQt5.QtGui import QImage
    from PyQt5.QtSvg import QSvgRenderer
    scan(w)
    change(w, export_format="Graph")
    for kind in ("JPEG", "SVG"):
        w.settings["graph_format"] = kind
        w.save_default()
    jpeg, svg = next(folder.glob("*.jpg")), next(folder.glob("*.svg"))
    assert jpeg.read_bytes()[:2] == b"\xff\xd8" and QImage(str(jpeg)).width() == 1600
    assert QSvgRenderer(str(svg)).isValid()


def check_performance(w, **_):
    change(w, refresh_rate=8, thin_out=False)
    assert w.tick_timer.interval() == 125 and not w.curve.opts["autoDownsample"]
    dialog = SettingsDialog(w.settings, w)
    dialog.fields["preset"].setCurrentText("Power saving")
    dialog.use_preset("Power saving")
    assert dialog._get("read_interval") == 100 and dialog._get("refresh_rate") == 8 and not dialog._get("antialias")
    dialog.fields["refresh_rate"].setValue(9)
    assert dialog._get("preset") == "Custom"
    dialog.reject()


def check_raw_log(w, **_):
    change(w, raw_log=True, raw_time=False, raw_days=5)
    folder = w.settings.raw_folder()
    os.makedirs(folder)
    old = os.path.join(folder, "raw_old.log")
    open(old, "w").close()
    os.utime(old, (1, 1))
    start(w).incoming = b"hello\n" + readings(100, 102)
    wait_for(lambda: len(w.data.points) == 3)
    w.stop_scan()
    files = os.listdir(folder)
    assert len(files) == 1 and files[0] != "raw_old.log"
    with open(os.path.join(folder, files[0])) as file:
        assert file.read().splitlines() == ["hello", "d#100#600", "d#101#601", "d#102#602"]
    change(w, raw_time=True)
    w.settings["warn_replace"] = False
    start(w).incoming = b"hello\nd#1#2\n"
    wait_for(lambda: w.data.points)
    w.stop_scan()
    with open(os.path.join(folder, sorted(os.listdir(folder))[-1])) as file:
        assert file.read().splitlines()[0].endswith("  hello") and w.raw_log is None


def check_shortcuts(w, **_):
    from PyQt5.QtGui import QKeySequence
    from settings_dialog import SHORTCUTS
    assert set(w.shortcuts) == set(SHORTCUTS)
    keys = [value for _, value in SHORTCUTS.values()]
    assert len(keys) == len(set(keys))
    change(w, key_theme="Ctrl+J", key_start="")
    assert w.shortcuts["key_theme"].key() == QKeySequence("Ctrl+J") and w.shortcuts["key_start"].key().isEmpty()
    w.shortcuts["key_theme"].activated.emit()
    assert not w.dark
    w.shortcuts["key_connect"].activated.emit()
    assert w.serial.is_connected()
    w.shortcuts["key_start"].activated.emit()
    assert w.serial.scan_active
    w.shortcuts["key_stop"].activated.emit()
    assert not w.serial.scan_active and "Ctrl+Shift+C" in w.ui.connectBtn.toolTip()


def check_restore_window(w, **_):
    w.resize(1111, 666)
    w.close()
    for wanted in (True, False):
        w.settings["restore_window"] = wanted
        again = main.MainApp(w.settings)
        assert (again.size().width() == 1111) is wanted
        again.tick_timer.stop()
        again.deleteLater()


def check_auto_start(w, **_):
    change(w, auto_start=True)
    w.ui.connectBtn.click()
    assert w.serial.scan_active


def check_simulated(w, **_):
    change(w, simulated=False)
    w.refresh_ports()
    assert w.ui.comPort.findData(SIMULATED) < 0


def check_read_interval(w, **_):
    change(w, read_interval=250)
    start(w)
    assert w.serial._timer.interval() == 250
    w.stop_scan()
    assert w.serial._timer.interval() == serial_handler.IDLE_POLL_MS


def check_timeout(w, **_):
    change(w, timeout=300)
    start(w)
    wait_for(lambda: "No readings" in w.ui.statusLabel.text(), 2)


def check_ranges(w, **_):
    change(w, autoscale=False, x_min=110.0, x_max=120.0, y_min=5.0, y_max=50.0)
    scan(w)
    (x0, x1), (y0, y1) = w.ui.plotWidget.viewRange()
    assert [round(v) for v in (x0, x1, y0, y1)] == [110, 120, 5, 50]


def check_line_width(w, **_):
    change(w, line_width=5)
    scan(w)
    assert w.curve.opts["pen"].width() == 5


def check_grid(w, **_):
    assert w.ui.plotWidget.getAxis("left").grid
    change(w, grid=False)
    assert not w.ui.plotWidget.getAxis("left").grid


def check_crosshair(w, **_):
    scan(w)
    middle = w.ui.plotWidget.getViewBox().sceneBoundingRect().center()
    w.move_crosshair(middle)
    assert not w.cross_x.isVisible()
    change(w, crosshair=True)
    w.move_crosshair(middle)
    assert w.cross_x.isVisible() and "|" in w.cross_text.toPlainText()


def check_peak_marker(w, **_):
    scan(w)
    assert w.peak_line.isVisible()
    change(w, peak_marker=False)
    assert not w.peak_line.isVisible()


def check_antialias(w, **_):
    scan(w)
    assert w.curve.opts["antialias"]
    change(w, antialias=False)
    assert not w.curve.opts["antialias"]


def check_calibration(w, **_):
    change(w, calibrated=True, position1=100.0, wavelength1=500.0, position2=200.0, wavelength2=600.0)
    scan(w)
    assert w.ui.peakValue.text() == "550.0 nm"


def check_saturation(w, **_):
    change(w, saturation=3000)
    scan(w)
    assert "sensor limit (3000)" in w.ui.warningLabel.text()


def check_export_format(w, folder, **_):
    scan(w)
    for kind, count in (("CSV", 1), ("Graph", 2), ("Both", 4)):
        w.settings["export_format"] = kind
        w.settings["prefix"] = kind
        w.save_default()
        assert len(list(folder.glob("*.*[vg]"))) == count, kind


def check_export_names(w, folder, **_):
    change(w, folder=str(folder / "new"), prefix="Dye", append_time=False)
    scan(w)
    w.save_default()
    w.save_default()
    assert sorted(p.name for p in (folder / "new").iterdir()) == ["Dye.csv", "Dye_2.csv"]
    change(w, append_time=True)
    assert "Dye_20" in w._file_name(".csv")


def check_auto_save(w, folder, **_):
    change(w, auto_save=True)
    finish_a_scan(w)
    assert len(list(folder.glob("*.csv"))) == 1 and not w.unsaved


def check_csv_options(w, folder, **_):
    scan(w)
    change(w, header=False, delimiter="Semicolon", decimals=3)
    w._write_csv(folder / "a.csv")
    assert (folder / "a.csv").read_text().splitlines()[0] == "100;200.000"


def check_png_options(w, folder, **_):
    from PyQt5.QtGui import QImage
    scan(w)
    change(w, png_width=900, png_height=700, png_dpi=300, png_transparent=True)
    w._write_image(str(folder / "a.png"))
    image = QImage(str(folder / "a.png"))
    assert (image.width(), image.height()) == (900, 700) and round(image.dotsPerMeterX() * 0.0254) == 300
    assert image.pixelColor(2, 2).alpha() == 0
    change(w, png_transparent=False, png_height=0)
    w._write_image(str(folder / "a.png"))
    image = QImage(str(folder / "a.png"))
    assert image.pixelColor(2, 2).alpha() == 255 and 100 < image.height() < 900


def check_confirm_disconnect(w, monkeypatch, **_):
    asked = questions(monkeypatch, QMessageBox.Cancel)
    w.ui.connectBtn.click()
    change(w, confirm_disconnect=True)
    w.ui.connectBtn.click()
    assert asked == ["Disconnect"] and w.serial.is_connected()
    change(w, confirm_disconnect=False)
    w.ui.connectBtn.click()
    assert len(asked) == 1 and not w.serial.is_connected()


def check_confirm_clear(w, monkeypatch, **_):
    asked = questions(monkeypatch, QMessageBox.Cancel)
    scan(w)
    w.clear_graph()
    w.unsaved = False
    w.clear_graph()
    assert asked == ["Unsaved scan", "Clear graph"] and w.data.points
    change(w, confirm_clear=False)
    w.clear_graph()
    assert len(asked) == 2 and not w.data.points


def check_warn_replace(w, monkeypatch, **_):
    asked = questions(monkeypatch, QMessageBox.Cancel)
    scan(w)
    w.ui.connectBtn.click()
    w.start_scan()
    assert asked and not w.serial.scan_active
    change(w, warn_replace=False)
    w.start_scan()
    assert len(asked) == 1 and w.serial.scan_active


def check_warn_quit(w, monkeypatch, **_):
    asked = questions(monkeypatch, QMessageBox.Cancel)
    scan(w)
    assert not w.close() and asked
    change(w, warn_quit=False)
    assert w.close() and len(asked) == 1


def check_history(w, **_):
    change(w, keep_history=True, keep_sessions=2)
    for _ in range(3):
        finish_a_scan(w)
    folder = w.settings.history_folder()
    saved = sorted(os.listdir(folder))
    assert len(saved) == 2
    w.settings["confirm_clear"] = False
    w.clear_graph()
    assert w.open_session(os.path.join(folder, saved[0])) and len(w.data.points) == 100 and not w.unsaved
    (open(os.path.join(folder, "bad.csv"), "w")).close()
    assert not w.open_session(os.path.join(folder, "bad.csv")) and len(w.data.points) == 100


def check_scale(w, **_):
    class Screen:
        def __init__(self, width, height):
            self.width, self.height = lambda: width, lambda: height
    w.settings["scale"] = 200
    assert theme.Look(w.settings, Screen(3840, 2160)).scale == 2
    assert theme.Look(w.settings, Screen(1366, 728)).scale < 1.25 and theme.Look(w.settings, Screen(800, 600)).scale == 1
    w.settings["scale"] = 100
    assert theme.Look(w.settings, Screen(800, 600)).scale == 1
    if w.screen().availableSize().width() < 1300:
        return
    height, size = w.ui.startScanBtn.height(), w.ui.startScanBtn.font().pointSizeF()
    change(w, scale=130)
    assert w.ui.startScanBtn.minimumHeight() > height * 1.2 and w.ui.startScanBtn.font().pointSizeF() > size * 1.2
    change(w, scale=200)
    assert w.minimumWidth() <= w.screen().availableSize().width()


def check_font(w, **_):
    change(w, font="DejaVu Sans", font_size=13)
    assert w.ui.startScanBtn.font().family() == "DejaVu Sans" and w.ui.startScanBtn.font().pointSize() == 13


def check_density(w, **_):
    w.resize(1300, 1500)            # in a low window the side bar tightens up to fit
    QTest.qWait(50)
    heights = []
    for density in ("Compact", "Comfortable", "Spacious"):
        change(w, density=density)
        heights.append((w.ui.startScanBtn.minimumHeight(), w.ui.sideLayout.spacing()))
    assert heights[0] < heights[1] < heights[2] and heights[0][1] < heights[2][1]


def check_icon_size(w, **_):
    change(w, icon_size=40)
    assert w.ui.startScanBtn.iconSize().width() == 40 and w.ui.startScanBtn.minimumHeight() >= 40


def check_corners(w, **_):
    assert "border-radius: 10px" in app.styleSheet()
    change(w, corners="Extra")
    assert "border-radius: 17px" in app.styleSheet()


def check_large_targets(w, **_):
    before = w.ui.startScanBtn.minimumHeight()
    change(w, large_targets=True)
    assert w.ui.startScanBtn.minimumHeight() == before + 10 and "width: 22px; height: 22px" in app.styleSheet()


def check_high_contrast(w, **_):
    change(w, high_contrast=True)
    assert w.colors["window"] == "#000000" and w.colors["border"] == "#ffffff"


def check_focus_outline(w, **_):
    assert w.look.focus
    outline = f"#zoomBtn:enabled:focus {{ border-color: {w.colors['blue']}"
    assert outline in app.styleSheet()
    change(w, focus_outline=False)
    assert outline not in app.styleSheet()


def check_reduce_motion(w, **_):
    from PyQt5.QtCore import QAbstractAnimation
    w.notify("Hello")
    w._close_banner()
    assert w._fade.state() == QAbstractAnimation.Running and w.banner.isVisible()
    change(w, reduce_motion=True)
    w.notify("Hello")
    w._close_banner()
    assert not w.banner.isVisible() and not app.isEffectEnabled(Qt.UI_AnimateCombo)


def check_color_blind(w, **_):
    seen = {w.colors["green"] + w.colors["start"]}
    for mode in ("Deuteranopia", "Tritanopia"):
        change(w, color_blind=mode)
        seen.add(w.colors["green"] + w.colors["start"])
    change(w, color_blind="Protanopia")
    assert len(seen) == 3 and w.colors["danger"] == "#ffa94d"


def check_language(w, **_):
    change(w, language="French")
    assert w.ui.startScanBtn.text() == "Démarrer" and w.ui.connectBtn.text() == "Connecter"
    w.ui.connectBtn.click()
    assert w.ui.connectBtn.text() == "Déconnecter"
    change(w, language="English")
    assert w.ui.startScanBtn.text() == "Start scan" and w.ui.connectBtn.text() == "Disconnect"


def check_region(w, **_):
    import datetime
    scan(w)
    for style, text in (("1,234.56", "3,200"), ("1.234,56", "3.200"), ("1 234.56", "3 200")):
        change(w, number_format=style)
        assert w.ui.maxIntensity.text() == text
    assert w.ui.peakValue.text() == "150.0"
    change(w, date_format="DD/MM/YYYY", time_format="12-hour")
    assert w.region.date_time(datetime.datetime(2026, 12, 25, 18, 5)) == "25/12/2026 06:05 PM"
    change(w, number_format="System", date_format="System", time_format="System")
    assert w.region.date_time(datetime.datetime(2026, 12, 25, 18, 5))


def check_tooltips(w, **_):
    event = QEvent(QEvent.ToolTip)
    assert not w.tooltip_switch.eventFilter(w, event)
    change(w, tooltips=False)
    assert w.tooltip_switch.eventFilter(w, event)
    change(w, tooltips=True)


def check_notifications(w, popups, **_):
    w.notify("one")
    assert w.banner.isVisible() and not popups
    w.banner.hide()
    change(w, notifications="Dialog")
    w.notify("two")
    assert popups.pop()[2] == "two" and not w.banner.isVisible()
    change(w, notifications="None")
    w.notify("three")
    assert not popups and not w.banner.isVisible() and w.ui.statusLabel.text() == "three"


def check_status_badge(w, **_):
    change(w, status_badge=False)
    assert not w.ui.connectionStatus.isVisible()


def check_log(w, folder, **_):
    import logging
    file = folder / "logs" / "app.log"
    change(w, log_level="Errors", log_file=str(file))
    logging.info("quiet")
    logging.error("loud")
    assert "loud" in file.read_text() and "quiet" not in file.read_text()
    change(w, log_level="Verbose")
    w.ui.connectBtn.click()
    assert "Connected to COM3" in file.read_text()
    change(w, log_level="Off")
    logging.error("ignored")
    assert "ignored" not in file.read_text()


CHECKS = {
    check_accent_custom: "accent_custom", check_auto_scale: "auto_scale", check_auto_connect: "auto_connect",
    check_remember_port: "remember_port", check_auto_reconnect: "auto_reconnect",
    check_auto_refresh: "auto_refresh refresh_every",
    check_line_settings: "data_bits parity stop_bits flow dtr rts", check_quiet_time: "quiet_time",
    check_grid_strength: "grid_strength", check_axis_labels: "axis_labels", check_marker_size: "marker_size",
    check_curve_colors: "curve_color absorbance_color", check_fill: "fill", check_previous: "previous",
    check_overwrite_and_open: "overwrite open_folder",
    check_csv_format: "csv_type decimal_point encoding line_ending", check_graph_format: "graph_format",
    check_performance: "preset refresh_rate thin_out", check_raw_log: "raw_log raw_time raw_days",
    check_shortcuts: " ".join(key for key in DEFAULTS if key.startswith("key_")),
    check_theme: "theme", check_accent: "accent", check_restore_window: "restore_window",
    check_auto_start: "auto_start", check_simulated: "simulated", check_read_interval: "read_interval",
    check_timeout: "timeout", check_ranges: "autoscale x_min x_max y_min y_max", check_line_width: "line_width",
    check_grid: "grid", check_crosshair: "crosshair", check_peak_marker: "peak_marker", check_antialias: "antialias",
    check_calibration: "calibrated position1 wavelength1 position2 wavelength2", check_saturation: "saturation",
    check_export_format: "export_format", check_export_names: "folder prefix append_time",
    check_auto_save: "auto_save", check_csv_options: "header delimiter decimals",
    check_png_options: "png_width png_height png_dpi png_transparent",
    check_confirm_disconnect: "confirm_disconnect", check_confirm_clear: "confirm_clear",
    check_warn_replace: "warn_replace", check_warn_quit: "warn_quit", check_history: "keep_history keep_sessions",
    check_scale: "scale", check_font: "font font_size", check_density: "density", check_icon_size: "icon_size",
    check_corners: "corners", check_large_targets: "large_targets", check_high_contrast: "high_contrast",
    check_focus_outline: "focus_outline", check_reduce_motion: "reduce_motion", check_color_blind: "color_blind",
    check_language: "language", check_region: "number_format date_format time_format", check_tooltips: "tooltips",
    check_notifications: "notifications", check_status_badge: "status_badge", check_log: "log_level log_file",
}


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__[6:])
def test_setting_works(check, window, monkeypatch, popups, tmp_path):
    check(window, monkeypatch=monkeypatch, popups=popups, folder=tmp_path)


def test_every_setting_is_tested(window):
    dialog = SettingsDialog(window.settings, window)
    assert set(dialog.fields) == set(" ".join(CHECKS.values()).split())
    assert set(DEFAULTS) - set(dialog.fields) == {"port", "baud", "scan_mode", "plot_mode", "reports"}


def test_preview_apply_cancel_and_reset(window):
    dialog = SettingsDialog(window.settings, window)
    dialog.applied.connect(window.apply_settings)
    dialog.show()
    dialog.fields["theme"].setCurrentText("Light")
    dialog.preview_button.click()
    assert not window.dark
    dialog.cancel_button.click()
    assert window.dark and window.settings["theme"] == "Dark"
    dialog.apply_button.click()
    assert not window.dark and window.settings["theme"] == "Light"
    dialog.reset_button.click()
    dialog.ok_button.click()
    assert window.dark and not dialog.isVisible()


def test_changing_settings_keeps_the_status_line_and_wheel_is_safe(window):
    from PyQt5.QtCore import QPoint, QPointF
    from PyQt5.QtGui import QWheelEvent
    window.say("Scan finished: 100 points.")
    change(window, theme="Light")
    assert window.ui.statusLabel.text() == "Scan finished: 100 points."
    dialog = SettingsDialog(window.settings, window)
    dialog.show()
    for key in ("theme", "font_size"):
        QCoreApplication.sendEvent(dialog.fields[key], QWheelEvent(
            QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase,
            False))
    assert dialog.fields["theme"].currentText() == "Light" and dialog.fields["font_size"].value() == 10
    dialog.reject()


def test_wrong_settings_are_refused(window, popups):
    dialog = SettingsDialog(window.settings, window)
    for wrong in (dict(calibrated=True, position1=5, position2=5), dict(autoscale=False, x_min=9, x_max=1),
                  dict(prefix="a/b"), dict(png_height=50),
                  dict(decimal_point=","), dict(key_save="F5")):
        dialog._load({**DEFAULTS, **wrong})
        assert not dialog.apply() and popups.pop()[1] == "Check the settings", wrong
    window.settings["font_size"], window.settings["theme"], window.settings["scale"] = "rubbish", "Pink", 5000
    assert [window.settings[key] for key in ("font_size", "theme", "scale")] == [10, "Dark", 100]


def test_about_page(window, monkeypatch):
    import about
    opened = []
    monkeypatch.setattr(about.QDesktopServices, "openUrl", lambda url: opened.append(url.toString(url.FullyEncoded)))
    dialog = SettingsDialog(window.settings, window, page="About")
    assert dialog.titles[dialog.navigation.currentRow()] == "About"
    dialog.copy_button.click()
    copied = QApplication.clipboard().text()
    for word in (about.APP_NAME, about.APP_VERSION, "Operating system", "pyqtgraph", "numpy", "pyserial"):
        assert word in copied
    for button, subject in ((dialog.support_button, "Support%20request"), (dialog.bug_button, "Bug%20report")):
        opened.clear()
        *mailboxes, _, copy = button.menu().actions()
        for action in mailboxes:
            action.trigger()
        assert [url.split(":")[0] for url in opened] == ["https", "https", "mailto"]
        assert all(url.endswith("SpectroPro%20Ultra%3A%20" + subject) and about.CONTACT in url for url in opened)
        copy.trigger()
        assert QApplication.clipboard().text() == about.CONTACT
    dialog.reject()


def test_color_and_key_fields(monkeypatch):
    from PyQt5.QtGui import QColor
    from settings_dialog import ColorField, KeyField, QColorDialog
    color, keys = ColorField(True), KeyField()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#123456"))
    color.pick()
    assert color.value() == "#123456"
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor())
    color.pick()
    assert color.value() == "#123456"
    keys.setValue("Ctrl+K, Ctrl+M")
    assert keys.value() == "Ctrl+K"
    keys.setValue("")
    assert keys.value() == ""


def test_settings_window_fits_small_and_large_screens(window):
    dialog = SettingsDialog(window.settings, window)
    dialog.show()
    for size in ((600, 380), (736, 440), (1000, 700), (1800, 1000)):
        dialog.resize(*size)
        for row in range(dialog.navigation.count()):
            dialog.navigation.setCurrentRow(row)
            QTest.qWait(5)
            area = dialog.pages.currentWidget()
            assert area.widget().width() <= area.viewport().width() + (90 if size[0] == 600 else 0), (
                size, dialog.titles[row])
        for button in (dialog.reset_button, dialog.apply_button):
            assert dialog.rect().contains(button.mapTo(dialog, button.rect().bottomRight()))
    dialog.reject()


def test_update_check_answers():
    from about import APP_VERSION
    from settings_dialog import UpdateCheck
    assert "9.1 is available" in UpdateCheck.compare("9.1")
    assert "newest" in UpdateCheck.compare(APP_VERSION) and "newest" in UpdateCheck.compare("1.0-beta")


@pytest.mark.parametrize("language", ["Chinese", "Korean", "French", "Russian"])
def test_every_language_covers_the_window_and_fits(window, language):
    from regional import tr
    change(window, language=language)
    window.resize(1000, 640)
    QTest.qWait(60)
    same = {"CSV", "-", "Zoom", "Port", "Acquisition"}
    for widget, english in window._english:
        assert tr(english) != english or english in same , english
    assert window.ui.sideContents.width() <= window.ui.sideBar.viewport().width()
    for name in main.ICONS:
        button = getattr(window.ui, name)
        assert button.width() >= button.sizeHint().width() - 2, (name, language)


@pytest.mark.parametrize("values", [
    dict(scale=150), dict(icon_size=60), dict(scale=140, icon_size=48, density="Spacious", large_targets=True),
    dict(scale=80, density="Compact", font_size=8), dict(font_size=14, language="Russian")])
def test_extreme_sizes_still_fit(window, values):
    change(window, **values)
    window.resize(1500, 900)
    QTest.qWait(80)
    assert window.ui.sideContents.width() <= window.ui.sideBar.viewport().width()
    corner = window.ui.plotCard.mapTo(window, window.ui.plotCard.rect().bottomRight())
    assert corner.x() <= window.width() and corner.y() <= window.height()
    for name in main.ICONS:
        button = getattr(window.ui, name)
        assert button.width() >= button.sizeHint().width() - 2, name


# ------------------------------------------------------------------------ layout

@pytest.mark.parametrize("size", [
    (0, 0), (800, 450), (1024, 560), (1280, 680), (1366, 700), (1536, 800), (1920, 1040), (2560, 1400),
    (3440, 1400), (3840, 2120), (1080, 1880)])
def test_layout_fits_every_window_size(window, size):
    """(0, 0) is the smallest size the window allows."""
    assert window.minimumWidth() <= 800 and window.minimumHeight() <= 450
    window.resize(*size)
    QTest.qWait(50)
    ui = window.ui
    assert ui.plotCard.mapTo(window, ui.plotCard.rect().bottomRight()).x() <= window.width()
    assert ui.plotCard.mapTo(window, ui.plotCard.rect().bottomRight()).y() <= window.height()
    assert ui.plotWidget.width() >= window.width() - ui.sideBar.width() - 70 and ui.plotWidget.height() >= 110
    for widget in window.findChildren(QAbstractButton) + window.findChildren(QLabel):
        if widget.isVisible() and widget.text() and not getattr(widget, "wordWrap", lambda: False)():
            assert widget.width() >= widget.sizeHint().width() - 2, (widget.objectName(), size)


@pytest.mark.parametrize("size", [(1366, 700), (1280, 672), (1536, 800), (1920, 1040)])
def test_side_bar_needs_no_scrolling_on_common_screens(window, size):
    window.resize(*size)
    QTest.qWait(80)
    assert not window.ui.sideBar.verticalScrollBar().isVisible()


def test_every_settings_label_is_translated(window, monkeypatch):
    import regional
    import settings_dialog
    asked = set()
    monkeypatch.setattr(settings_dialog, "tr", lambda text: asked.add(text) or text)
    SettingsDialog(window.settings, window).reject()
    assert asked - set(regional._TRANSLATIONS) == {"CSV", "DTR", "RTS"}


def test_button_text_is_readable():
    def light(name):
        parts = [int(name[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(w * (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4)
                   for w, p in zip((0.2126, 0.7152, 0.0722), parts))

    def contrast(a, b):
        high, low = sorted((light(a), light(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)
    looks = [theme.colors(dark, accent, contrasty, blind) for dark in (True, False) for accent in theme.ACCENTS
             for contrasty in (False, True) for blind in theme.COLOR_BLIND]
    for c in looks:
        for text, back in (("text", "field"), ("text", "card"), ("text", "window"), ("text", "hover"),
                           ("muted", "card"), ("muted", "window"), ("good", "card"), ("danger", "danger_back"),
                           ("warning", "warning_back")):
            assert contrast(c[text], c[back]) >= 4.5, (text, back, c)
        assert contrast("#ffffff", c["accent"]) >= 4.5 and contrast("#ffffff", c["accent_hover"]) >= 3 and contrast("#ffffff", c["start"]) >= 4.5
        for hue in theme.SPECTRUM:
            assert contrast(c[hue], theme.tint(c[hue], c["card"], 0.10)) >= 4.5, hue
            assert contrast(c["muted"], theme.tint(c[hue], c["card"], 0.10)) >= 4.5, hue
            assert contrast(c["text"], theme.tint(c[hue], c["card"], 0.26)) >= 4.5, hue


def test_icons_load_from_any_folder(window, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in list(main.ICONS.values()) + ["check", "chevron-up", "chevron-down"]:
        assert os.path.exists(theme.resource_path(f"Icons/ui/{name}.svg"))
    assert not window.ui.settingBtn.icon().isNull() and window.ui.logoLabel.pixmap().width() > 0


def test_spectrum_strip_appears_once_calibrated(window):
    assert not window.ui.spectrumBar.isVisible()
    window.settings["calibrated"] = True
    window.apply_settings()
    QTest.qWait(50)
    assert window.ui.spectrumBar.isVisible() and not window.ui.spectrumBar.grab().isNull()


def test_python_layout_matches_the_designer_file():
    import io
    from PyQt5 import uic
    out = io.StringIO()
    uic.compileUi(os.path.join(ROOT, "ModernSpectro.ui"), out)

    def code(text):
        return [line for line in text.splitlines() if line and not line.startswith("#")]
    with open(os.path.join(ROOT, "ModernSpectro.py"), encoding="utf-8") as file:
        assert code(file.read()) == code(out.getvalue())


def test_help_has_no_placeholder_text():
    import main_application
    assert "XX" not in main_application.HELP and "PDF report" in main_application.HELP


# ----------------------------------------------------------------- opening scans

def choose(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: (str(path), ""))


@pytest.mark.parametrize("name, points, peak", [
    ("08 real plot data under room light.csv", 100, 1433), ("01.csv", 100, 4095), ("04.csv", 100, None)])
def test_open_csv_reads_scans_from_the_first_version(window, popups, monkeypatch, name, points, peak):
    choose(monkeypatch, os.path.join(ROOT, "CSV", name))
    window.ui.openBtn.click()
    assert not popups and len(window.data.points) == points and not window.unsaved and not window.simulated
    positions = [x for x, _ in window.data.points]
    assert positions == sorted(positions) and (peak is None or max(y for _, y in window.data.points) == peak)
    assert ("sweeps" in window.ui.statusLabel.text()) == (name != "08 real plot data under room light.csv")
    assert window.ui.exportCSV.isEnabled() and window.opened_file == name


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
@pytest.mark.parametrize("point", [".", ","])
@pytest.mark.parametrize("header", [True, False])
@pytest.mark.parametrize("calibrated", [True, False])
@pytest.mark.parametrize("reference", [True, False])
def test_open_csv_reads_every_format_the_app_saves(tmp_path, delimiter, point, header, calibrated, reference):
    data = ScanData()
    data.calibration = ((100, 400), (200, 703.3)) if calibrated else None
    data.points = [(float(x), 1500 + 700 * np.sin(x / 9)) for x in range(100, 200)]
    if reference:
        data.reference = np.arange(100., 200.), np.full(100, 2500.)
    path = tmp_path / "scan.csv"
    data.save_csv(str(path), delimiter, 2, header, point, "utf-8-sig")
    again = ScanData()
    assert again.load_csv(str(path)) == 1
    assert np.allclose(again.points, data.points, atol=0.006)


def test_open_csv_reads_old_files_without_headings(tmp_path):
    path = tmp_path / "old.csv"
    path.write_text("100,1692,0.08\n101,1735,0.07\n102,1719,0.10\n103,1885,-0.01\n")
    data = ScanData()
    data.load_csv(str(path))
    assert data.points == [(100, 1692), (101, 1735), (102, 1719), (103, 1885)]


@pytest.mark.parametrize("content", [
    b"", b"hello", b"Name,Age\nA,3\n", b"Position,Intensity\n", b"Position,Intensity\n1,2\n3,abc\n", b"1,2\n",
    b"Position,Intensity\n1,2\n2\n", b"\x89PNG\r\n\x1a\n\x00\x00", b"Position,Intensity\n1,nan\n2,3\n",
    b"Wavelength (nm),Intensity\n400,2\n401,3\n"])
def test_open_csv_refuses_other_files_and_keeps_the_scan(window, popups, monkeypatch, tmp_path, content):
    window.data.points = [(1, 2), (2, 3)]
    path = tmp_path / "other.csv"
    path.write_bytes(content)
    choose(monkeypatch, path)
    window.ui.openBtn.click()
    assert popups.pop()[1] == "Could not open the scan" and window.data.points == [(1, 2), (2, 3)]


def test_open_csv_cancel_and_during_a_scan(window, popups, monkeypatch):
    window.data.points = [(1, 2), (2, 3)]
    choose(monkeypatch, "")
    window.ui.openBtn.click()
    assert window.data.points == [(1, 2), (2, 3)] and not popups
    window.serial.scan_active = True
    window.update_buttons()
    assert not window.ui.openBtn.isEnabled()
    window.serial.scan_active = False


def test_opened_blank_and_sample_give_absorbance(window, popups, monkeypatch, tmp_path):
    for name, level in (("blank", 1000), ("sample", 100)):
        path = tmp_path / f"{name}.csv"
        path.write_text("Wavelength,Intensity\n" + "".join(f"{x},{level}\n" for x in range(100, 150)))
        choose(monkeypatch, path)
        window.ui.openBtn.click()
        if name == "blank":
            window.ui.setRefBtn.click()
    window.ui.absorbanceCheck.setChecked(True)
    assert np.allclose(window.data.absorbance()[1], 1) and not popups


def test_open_csv_button_shrinks_to_its_icon_only_when_needed(window):
    window.resize(1366, 700)
    QTest.qWait(50)
    assert window.ui.openBtn.text() == "Open CSV"
    for width in range(window.minimumWidth(), 1366, 20):
        window.resize(width, 600)
        QTest.qWait(5)
        button = window.ui.openBtn
        assert button.isHidden() or button.width() >= button.sizeHint().width() - 2
        assert button.isHidden() or button.text() or "Open CSV" in button.toolTip()
    window.resize(1366, 700)
    QTest.qWait(50)
    assert window.ui.openBtn.text() == "Open CSV"


def test_open_csv_from_the_reports_window_and_by_shortcut(window, popups, monkeypatch):
    from PyQt5.QtWidgets import QPushButton
    choose(monkeypatch, os.path.join(ROOT, "CSV", "08 real plot data under room light.csv"))
    window.resize(window.minimumSize())

    def run(dialog):
        next(b for b in dialog.findChildren(QPushButton) if b.text() == "Open CSV").click()
        assert dialog.result() == QDialog.Accepted
    monkeypatch.setattr(window, "_run", run)
    window.show_reports()
    assert len(window.data.points) == 100
    window.data.clear()
    window.shortcuts["key_open"].activated.emit()
    assert len(window.data.points) == 100 and not popups


def test_report_names_the_opened_file(window, popups, monkeypatch, tmp_path):
    choose(monkeypatch, os.path.join(ROOT, "CSV", "08 real plot data under room light.csv"))
    window.ui.openBtn.click()
    seen = []
    monkeypatch.setattr(main, "write_pdf", lambda path, details, *_a: seen.append(dict(details)))
    monkeypatch.setattr(main.ReportDialog, "exec_", lambda self: QDialog.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(tmp_path / "r.pdf"), ""))
    window.export_report()
    assert seen[0]["Source"] == "Saved scan: 08 real plot data under room light.csv" and not seen[0]["Scanned"]
