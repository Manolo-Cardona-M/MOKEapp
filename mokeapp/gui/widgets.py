"""Reusable widgets: status light, sweep parameter form, plot factory, auto-scale, wheel guard."""
import logging

import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QSpinBox, QTabBar, QWidget)

from mokeapp.core.calibration import MT_TO_OE
from mokeapp.core.processing import DRIFT_METHODS
from mokeapp.core.waveforms import WAVEFORMS
from mokeapp.gui import theme

READ_OVERHEAD_S = 0.055  # Keithley read + DAQ capture per point at NPLC 1, no filter (measured ~50 ms)
FAST_READ_S = 0.045      # the Keithley estimate at NPLC 1, no filter, which READ_OVERHEAD_S already covers

log = logging.getLogger(__name__)

COLORS = {"ok": "#2e9d4a", "pass": "#2e9d4a", "warn": "#d99a1e", "fail": "#d33f3f", "off": "#9a9a9a"}


class StatusLight(QLabel):
    def __init__(self, state: str = "off"):
        super().__init__()
        self.setFixedSize(16, 16)
        self.set_state(state)

    def set_state(self, state: str) -> None:
        self.setStyleSheet(f"background:{COLORS[state]}; border-radius:8px;")


class MagnetHeatPill(QLabel):
    """Live magnet temperature from the Kepco monitors (R = V/I): green, amber above the Setup's warning
    rise, red above its stop rise. It only informs; whether a hot magnet stops the run is a Setup choice."""

    STATES = {"none": "off", "ok": "ok", "warm": "warn", "hot": "hot"}

    def __init__(self):
        super().__init__()
        self.setObjectName("statusPill")
        self.setWordWrap(True)
        self.reset(monitors=False)

    def reset(self, monitors: bool, safety=None, r_cold: float | None = None) -> None:
        if not monitors:
            self._show("off", "Magnet temperature: needs the Kepco monitors")
            self.setToolTip("Wire the Kepco current/voltage monitors (Setup) to follow the magnet temperature.")
            return
        self._show("off", "Magnet: waiting for current")
        if safety is not None and r_cold:
            stop = (f"stops the run above +{safety.resistance_stop_frac * 100:.0f} %" if safety.stop_on_overheat
                    else "never stops the run (Setup)")
            self.setToolTip(f"Magnet resistance V/I at the Kepco monitors, against the cold R = {r_cold:.3f} Ω "
                            f"(diagnostics).\nCopper: +0.39 % per °C. Amber above "
                            f"+{safety.resistance_warn_frac * 100:.0f} %, red above "
                            f"+{safety.resistance_stop_frac * 100:.0f} %; {stop}.")

    def update_heat(self, h, measuring: bool = True) -> None:
        """measuring=False: no current now, so R cannot be read; the last estimate stays, marked as such."""
        if h is None or h.level == "none":
            return
        self._show(self.STATES[h.level],
                   f"Magnet {h.r_ohm:.3f} Ω · {h.rise * 100:+.1f} % ≈ {h.delta_c:+.0f} °C   "
                   f"(max {h.peak_rise * 100:+.1f} %)" + ("" if measuring else "   · last value, no current now"))

    def _show(self, state: str, text: str) -> None:
        self.setText(f"●  {text}")
        if self.property("state") == state:     # called at every point: restyle only when the color changes
            return
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)
        if not theme.current.get("styled"):
            color = {"ok": "#2e9d4a", "warn": "#d99a1e", "hot": "#d33f3f", "off": "#9a9a9a"}[state]
            self.setStyleSheet(f"color:{color}; font-weight:bold;")


