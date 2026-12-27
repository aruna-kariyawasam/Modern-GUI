"""Facts about the app and this computer, and the ways to contact support."""
import platform
from importlib import metadata
from urllib.parse import quote

from PyQt5.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication

APP_NAME = "SpectroPro Ultra"
APP_VERSION = "1.1.0"
RELEASED = "December 2026"
DEVELOPER = "AKSM"
PROJECT_URL = "https://github.com/aruna-kariyawasam/Modern-GUI"


def application():
    return {"Name": APP_NAME, "Version": APP_VERSION, "Released": RELEASED, "Developer": DEVELOPER,
            "Contact": PROJECT_URL.partition("//")[2]}


def system():
    return {"Operating system": platform.platform(), "Processor": platform.machine(),
            "Python": platform.python_version(), "Qt": QT_VERSION_STR}


def libraries():
    found = {"PyQt5": PYQT_VERSION_STR}
    for package, module in (("pyqtgraph", "pyqtgraph"), ("numpy", "numpy"), ("pyserial", "serial")):
        try:
            found[package] = metadata.version(package)
        except metadata.PackageNotFoundError:           # not recorded in packaged builds
            found[package] = getattr(__import__(module), "__version__", "included")
    return found


def copy_system_info():
    lines = [f"{APP_NAME} {APP_VERSION}"] + [f"{name}: {value}" for name, value in {**system(), **libraries()}.items()]
    QApplication.clipboard().setText("\n".join(lines))


def open_issue(title):
    """Open a new message on the project's GitHub page."""
    QDesktopServices.openUrl(QUrl(f"{PROJECT_URL}/issues/new?title={quote(title)}"))
