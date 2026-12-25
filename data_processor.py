"""Scan data, measurements and CSV output. No user interface code lives here."""
import csv
import datetime
import os

import numpy as np

MIN_PEAK_SNR = 5        # below this the "peak" is only noise, so its width means nothing
ADC_NOISE = 0.29        # rounding noise of a whole-number sensor reading, 1/sqrt(12)


def noise_level(y):
    """Point-to-point noise (the DER_SNR method). Slopes and background light do not affect it."""
    if len(y) < 7:
        return None
    return float(1.482602 / np.sqrt(6) * np.median(np.abs(2 * y[2:-2] - y[:-4] - y[4:])))


def background_level(y, noise):
    """Typical value of the darkest part of the scan."""
    return float(np.median(y[y <= np.percentile(y, 10) + 3 * noise]))


def _half_height_crossing(x, net, peak, step):
    half, i = net[peak] / 2, peak
    while 0 <= i + step < len(net):
        if net[i + step] <= half:
            fraction = (net[i] - half) / (net[i] - net[i + step])
            return x[i] + fraction * (x[i + step] - x[i])
        i += step
    return None             # the peak runs off the end of the scan


def analyse(x, y, noise_floor=ADC_NOISE):
    """Measurements of the tallest peak, with background removed. None means "cannot be measured"."""
    result = dict.fromkeys(("peak", "centroid", "maximum", "fwhm", "snr", "auc", "background"))
    x, y = np.asarray(x, float), np.asarray(y, float)
    good = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[good], kind="stable")
    x, y = x[good][order], y[good][order]
    if not len(y):
        return result
    tops = np.flatnonzero(y == y.max())
    peak = int(tops[len(tops) // 2])            # middle of a flat (saturated) top
    result.update(peak=float(x[peak]), maximum=float(y[peak]))
    noise = noise_level(y)
    if noise is None:
        return result
    noise = max(noise, noise_floor)
    background = background_level(y, noise)
    net = y - background
    result.update(background=background, snr=float(net[peak] / noise),
                  auc=float(np.sum((net[1:] + net[:-1]) / 2 * np.diff(x))))
    if result["snr"] < MIN_PEAK_SNR:
        return result
    left, right = (_half_height_crossing(x, net, peak, step) for step in (-1, 1))
    if left is not None and right is not None:
        result["fwhm"] = float(right - left)
    low = net < net[peak] * 0.1
    start = max((i for i in np.flatnonzero(low) if i < peak), default=-1) + 1
    end = min((i for i in np.flatnonzero(low) if i > peak), default=len(net))
    result["centroid"] = float(np.average(x[start:end], weights=net[start:end]))
    return result


class ScanData:
    """The current sweep, the last complete one, the reference and the wavelength calibration."""

    def __init__(self):
        self.points = []
        self.complete = []
        self.sweeps = 0
        self.reference = None           # (positions, intensities), sorted by position
        self.calibration = None         # ((position1, nm1), (position2, nm2))
        self.saturation = 4095

    # -------------------------------------------------------------- collecting

    def starts_new_sweep(self, x):
        """True when the device has gone back to the beginning."""
        if len(self.points) < 2:
            return False
        first, last = self.points[0][0], self.points[-1][0]
        backwards = (x - last) * (last - first) < 0
        return backwards and abs(x - first) < abs(x - last)

    def add(self, x, y):
        self.points.append((x, y))

    def finish_sweep(self):
        if self.points:
            self.complete, self.points = self.points, []
            self.sweeps += 1

    def end_scan(self, finished):
        """Keep the last complete sweep if the scan was stopped part-way through a later one."""
        if finished:
            self.finish_sweep()
        if self.complete:
            self.points = self.complete
        self.complete = []

    def clear(self):
        self.points, self.complete, self.sweeps = [], [], 0

    # ---------------------------------------------------------------- reading

    @property
    def calibrated(self):
        return self.calibration is not None

    def axis(self, positions):
        positions = np.asarray(positions, float)
        if self.calibration is None:
            return positions
        (p1, nm1), (p2, nm2) = self.calibration
        return nm1 + (positions - p1) * (nm2 - nm1) / (p2 - p1)

    @staticmethod
    def _columns(points):
        return np.array(points, float).reshape(-1, 2).T

    def intensity(self, points=None):
        position, y = self._columns(self.points if points is None else points)
        return self.axis(position), y

    def absorbance(self, points=None):
        """A = -log10(I / I0). Points without a usable reading on both sides are left blank (NaN)."""
        position, y = self._columns(self.points if points is None else points)
        if self.reference is None:
            return self.axis(position), np.full_like(y, np.nan)
        i0 = np.interp(position, *self.reference, left=np.nan, right=np.nan)
        usable = (y > 0) & (i0 > 0)
        ratio = np.divide(y, i0, out=np.full_like(y, np.nan), where=usable)
        return self.axis(position), -np.log10(ratio) + 0.0

    def set_reference(self):
        position, y = self._columns(self.points)
        order = np.argsort(position, kind="stable")
        self.reference = position[order], y[order]

    def saturated_mask(self):
        return self._columns(self.points)[1] >= self.saturation

    def save_csv(self, path, delimiter=",", decimals=0, header=True, point=".", encoding="utf-8",
                 line_ending="\r\n"):
        position, y = self._columns(self.points)
        columns = [("Position", [f"{v:g}" for v in position])]
        if self.calibrated:
            columns.append(("Wavelength (nm)", [f"{v:.2f}" for v in self.axis(position)]))
        columns.append(("Intensity", [f"{v:.{decimals}f}" for v in y]))
        if self.reference is not None:
            columns.append(("Absorbance", ["" if np.isnan(a) else f"{a:.4f}" for a in self.absorbance()[1]]))
        if point != ".":
            columns = [(name, [value.replace(".", point) for value in values]) for name, values in columns]
        with open(path, "w", newline="", encoding=encoding) as file:
            writer = csv.writer(file, delimiter=delimiter, lineterminator=line_ending)
            if header:
                writer.writerow([name for name, _ in columns])
            writer.writerows(zip(*(values for _, values in columns)))

    def load_csv(self, path):
        """Open a scan from the autosave history. Raises ValueError if it is not one."""
        with open(path, newline="", encoding="utf-8") as file:
            rows = list(csv.reader(file))
        if not rows or not {"Position", "Intensity"} <= set(rows[0]):
            raise ValueError("This file is not a saved scan.")
        x, y = rows[0].index("Position"), rows[0].index("Intensity")
        points = [(float(row[x]), float(row[y])) for row in rows[1:] if row]
        self.clear()
        self.points = points


class RawLog:
    """Text file with every line the device sends during one scan."""

    def __init__(self, folder, with_time, keep_days):
        os.makedirs(folder, exist_ok=True)
        now = datetime.datetime.now()
        if keep_days:
            for entry in os.scandir(folder):
                if entry.name.endswith(".log") and now.timestamp() - entry.stat().st_mtime > keep_days * 86400:
                    os.remove(entry.path)
        self.path = os.path.join(folder, now.strftime("raw_%Y-%m-%d_%H-%M-%S-%f.log"))
        self._file = open(self.path, "w", encoding="utf-8")
        self._with_time = with_time

    def write(self, lines):
        stamp = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3] + "  " if self._with_time else ""
        self._file.writelines(f"{stamp}{line.decode('ascii', 'replace').strip()}\n" for line in lines)

    def close(self):
        self._file.close()
