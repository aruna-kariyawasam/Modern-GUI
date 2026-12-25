"""Full PDF report: details, written findings, the three graphs, measurements and readings."""
import os
import tempfile
from html import escape

import numpy as np
import pyqtgraph as pg
import pyqtgraph.exporters
from PyQt5.QtCore import QRectF, QSizeF, Qt, QUrl
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QTextDocument
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit

import theme
from data_processor import analyse, noise_level
from spectrum_bar import wavelength_brush

MAX_ROWS = 600          # more readings than this belong in a CSV file, not in a report
# upper limit in nm, light absorbed, colour the sample then usually has
ABSORBED = ((435, "violet", "yellow-green"), (480, "blue", "yellow"), (490, "green-blue", "orange"),
            (500, "blue-green", "red"), (560, "green", "purple"), (580, "yellow-green", "violet"),
            (595, "yellow", "blue"), (650, "orange", "green-blue"), (780, "red", "blue-green"))


class ReportDialog(QDialog):
    def __init__(self, notice="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Report details")
        self.setMinimumWidth(460)
        self.sample, self.blank, self.operator, self.notes = QLineEdit(), QLineEdit(), QLineEdit(), QPlainTextEdit()
        self.sample.setPlaceholderText("For example: food dye in water")
        self.blank.setPlaceholderText("For example: distilled water")
        self.notes.setMaximumHeight(100)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form = QFormLayout(self)
        if notice:
            label = QLabel(notice)
            label.setObjectName("warningLabel")
            label.setWordWrap(True)
            form.addRow(label)
        for name, field in (("Sample", self.sample), ("Reference (blank)", self.blank), ("Operator", self.operator),
                            ("Notes", self.notes)):
            form.addRow(name, field)
        form.addRow(buttons)

    def details(self):
        return [("Sample", self.sample.text().strip()), ("Reference (blank)", self.blank.text().strip()),
                ("Operator", self.operator.text().strip()), ("Notes", self.notes.toPlainText().strip())]


# -------------------------------------------------------------------- findings

def describe(name, sample, reference, absorbance, calibrated):
    """Plain sentences about the scans. Each argument after the name is (x, y), or None if not measured."""
    name = name or "The sample"
    where = (lambda x: f"{x:.1f} nm") if calibrated else (lambda x: f"position {x:.1f}")
    span = (lambda x: f"{x:.1f} nm") if calibrated else (lambda x: f"{x:.1f} positions")
    text = []
    for title, scan in (("The reference scan", reference), ("The sample scan", sample)):
        if scan is None:
            continue
        found = analyse(*scan)
        line = f"{title} is brightest at {where(found['peak'])}, with a reading of {found['maximum']:.0f}."
        if found["centroid"] is None:
            line += " It has no clear peak above the noise."
        elif found["fwhm"] is not None:
            line += f" That peak is {span(found['fwhm'])} wide at half height."
        text.append(line)
    if absorbance is None:
        text.append("Absorbance was not measured, because no separate reference scan was available.")
        return text
    x, a = absorbance
    good = np.isfinite(a)
    if good.sum() < 7:
        text.append("Absorbance could not be worked out, because too few readings match between the two scans.")
        return text
    found, noise = analyse(x[good], a[good], noise_floor=1e-4), noise_level(a[good])
    if found["centroid"] is None or found["maximum"] <= 0:
        middle = float(np.median(a[good]))
        if abs(middle) > max(0.02, 4 * noise / np.sqrt(good.sum())):
            text.append(f"{name} changes the light by about the same amount everywhere (typical absorbance "
                        f"{middle:.3f}), without a clear absorption peak.")
        else:
            text.append(f"No absorption was detected. The differences between {name[0].lower() + name[1:]} and the "
                        f"reference are about the size of the noise (typically {noise:.3f}).")
        return text
    peak, height = found["peak"], found["maximum"]
    line = (f"{name} absorbs most strongly at {where(peak)}, where the absorbance is {height:.3f}. "
            f"About {100 * 10 ** -height:.1f}% of the light passes through there.")
    if found["fwhm"] is not None:
        line += f" The absorption band is {span(found['fwhm'])} wide at half height."
    text.append(line)
    if calibrated and 380 <= peak <= 780:
        light, looks = next((light, looks) for limit, light, looks in ABSORBED if peak <= limit)
        text.append(f"That is {light} light. A sample that absorbs mainly {light} light usually looks {looks}.")
    if height > 2:
        text.append("An absorbance above 2 means less than 1% of the light reached the sensor, so the value is "
                    "unreliable. Dilute the sample and scan again.")
    text.append("These results describe how the sample absorbs light. They do not identify the substance.")
    return text


