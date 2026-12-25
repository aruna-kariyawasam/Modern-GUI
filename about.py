"""Facts about the app and this computer, and the ways to contact support."""
import platform
from importlib import metadata
from urllib.parse import quote

from PyQt5.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication, QMenu

APP_NAME = "SpectroPro Ultra"
APP_VERSION = "2.1.0"
RELEASED = "December 2026"
DEVELOPER = "Aruna Wickramarathna"
CONTACT = "arunakariyawasam.official@gmail.com"
# A plain mailto: link does nothing useful when Windows hands it to a browser, so the user picks a mailbox.
MAILBOXES = (("Gmail", "https://mail.google.com/mail/?view=cm&fs=1&to={to}&su={subject}"),
             ("Outlook.com", "https://outlook.live.com/mail/0/deeplink/compose?to={to}&subject={subject}"),
             ("Email app on this computer", "mailto:{to}?subject={subject}"))


def application():
    return {"Name": APP_NAME, "Version": APP_VERSION, "Released": RELEASED, "Developer": DEVELOPER,
            "Contact": CONTACT}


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


def mail_menu(button, subject):
    """Clicking the button offers the mailboxes; each opens a new message to the developer."""
    menu = QMenu(button)
    for name, template in MAILBOXES:
        url = template.format(to=quote(CONTACT, safe="@"), subject=quote(f"{APP_NAME}: {subject}"))
        menu.addAction(name, lambda url=url: QDesktopServices.openUrl(QUrl(url)))
    menu.addSeparator()
    menu.addAction("Copy email address", lambda: QApplication.clipboard().setText(CONTACT))
    menu.aboutToShow.connect(lambda: menu.setMinimumWidth(button.width()))
    button.setMenu(menu)
