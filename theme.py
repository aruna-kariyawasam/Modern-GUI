"""Colours, styles and icons for the dark and light themes."""
import ctypes
import functools
import os
import sys

from PyQt5.QtCore import QByteArray, QSize, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt5.QtSvg import QSvgRenderer

DARK = dict(window="#0d1117", card="#151b24", border="#252d3a", field="#1c2430", hover="#273140",
            text="#e8ecf4", muted="#9aa5b8", disabled="#5d6879", accent="#2f6fe4", accent_hover="#3f7ff3",
            accent_text="#7db0ff", danger="#ff7b7b", danger_back="#3a1d24", good="#4cc38a", warning="#f2b84b",
            warning_back="#33280f", curve="#5b9dff", previous="#5a6880", absorbance="#ff9466", start="#12804a",
            start_hover="#0f9455", violet="#b79bff", blue="#6fb1ff", cyan="#3fd0e0", green="#4fd694",
            amber="#f7c04a", red="#ff8a80")
LIGHT = dict(window="#f3f5f9", card="#ffffff", border="#dbe0ea", field="#f3f5f9", hover="#e6eaf3",
             text="#151b28", muted="#566076", disabled="#9ba4b5", accent="#2563d9", accent_hover="#1c51b8",
             accent_text="#1c51b8", danger="#b3261e", danger_back="#fbe4e3", good="#197a4b", warning="#7a4d00",
             warning_back="#fff2d6", curve="#2563d9", previous="#b9c2d3", absorbance="#c2410c", start="#12804a",
             start_hover="#0d683b", violet="#6a3fc9", blue="#1c5cc4", cyan="#0a6a78", green="#176b41",
             amber="#805000", red="#b3261e")
CARDS = ("connectionCard", "acquisitionCard", "referenceCard", "exportCard", "plotCard", "peakValueCard",
         "maxIntensityCard", "fwhmCard", "centroidCard", "aucCard", "snrCard")
METRICS = ("peakValue", "maxIntensity", "fwhm", "centroid", "auc", "snr")
SPECTRUM = ("violet", "blue", "cyan", "green", "amber", "red")      # shortest to longest wavelength
METRIC_HUES = dict(zip(METRICS, SPECTRUM))
BUTTON_HUES = {"refreshBtn": "cyan", "setRefBtn": "violet", "clearRefBtn": "red", "exportCSV": "green",
               "exportPNG": "blue", "exportFullReport": "amber", "exportSS": "violet", "openBtn": "green", "zoomBtn": "blue",
               "clearGrpBtn": "amber"}
SECTION_HUES = {"connection": "blue", "acquisition": "green", "reference": "violet", "export": "amber"}


def resource_path(relative):
    """Find a bundled file whatever folder the app is started from, also inside the packaged .exe."""
    return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), relative)


# accent: button colour, hover, and the version used for text and lines in the dark and light themes
ACCENTS = {"Blue": ("#2f6fe4", "#3f7ff3", "#7db0ff", "#1c51b8"), "Teal": ("#0f766e", "#12897f", "#5eead4", "#0f6b64"),
           "Purple": ("#7c3aed", "#8d50f5", "#c4b5fd", "#6d28d9"), "Orange": ("#c2410c", "#a8380a", "#fdba74", "#b03a0a"),
           "Lime": ("#4d7c0f", "#3f6a0b", "#bef264", "#466f0e")}
HIGH_CONTRAST = {True: dict(window="#000000", card="#000000", field="#000000", border="#ffffff", hover="#333333",
                            text="#ffffff", muted="#f0f0f0", disabled="#a6a6a6"),
                 False: dict(window="#ffffff", card="#ffffff", field="#ffffff", border="#000000", hover="#d6d6d6",
                             text="#000000", muted="#1a1a1a", disabled="#666666")}
_RED_GREEN = {True: dict(green="#d8dee9", cyan="#8fd6ff", amber="#ffd24a", red="#ff9e3d", good="#6fb8ff",
                         danger="#ffa94d", danger_back="#3a2810", start="#1d66b8", start_hover="#1a5ba4",
                         absorbance="#ffb454"),
              False: dict(green="#47506a", cyan="#0a5f8a", amber="#7a5200", red="#a34700", good="#1c5cc4",
                          danger="#a34700", danger_back="#ffeeda", start="#1d5fb0", start_hover="#174c8d",
                          absorbance="#a34700")}