# ---------------------------------------------------------------------- graphs

def draw_graph(path, x, y, color, y_label, x_label, calibrated, limit=None, c=theme.LIGHT, size=(1800, 800),
               dpi=96, transparent=False, view=None, scatter=False, line_width=2, grid=True, peak=True, marker=6, opacity=0.2, axis_labels=True,
               fill=True):
    """Save a picture of one graph, laid out for its own size. Raises OSError if it cannot be written."""
    plot = pg.PlotWidget(background=None if transparent else c["card"])
    plot.setAttribute(Qt.WA_DontShowOnScreen)       # laid out like a visible window, but never seen
    plot.resize(900, max(round(900 * size[1] / size[0]), 200))
    plot.show()
    plot.showGrid(grid, grid, opacity)
    for side, label in (("left", y_label), ("bottom", x_label)):
        plot.getAxis(side).setPen(c["disabled"])
        plot.getAxis(side).setTextPen(c["text"])
        plot.getAxis(side).enableAutoSIPrefix(False)
        if axis_labels:
            plot.setLabel(side, label)
    if scatter:
        plot.plot(x, y, pen=None, symbol="o", symbolSize=marker, symbolBrush=color, symbolPen=None)
    else:
        whole = fill and np.isfinite(y).all()
        plot.plot(x, y, pen=pg.mkPen(color, width=line_width), connect="finite", antialias=True,
                  fillLevel=float(y.min()) if whole else None,
                  fillBrush=wavelength_brush(110) if calibrated else pg.mkBrush(color + "30"))
    if limit is not None and (y >= limit).any():
        plot.plot(x[y >= limit], y[y >= limit], pen=None, symbol="o", symbolSize=6, symbolBrush=c["red"],
                  symbolPen=None)
    found = analyse(x, y, noise_floor=1e-4 if limit is None else 0.29)
    if peak and found["centroid"] is not None:
        plot.addItem(pg.InfiniteLine(found["peak"], pen=pg.mkPen(c["amber"], style=Qt.DashLine)), ignoreBounds=True)
    if view is not None:
        plot.setRange(xRange=view[0], yRange=view[1], padding=0)
    QApplication.sendPostedEvents()
    plot.grab()                                     # settles the axis sizes
    QApplication.sendPostedEvents()
    kind = os.path.splitext(path)[1].lower()
    if kind == ".svg":
        with open(path, "wb") as file:
            file.write(pg.exporters.SVGExporter(plot.plotItem).export(toBytes=True))
        plot.close()
        plot.deleteLater()
        return
    exporter = pg.exporters.ImageExporter(plot.plotItem)
    exporter.parameters()["width"] = size[0]
    picture = exporter.export(toBytes=True).scaled(*size, transformMode=Qt.SmoothTransformation)
    plot.close()
    plot.deleteLater()
    picture.setDotsPerMeterX(round(dpi / 0.0254))
    picture.setDotsPerMeterY(round(dpi / 0.0254))
    if kind in (".jpg", ".jpeg"):
        saved = picture.convertToFormat(QImage.Format_RGB32).save(path, "JPG", 95)
    else:
        saved = picture.save(path, "PNG")
    if not saved:
        raise OSError(f"Could not write {path}")


# -------------------------------------------------------------------- document

def _table(rows, widths=(170,)):
    body = ""
    for row in rows:
        cells = "".join(f"<td{f' width={widths[i]}' if i < len(widths) else ''}>"
                        f"{'<b>' if i == 0 else ''}{escape(value).replace(chr(10), '<br>')}{'</b>' if i == 0 else ''}"
                        "</td>" for i, value in enumerate(row))
        body += f"<tr>{cells}</tr>"
    return f"<table cellpadding='4' cellspacing='0'>{body}</table>"