class LiveSignal(QLabel):
    """Live photodetector reading (the Keithley), shown in a measurement tab.

    While the tab is on screen and nothing else uses the instruments it reads the Keithley in a background
    thread, one reading after another (at most once a second): a slow setting (NPLC 10 + filter ≈ 8 s per
    reading) never blocks the window. While a sweep runs it shows the sweep's own readings (`show_point`)
    and reads nothing itself."""

    INTERVAL_MS = 1000

    def __init__(self, state):
        super().__init__()
        self.state = state
        self.setObjectName("liveSignal")
        self.setStyleSheet("font-size:15px; font-weight:bold;")
        self.setToolTip("Photodetector voltage read by the multimeter: live while idle, "
                        "each point's reading while measuring.")
        self._poller = None
        self._failing = False
        self.timer = QTimer(self)
        self.timer.setInterval(self.INTERVAL_MS)
        self.timer.timeout.connect(self.poll)
        self._set("-")

    def _set(self, text: str) -> None:
        self.setText(f"Photodetector   {text}")

    def showEvent(self, e):      # the tab came on screen: read at once, then every second
        super().showEvent(e)
        self.timer.start()
        self.poll()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def show_point(self, signal: float) -> None:
        self._set(f"{signal:+9.5f} V")

    def poll(self) -> None:
        from mokeapp.gui.state import FuncThread
        s = self.state
        if s.busy or not self.isVisible() or (self._poller is not None and self._poller.isRunning()):
            return
        k = s.inst.keithley
        if not k.connected:
            self._set("- (multimeter not connected)")
            return

        def read():
            if not s.io_lock.acquire(blocking=False):
                return None     # a sweep or diagnostics owns the instruments
            try:
                return k.read(), None
            except Exception as e:      # returned, not raised: no traceback in the log every second
                return None, e
            finally:
                s.io_lock.release()

        self._poller = FuncThread(read, self)
        self._poller.done.connect(lambda result, _: self._show_poll(result))
        self._poller.start()

    def _show_poll(self, result) -> None:
        if result is None or self.state.busy:
            return
        value, err = result
        if err is not None:
            # keep polling: the Keithley driver clears itself after a timeout, so the next read usually works.
            # Log only the first failure of a series.
            if not self._failing:
                log.error("Live photodetector readout failed: %s: %s", type(err).__name__, err)
            self._failing = True
            self._set(f"readout error: {type(err).__name__}")
            return
        self._failing = False
        self.show_point(value)

    def stop_tasks(self) -> list:
        """Stop reading; return the read still running, if any (the caller waits, off the GUI thread)."""
        self.timer.stop()
        return [self._poller] if self._poller is not None and self._poller.isRunning() else []


def make_plot(title: str, xlabel: str, ylabel: str) -> pg.PlotWidget:
    w = pg.PlotWidget(title=title)
    w.setLabel("bottom", xlabel)
    w.setLabel("left", ylabel)
    w.showGrid(x=True, y=True, alpha=theme.current["grid"])
    w.setMinimumSize(250, 200)
    return w


class AutoScale(QWidget):
    """One switch for live plots: while ON every redraw re-fits the plots, so curves can't get lost
    off-screen. Zooming or panning a plot with the mouse turns it OFF (to look closely while
    measuring); clicking it turns it ON again and re-fits at once."""

    def __init__(self, plots: dict[pg.PlotWidget, str]):
        """plots: plot -> axis to auto-scale ('xy', or 'y' for a strip chart with a fixed time axis)."""
        super().__init__()
        self.plots = plots
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.button = QPushButton()
        self.button.setObjectName("autoscale")
        self.button.setCheckable(True)
        self.button.setChecked(True)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        h.addWidget(self.button)
        h.addWidget(self.hint)
        h.addStretch()
        self.button.toggled.connect(self._toggled)
        for p in plots:
            p.getViewBox().sigRangeChangedManually.connect(lambda *_: self.button.setChecked(False))
        self._toggled(True)

    def _toggled(self, on: bool) -> None:
        self.button.setText("Auto-scale: ON" if on else "Auto-scale: OFF")
        self.hint.setText("plots follow the data" if on else "you zoomed by hand — click to follow the data again")
        if on:
            self.apply()

    @property
    def on(self) -> bool:
        return self.button.isChecked()

    def apply(self) -> None:
        if not self.on:
            return
        for p, axes in self.plots.items():
            if axes == "y":
                p.enableAutoRange(axis=pg.ViewBox.YAxis)
            else:
                p.enableAutoRange()

    def fit(self) -> None:
        self.button.setChecked(True)
        self.apply()


class DriftCombo(QComboBox):
    """Drift correction choice: Off / Close each cycle / Saturation plateaus (robust)."""

    TIPS = {
        "off": "No correction: the signal as measured.",
        "endpoints": "Tilts each cycle so it ends where it started (uses only the first and last point).",
        "plateaus": "Fits the drift on all saturated points of the cycle (both sides, beginning to end), "
                    "so noise or a jump at the start does not tilt the loop. Needs a loop that saturates; "
                    "otherwise it falls back to 'Close each cycle'.",
    }

    def __init__(self):
        super().__init__()
        for key, name in DRIFT_METHODS.items():
            self.addItem(name, key)
            self.setItemData(self.count() - 1, self.TIPS[key], Qt.ToolTipRole)
        self.setToolTip("Laser drift correction, applied per cycle. The raw file is never modified.")

    @property
    def method(self) -> str:
        return self.currentData()

    def set_method(self, method) -> None:
        """Accepts the method name, or the bool that older files stored."""
        key = "endpoints" if method is True else ("off" if method in (False, None) else str(method))
        idx = self.findData(key)
        self.setCurrentIndex(idx if idx >= 0 else 0)


