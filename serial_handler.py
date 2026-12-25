"""Serial link to the spectrophotometer. Reads never block, so the window stays responsive.

Protocol: the app sends CMD_START / CMD_STOP; the device answers with lines like  d#150#1433
(position, intensity).
"""
import logging
import math
import random
import time

import serial
import serial.tools.list_ports
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

CMD_START = b"d#101#1002\n"
CMD_STOP = b"STOP\n"
SIMULATED = "Simulated device"
MAX_LINE = 4096
IDLE_POLL_MS = 100      # between scans the port is only watched for being unplugged
PARITY = {"None": serial.PARITY_NONE, "Even": serial.PARITY_EVEN, "Odd": serial.PARITY_ODD,
          "Mark": serial.PARITY_MARK, "Space": serial.PARITY_SPACE}


def parse_line(line):
    """Return (position, intensity), or None if the line is not a valid reading."""
    parts = line.decode("ascii", errors="ignore").strip().split("#")
    if len(parts) != 3 or parts[0] != "d":
        return None
    try:
        x, y = float(parts[1]), float(parts[2])
    except ValueError:
        return None
    return (x, y) if math.isfinite(x) and math.isfinite(y) else None


class SimulatedPort:
    """Stands in for the hardware: repeats a 100 to 199 sweep until told to stop."""

    def __init__(self):
        self.is_open = True
        self._running = False
        self._x = 100
        self._next = 0.0
        self._out = b""

    def write(self, data):
        if data == CMD_START:
            self._running, self._x, self._next = True, 100, time.monotonic()
        elif data == CMD_STOP:
            self._running = False

    @property
    def in_waiting(self):
        while self._running and time.monotonic() >= self._next:
            y = 220 + 2400 * math.exp(-(self._x - 150) ** 2 / 128) + random.gauss(0, 8)
            self._out += b"d#%d#%d\n" % (self._x, y)
            self._x = 100 if self._x == 199 else self._x + 1
            self._next += 0.02
        return len(self._out)

    def read(self, count):
        data, self._out = self._out[:count], self._out[count:]
        return data

    def reset_input_buffer(self):
        self._out = b""

    def flush(self):
        pass

    def close(self):
        self.is_open = False


class SerialHandler(QObject):
    points_received = pyqtSignal(list)              # [(position, intensity), ...]
    connection_changed = pyqtSignal(bool, str)      # connected, description
    connection_lost = pyqtSignal(str)               # emitted once when the device disappears

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port = None
        self.port_name = ""
        self.scan_active = False
        self._write_timeout = 1.0
        self._buffer = b""
        self._timer = QTimer(self)
        self.options = {}               # line settings, see open()
        self.on_raw = None              # called with every complete line from the device
        self._read_interval = 20
        self._timer.setInterval(IDLE_POLL_MS)
        self._timer.timeout.connect(self._poll)

    @staticmethod
    def available_ports():
        return [(p.device, p.description or "") for p in serial.tools.list_ports.comports()]

    def configure(self, read_interval, timeout):
        """Both in milliseconds."""
        self._read_interval = read_interval
        if self.scan_active:
            self._timer.setInterval(read_interval)
        self._write_timeout = min(timeout, 2000) / 1000

    def is_connected(self):
        return self.port is not None

    def open(self, name, baud):
        """Raises serial.SerialException if the port cannot be opened."""
        self.close()
        self.port = SimulatedPort() if name == SIMULATED else self._real_port(name, int(baud))
        self.port_name = name
        self._buffer = b""
        self._timer.start()
        logging.info("Connected to %s at %s baud", name, baud)
        self.connection_changed.emit(True, name if name == SIMULATED else f"{name} @ {baud}")

    def _real_port(self, name, baud):
        """DTR and RTS are set before opening, so they can keep a board from resetting on connect."""
        options, port = self.options, serial.Serial()
        port.port, port.baudrate, port.timeout, port.write_timeout = name, baud, 0, self._write_timeout
        port.bytesize = int(options.get("data_bits", 8))
        port.parity = PARITY[options.get("parity", "None")]
        stop_bits = float(options.get("stop_bits", 1))
        port.stopbits = 1.5 if stop_bits == 1.5 else int(stop_bits)
        flow = options.get("flow", "None")
        port.xonxoff, port.rtscts, port.dsrdtr = flow == "XON/XOFF", flow == "RTS/CTS", flow == "DSR/DTR"
        port.dtr, port.rts = options.get("dtr", True), options.get("rts", True)
        port.open()
        return port

    def close(self):
        if self.port is None:
            return
        self.stop_scan()
        self._drop_port()

    def _drop_port(self):
        self._timer.stop()
        port, self.port = self.port, None
        self.scan_active = False
        self._buffer = b""
        if port is not None:
            try:
                port.close()
            except (OSError, serial.SerialException):
                pass
            self.connection_changed.emit(False, "")

    def _lost(self, error):
        name = self.port_name
        logging.error("%s was lost: %s", name, error)
        self._drop_port()
        self.connection_lost.emit(f"{name} stopped responding and was disconnected.\n\n{error}")

    def start_scan(self):
        """Throw away anything left from the previous scan, then ask for a new one."""
        if self.port is None:
            return False
        try:
            self.port.reset_input_buffer()
            self._buffer = b""
            self.port.write(CMD_START)
        except (OSError, serial.SerialException) as error:
            self._lost(error)
            return False
        self.scan_active = True
        self._timer.setInterval(self._read_interval)
        logging.info("Scan started")
        return True

    def stop_scan(self):
        if self.port is None or not self.scan_active:
            return
        self.scan_active = False
        self._timer.setInterval(IDLE_POLL_MS)
        logging.info("Scan stopped")
        try:
            self.port.write(CMD_STOP)
            self.port.flush()
        except (OSError, serial.SerialException) as error:
            self._lost(error)

    def _poll(self):
        try:
            waiting = self.port.in_waiting
            data = self.port.read(waiting) if waiting else b""
        except (OSError, serial.SerialException) as error:
            self._lost(error)
            return
        if not data or not self.scan_active:
            return
        *lines, rest = (self._buffer + data).split(b"\n")
        self._buffer = rest if len(rest) <= MAX_LINE else b""
        if self.on_raw and lines:
            self.on_raw(lines)
        points = []
        for line in lines:
            point = parse_line(line)
            if point:
                points.append(point)
            elif line.strip():
                logging.warning("Ignored a line from the device: %r", line[:80])
        if points:
            self.points_received.emit(points)