def _readings(header, rows):
    """All readings, in four side-by-side blocks."""
    count = -(-len(rows) // 4)
    blocks = [rows[i:i + count] for i in range(0, len(rows), count)]
    head = "".join("".join(f"<td><b>{escape(name)}</b></td>" for name in header) + "<td width='16'></td>"
                   for _ in blocks)
    lines = ""
    for i in range(count):
        lines += "<tr>" + "".join(
            "".join(f"<td>{value}</td>" for value in (block[i] if i < len(block) else [""] * len(header)))
            + "<td></td>" for block in blocks) + "</tr>"
    return f"<table class='small' cellpadding='2' cellspacing='0'><thead><tr>{head}</tr></thead>{lines}</table>"


def write_pdf(path, details, scans, measurements, readings, warnings, calibrated, limit, x_label):
    """scans: {"Reference", "Sample", "Absorbance"} -> (x, y). Raises OSError if the file cannot be written."""
    c = theme.LIGHT
    name = dict(details).get("Sample", "")
    findings = describe(name, scans["Sample"], scans.get("Reference"), scans.get("Absorbance"), calibrated)
    with open(path, "ab"):          # QPrinter does not explain a locked file or a missing folder
        pass
    with tempfile.TemporaryDirectory() as folder:
        graphs = {}
        for title, color in (("Reference", c["violet"]), ("Sample", c["blue"]), ("Absorbance", c["absorbance"])):
            if title in scans:
                graphs[title] = os.path.join(folder, title + ".png")
                absorbance = title == "Absorbance"
                draw_graph(graphs[title], *scans[title], color, "Absorbance (A)" if absorbance else "Intensity",
                           x_label, calibrated, None if absorbance else limit)
        images = {title: QImage(file) for title, file in graphs.items()}

    printer = QPrinter(QPrinter.ScreenResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setPageSize(QPrinter.A4)
    printer.setPageMargins(16, 14, 16, 12, QPrinter.Millimeter)
    printer.setOutputFileName(path)
    printer.setDocName(f"Spectrum report {name}".strip())
    area = printer.pageRect()
    width, height, foot = area.width(), area.height(), 24
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(QFont("Segoe UI", 10))
    document.setDefaultStyleSheet(
        f"body {{ color: {c['text']}; }} h1 {{ font-size: 22pt; margin: 0; }}"
        f"h2 {{ font-size: 14pt; color: {c['accent_text']}; margin-top: 14px; margin-bottom: 4px; }}"
        f"p.muted {{ color: {c['muted']}; margin-top: 2px; }} p.warning {{ color: {c['danger']}; }}"
        "td.small, .small td { font-size: 8pt; }")
    document.addResource(QTextDocument.ImageResource, QUrl("logo"), QImage(theme.resource_path("Icons/letter-s.png")))
    for title, image in images.items():
        document.addResource(QTextDocument.ImageResource, QUrl(title), image)

    captions = {
        "Reference": "Light received through the blank. This is the 100% level (I0).",
        "Sample": "Light received through the sample (I).",
        "Absorbance": "A = -log10(I / I0). Higher means the sample absorbed more light."}

    def graph(title):
        return (f"<h2>{title} graph</h2><p class='muted'>{captions[title]}</p>"
                f"<p><img src='{title}' width='{int(width)}'></p>") if title in images else ""

    page_break = "<p style='page-break-before: always; margin: 0; font-size: 1pt;'></p>"
    notes = "".join(f"<p class='warning'><b>Check:</b> {escape(text)}</p>" for text in warnings)
    html = (f"<body><table width='100%'><tr><td width='58'><img src='logo' width='44'></td>"
            f"<td><h1>Spectrum Report</h1></td></tr></table>"
            f"<h2>Details</h2>{_table([row for row in details if row[1]])}"
            f"<h2>Findings</h2>{''.join(f'<p>{escape(text)}</p>' for text in findings)}{notes}"
            f"<h2>Measurements</h2>{_table(measurements, (170, 140, 140, 140))}"
            "<p class='muted'>Width, centroid, area and SNR are measured above the background. A dash means the value "
            "cannot be measured.</p>")
    if "Reference" in images:
        html += page_break + graph("Reference") + graph("Sample") + page_break + graph("Absorbance")
    else:
        html += page_break + graph("Sample")
    header, rows = readings
    if len(rows) <= MAX_ROWS:
        html += (page_break if "Reference" not in images else "") + f"<h2>Readings</h2><p class='muted'>I = intensity{', A = absorbance' if len(header) > 2 else ''}</p>{_readings(header, rows)}"
    else:
        html += f"<h2>Readings</h2><p>This scan has {len(rows)} readings. Export the CSV file for the full list.</p>"
    document.setPageSize(QSizeF(width, height - foot))
    document.setHtml(html + "</body>")

    painter = QPainter()
    if not painter.begin(printer):
        raise OSError(f"Could not write {path}")
    pages, body = document.pageCount(), height - foot
    for page in range(pages):
        if page:
            printer.newPage()
        painter.save()
        painter.translate(0, -page * body)
        document.drawContents(painter, QRectF(0, page * body, width, body))
        painter.restore()
        painter.setPen(QColor(c["muted"]))
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(QRectF(0, body + 4, width, foot - 4), Qt.AlignLeft | Qt.AlignVCenter, "SpectroPro Ultra")
        painter.drawText(QRectF(0, body + 4, width, foot - 4), Qt.AlignRight | Qt.AlignVCenter,
                         f"Page {page + 1} of {pages}")
    painter.end()