FIELD_MODES = ("mT", "Oe")
CURRENT_MODES = ("current", "current_set")     # measured (Kepco monitor) / programmed (V/R)


class XAxisToggle(QWidget):
    """'I measured | I programmed | mT | Oe' switch for the X axis.

    The choice lives in AppState, so Hysteresis and Analysis always show the same X. Each button is
    only enabled when that quantity exists here: measured current needs the Kepco monitors (or the
    column in the file), the field needs a calibration, a Hall probe or a field column. When the
    shared choice is not available, the plot falls back to the closest one.
    """

    def __init__(self, state, field_available=None, measured_available=None, programmed_available=None):
        super().__init__()
        self.state = state
        self.field_available = field_available or (lambda: state.field_available)
        self.measured_available = measured_available or (lambda: state.inst.monitors)
        self.programmed_available = programmed_available or (lambda: True)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(QLabel("X axis:  "))
        self.current_btn = QPushButton("I measured")
        self.current_btn.setToolTip("Magnet current measured at the Kepco current monitor")
        self.set_btn = QPushButton("I programmed")
        self.set_btn.setToolTip("Current asked for: programmed voltage / nominal magnet R (setup)")
        self.mt_btn = QPushButton("Field (mT)")
        self.oe_btn = QPushButton("Field (Oe)")
        self.buttons = {"current": self.current_btn, "current_set": self.set_btn,
                        "mT": self.mt_btn, "Oe": self.oe_btn}
        for (mode, b), name in zip(self.buttons.items(), ("segLeft", "segMid", "segMid", "segRight")):
            b.setObjectName(name)
            b.setCheckable(True)
            b.clicked.connect(lambda _, m=mode: self.state.set_x_mode(m))
            h.addWidget(b)
        state.x_mode_changed.connect(lambda _: self.refresh())
        state.calibration_changed.connect(self.refresh)
        self.refresh()

    def _available(self, mode: str) -> bool:
        if mode in FIELD_MODES:
            return self.field_available()
        return self.measured_available() if mode == "current" else self.programmed_available()

    @property
    def mode(self) -> str:
        """The X actually plotted: the shared choice, or the closest one available here."""
        want = self.state.x_mode
        for mode in (want, "current", "current_set"):
            if self._available(mode):
                return mode
        return "current_set"

    def refresh(self) -> None:
        for mode, b in self.buttons.items():
            b.setEnabled(self._available(mode))
            b.setChecked(self.mode == mode)
        tip = "" if self.field_available() else ("No field calibration: make one in the Calibration tab "
                                                 "(or wire a Hall probe to the DAQ, see Setup)")
        for mode in FIELD_MODES:
            self.buttons[mode].setToolTip(tip)
        if not self.measured_available():
            self.current_btn.setToolTip("No measured current: the Kepco monitors are not wired (Setup)")


def to_x(mode: str, field_mT):
    """Field in the unit of the X mode (Oe = 10 × mT, i.e. H in air from μ0H)."""
    return field_mT * MT_TO_OE if mode == "Oe" else field_mT


def x_label(mode: str) -> str:
    return {"mT": "Magnetic field μ0H (mT)", "Oe": "Magnetic field H (Oe)",
            "current_set": "Magnet current, programmed (A)"}.get(mode, "Magnet current (A)")


class WheelGuard(QObject):
    """App-wide event filter against accidental mouse-wheel changes.

    - Tab bars ignore the wheel (it used to flip between tabs).
    - Spin boxes and combo boxes only react to the wheel after being clicked; otherwise the wheel
      scrolls the panel instead of silently changing e.g. the magnet amplitude.
    """

    def eventFilter(self, obj, event):
        t = event.type()
        if t == QEvent.Polish and isinstance(obj, (QAbstractSpinBox, QComboBox)):
            obj.setFocusPolicy(Qt.StrongFocus)     # the wheel must not give them focus
        elif t == QEvent.Wheel:
            if isinstance(obj, QTabBar) or (isinstance(obj, (QAbstractSpinBox, QComboBox)) and not obj.hasFocus()):
                event.ignore()      # ignored + filtered: Qt passes the wheel on to the parent (scroll area)
                return True
        return False