_BLUE_YELLOW = {True: dict(violet="#ff9ecb", blue="#4fd6c4", cyan="#a5f3ea", green="#e4e8ee", amber="#ff8f8f",
                           red="#ff7a6b", good="#4fd6c4", start="#0e766a", start_hover="#0b655a", warning="#ff9fb2",
                           warning_back="#3a1a24"),
                False: dict(violet="#a0246b", blue="#0a6a60", cyan="#0f6666", green="#47506a", amber="#a02c3c",
                            red="#b3261e", good="#0a6a60", start="#0e766a", start_hover="#0a5f55", warning="#8e2140",
                            warning_back="#fde4ea")}
COLOR_BLIND = {"None": None, "Deuteranopia": _RED_GREEN, "Protanopia": _RED_GREEN, "Tritanopia": _BLUE_YELLOW}


def _light(color):
    parts = [value / 255 for value in QColor(color).getRgb()[:3]]
    return sum(weight * (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4)
               for weight, part in zip((0.2126, 0.7152, 0.0722), parts))


def contrast(first, second):
    high, low = sorted((_light(first), _light(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable(color, back, wanted=4.5):
    """The user's colour, made lighter or darker only as far as needed to be seen on the background."""
    target = "#ffffff" if _light(back) < 0.18 else "#000000"
    for step in range(21):
        result = tint(target, color, step / 20)
        if contrast(result, back) >= wanted:
            break
    return result


def custom_accent(color, card):
    back = readable(color, "#ffffff")
    return dict(accent=back, accent_hover=tint("#000000", back, 0.15), accent_text=readable(color, card),
                curve=readable(color, card))


def colors(dark, accent="Blue", high_contrast=False, color_blind="None"):
    c = dict(DARK if dark else LIGHT)
    if accent in ACCENTS and accent != "Blue":
        back, hover, on_dark, on_light = ACCENTS[accent]
        text = on_dark if dark else on_light
        c.update(accent=back, accent_hover=hover, accent_text=text, curve=text)
    safe = COLOR_BLIND.get(color_blind)
    if safe:
        c.update(safe[dark])
    if high_contrast:
        c.update(HIGH_CONTRAST[dark])
    return c


def system_is_dark():
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            return False
    return False


class Look:
    """Everything about the appearance, worked out from the settings."""

    def __init__(self, settings, screen):
        choice = settings["theme"]
        self.dark = system_is_dark() if choice == "Follow system" else choice != "Light"
        self.c = colors(self.dark, settings["accent"], settings["high_contrast"], settings["color_blind"])
        card = self.c["card"]
        if settings["accent"] == "Custom":
            self.c.update(custom_accent(settings["accent_custom"], card))
        for key in ("curve", "absorbance"):
            if settings[key + "_color"]:
                self.c[key] = readable(settings[key + "_color"], card, 2.5)
        # Enlarging stops where the window would no longer fit on the screen.
        largest = max(1.0, min(screen.width() / 960, screen.height() / 600))
        wanted = settings["scale"] / 100
        if settings["auto_scale"]:              # keeps the app a sensible size on 1440p and 4K screens
            larger = min(screen.width() / 1920, screen.height() / 1030, 2.0)
            wanted *= larger if larger >= 1.15 else 1.0
        self.scale = min(wanted, largest)
        density = {"Compact": 0.8, "Spacious": 1.25}.get(settings["density"], 1.0)
        self.space = self.scale * density
        self.font = settings["font"]
        self.size = round(settings["font_size"] * self.scale, 1)
        self.icon = round(settings["icon_size"] * self.scale)
        self.radius = {"Slight": 3, "Extra": 14}.get(settings["corners"], 7)
        self.large = settings["large_targets"]
        self.focus = settings["focus_outline"]
        self.row = max(round(36 * self.scale * (0.5 + density / 2)) + (round(10 * self.scale) if self.large else 0),
                       self.icon + 12)


def tint(color, back, amount):
    """Blend a little of one colour into another."""
    a, b = QColor(color), QColor(back)
    return QColor(*(round(x * amount + y * (1 - amount)) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def _render(name, color, size):
    with open(resource_path(f"Icons/ui/{name}.svg"), encoding="utf-8") as file:
        renderer = QSvgRenderer(QByteArray(file.read().replace("currentColor", color).encode()))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return pixmap


@functools.lru_cache(maxsize=256)
def icon(name, color, disabled, base=18):
    result = QIcon()
    for size in (base, base * 3 // 2, base * 2, base * 3):      # one for each common Windows display scale
        result.addPixmap(_render(name, color, size), QIcon.Normal)
        result.addPixmap(_render(name, disabled, size), QIcon.Disabled)
        result.addPixmap(_render(name, "#ffffff", size), QIcon.Selected)
    return result


def palette(c):
    p = QPalette()
    for role, name in ((QPalette.Window, "window"), (QPalette.WindowText, "text"), (QPalette.Base, "field"),
                       (QPalette.AlternateBase, "card"), (QPalette.Text, "text"), (QPalette.Button, "field"),
                       (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"), (QPalette.Link, "accent_text")):
        p.setColor(role, QColor(c[name]))
    p.setColor(QPalette.HighlightedText, QColor("white"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    return p


def stylesheet(look):
    c, size, radius = look.c, look.size, look.radius
    pad = round(5 * look.space)
    box = round((22 if look.large else 16) * look.scale)
    focus = c["accent_text"] if look.focus else c["border"]
    strong_focus = c["text"] if look.focus else "transparent"

    def ids(names, suffix=""):
        return ", ".join(f"#{name}{suffix}" for name in names)

    def image(name):
        return 'url("' + resource_path(f"Icons/ui/{name}.svg").replace(os.sep, "/") + '")'
    strip = ", ".join(f"stop:{i / 5:.1f} {c[hue]}" for i, hue in enumerate(SPECTRUM))
    hues = "\n".join(
        [f"#{name}Card {{ background: {tint(c[hue], c['card'], 0.10)}; "
         f"border-color: {tint(c[hue], c['card'], 0.38)}; }}\n#{name} {{ color: {c[hue]}; }}"
         for name, hue in METRIC_HUES.items()]
        + [f"#{name}:enabled {{ background: {tint(c[hue], c['card'], 0.13)}; "
           f"border-color: {tint(c[hue], c['card'], 0.42)}; }}\n"
           f"#{name}:enabled:hover {{ background: {tint(c[hue], c['card'], 0.26)}; }}\n"
           + (f"#{name}:enabled:focus {{ border-color: {c[hue]}; }}" if look.focus else "")
           for name, hue in BUTTON_HUES.items()]
        + [f"#sideContents #{name}Title {{ color: {c[hue]}; }}" for name, hue in SECTION_HUES.items()])
    return f"""
* {{ font-family: "{look.font}", "Segoe UI", "Inter", Arial, sans-serif; font-size: {size}pt; }}
#Form, QDialog, QMessageBox {{ background: {c['window']}; }}
QLabel, QCheckBox {{ background: transparent; }}
#headerBar {{ background: {c['card']}; border: none;
    border-bottom: 3px solid qlineargradient(x1:0, y1:0, x2:1, y2:0, {strip}); }}
{ids(CARDS)} {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: {radius + 3}px; }}
#sideBar, #sideBar > QWidget, #sideContents {{ background: transparent; }}
#titleLabel {{ font-size: {size + 4}pt; font-weight: 600; }}
#plotTitle {{ font-size: {size + 2}pt; font-weight: 600; }}
#connectionTitle, #acquisitionTitle, #referenceTitle, #exportTitle {{ font-weight: 600; }}
#sideContents QLabel, {ids(METRICS, 'Label')}, #statusLabel {{ color: {c['muted']}; }}
{ids(METRICS)} {{ font-size: {size + 6}pt; font-weight: 600; }}
#warningLabel {{ color: {c['warning']}; background: {c['warning_back']}; border-radius: 6px; padding: 7px 10px; }}
#connectionStatus {{ color: {c['muted']}; padding: 0 12px; }}
#connectionStatus[connected="true"] {{ color: {c['good']}; }}

QPushButton {{ background: {c['field']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: {radius}px;
    padding: {pad}px {round(12 * look.space)}px; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:focus {{ border-color: {focus}; }}
#settingBtn, #reportBtn, #helpBtn {{ background: transparent; border-color: transparent; }}
#settingBtn:hover, #reportBtn:hover, #helpBtn:hover {{ background: {c['hover']}; }}
#settingBtn:focus, #reportBtn:focus, #helpBtn:focus {{ border-color: {focus if look.focus else "transparent"}; }}
#startScanBtn, #connectBtn, QPushButton:default {{ background: {c['accent']}; border-color: {c['accent']};
    color: white; font-weight: 600; }}
#startScanBtn:hover, #connectBtn:hover, QPushButton:default:hover {{ background: {c['accent_hover']}; }}
#startScanBtn {{ background: {c['start']}; border-color: {c['start']}; }}
#startScanBtn:hover {{ background: {c['start_hover']}; }}
#stopScanBtn, #connectBtn[connected="true"] {{ background: {c['danger_back']}; border-color: {c['danger_back']};
    color: {c['danger']}; font-weight: 600; }}
#stopScanBtn:hover, #connectBtn[connected="true"]:hover {{ border-color: {c['danger']}; }}
#startScanBtn:focus, #stopScanBtn:focus, #connectBtn:focus {{ border-color: {strong_focus}; }}
QPushButton:disabled, #startScanBtn:disabled, #stopScanBtn:disabled {{ background: transparent;
    border-color: {c['border']}; color: {c['disabled']}; }}

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QKeySequenceEdit {{ background: {c['field']}; color: {c['text']};
    border: 1px solid {c['border']}; border-radius: {radius}px; padding: {pad}px 9px; selection-background-color: {c['accent']}; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {c['disabled']}; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {focus}; }}
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {c['disabled']}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: {image('chevron-down')}; width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']};
    outline: none; padding: 4px; selection-background-color: {c['accent']}; selection-color: white; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 24px; min-width: 70px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ subcontrol-origin: border; width: 22px; border: none; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; }}
QAbstractSpinBox::up-arrow {{ image: {image('chevron-up')}; width: 11px; height: 11px; }}
QAbstractSpinBox::down-arrow {{ image: {image('chevron-down')}; width: 11px; height: 11px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: {box}px; height: {box}px; border: 1px solid {c['muted']}; border-radius: 4px;
    background: {c['field']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: {image('check')}; }}
QCheckBox::indicator:focus {{ border-color: {c["accent_text"] if look.focus else c["muted"]}; }}

QTabWidget::pane, QGroupBox, QListWidget, QTextBrowser {{ background: {c['card']}; border: 1px solid {c['border']};
    border-radius: 8px; }}
QTabBar::tab {{ color: {c['muted']}; padding: 8px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom-color: {c['accent']}; }}
QGroupBox {{ margin-top: 24px; padding-top: 6px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; }}
QTabWidget QGroupBox {{ border: none; }}
QTextBrowser, QListWidget {{ padding: 8px; }}
QFrame[card="true"] {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: {radius + 3}px; }}
{''.join(f'QLabel[hue="{hue}"] {{ color: {c[hue]}; font-weight: 600; }}' for hue in SPECTRUM)}
#appTitle {{ font-size: {size + 8}pt; font-weight: 600; }}
QListWidget::item {{ padding: {pad + 3}px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {c['accent']}; color: white; }}
#banner {{ background: {c['accent']}; color: white; border-radius: {radius}px; padding: 9px 16px; font-weight: 600; }}
#pageTitle {{ font-size: {size + 4}pt; font-weight: 600; }}
#hint {{ color: {c['muted']}; }}
#pages {{ border: none; background: transparent; }}
#pageArea, #pageArea > QWidget > QWidget {{ background: transparent; border: none; }}
QSlider::groove:horizontal {{ background: {c['border']}; height: 4px; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['accent_text']}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QDialogButtonBox {{ dialogbuttonbox-buttons-have-icons: 0; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['disabled']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
{hues}
"""


def match_title_bar(window, dark):
    """Ask Windows 10/11 to draw this window's own title bar dark or light. Ignored elsewhere."""
    if sys.platform == "win32":
        value = ctypes.c_int(int(dark))
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(window.winId())), 20,
                                                       ctypes.byref(value), ctypes.sizeof(value))
        except (OSError, AttributeError):
            pass