class SweepParams(QGroupBox):
    """Waveform, amplitude (with max allowed label), points and settle time."""

    def __init__(self, state, title="Sweep"):
        super().__init__(title)
        self.state = state
        d = state.cfg.defaults
        form = QFormLayout(self)
        form.setVerticalSpacing(6)

        self.waveform = QComboBox()
        self.waveform.addItems(WAVEFORMS)
        self.waveform.setCurrentText(d.waveform)
        form.addRow("Waveform", self.waveform)

        self.amplitude = QDoubleSpinBox()
        self.amplitude.setDecimals(2)
        self.amplitude.setSingleStep(0.5)
        self.amplitude.setSuffix(" V")
        self.max_label = QLabel()
        self.max_label.setStyleSheet("color:#b23b3b;")
        h = QHBoxLayout()
        h.addWidget(self.amplitude, 1)
        h.addWidget(self.max_label)
        form.addRow("Magnet amplitude", h)
        self.current_label = QLabel()
        # must wrap: a long unwrapped label sets the panel's minimum width, and when a scroll bar appears
        # the right edge of every box gets clipped
        self.current_label.setWordWrap(True)
        form.addRow("", self.current_label)

        self.points = QSpinBox()
        self.points.setRange(4, 10000)
        self.points.setValue(d.points_per_cycle)
        form.addRow("Points per cycle", self.points)

        self.settle = QDoubleSpinBox()
        self.settle.setRange(0, 10000)
        self.settle.setDecimals(0)
        self.settle.setSuffix(" ms")
        self.settle.setValue(d.settle_ms)
        form.addRow("Settle time", self.settle)

        self.time_label = QLabel()
        form.addRow("Time per cycle", self.time_label)
        self.cycle_override = None      # () -> (volts, settle s) of one cycle, or None for the plain sweep

        self.update_limits()
        self.amplitude.setValue(min(d.amplitude_V, state.recommended_voltage))
        for sig in (self.amplitude.valueChanged, self.points.valueChanged, self.settle.valueChanged):
            sig.connect(self._update_labels)
        state.limits_changed.connect(self.update_limits)
        state.calibration_changed.connect(self._update_labels)
        self._update_labels()

    def update_limits(self) -> None:
        """The box stops at the hard limit (Kepco / DAQ); the label shows the recommended maximum from the
        Setup's current limit, which can be exceeded on purpose."""
        vmax, vrec = self.state.max_voltage, self.state.recommended_voltage
        self.amplitude.setRange(0.0, vmax)
        self.max_label.setText(f"rec. max ±{vrec:.1f} V")
        self.max_label.setToolTip(f"Recommended: {vrec / self.state.resistance:.1f} A (Max current in Setup) with "
                                  f"the magnet's R = {self.state.resistance:.2f} Ω.\nAbove it is allowed up to "
                                  f"±{vmax:.1f} V, what the Kepco and the DAQ can deliver: watch the magnet "
                                  "indicator.")
        self._update_labels()

    def _update_labels(self) -> None:
        i = self.amplitude.value() / self.state.resistance
        text = f"≈ ±{i:.2f} A"
        if self.amplitude.value() > self.state.recommended_voltage + 1e-9:
            text += f" — above the {self.state.cfg.kepco.i_max:g} A recommended"
        cal = self.state.calibration
        if cal is not None:
            b = max(abs(float(cal.field(i))), abs(float(cal.field(-i))))
            text += f" · ±{b:.3g} mT · ±{b * MT_TO_OE:.3g} Oe"
            if not (cal.in_range(i) and cal.in_range(-i)):
                text += " (extrapolated)"
        self.current_label.setText(text)
        self.current_label.setToolTip(f"Magnet R = {self.state.resistance:.2f} Ω"
                                      + (f"; calibration: {cal.summary()}" if cal else ""))
        read_s = self.read_time_s()
        t = self.cycle_time_s()
        self.time_label.setText(f"≈ {t:.0f} s" + (f"  ({read_s:.2f} s per point)" if read_s > 0.2 else ""))

    def read_time_s(self) -> float:
        """Keithley read + DAQ capture per point; slow Keithley settings (high NPLC, filter) add to it."""
        return READ_OVERHEAD_S + max(0.0, getattr(self.state.inst.keithley, "read_time_s", 0.0) - FAST_READ_S)

    def cycle_time_s(self) -> float:
        cycle = self.cycle_override() if self.cycle_override else None    # variable intervals (Hysteresis)
        if cycle is not None:
            volts, settles = cycle
            return float(settles.sum()) + len(volts) * self.read_time_s()
        return self.points.value() * (self.settle.value() / 1000 + self.read_time_s())

    def values(self) -> dict:
        return {"waveform": self.waveform.currentText(), "amplitude_V": self.amplitude.value(),
                "points_per_cycle": self.points.value(), "settle_ms": self.settle.value()}
