# Changelog

All notable changes to MOKEapp. Dates are when the version was handed to the lab.

## 0.2.15 — 2026-12-29
- **Live photodetector reading in Hysteresis:** the multimeter's value is shown above Start/Stop as soon as
  the tab is opened, so the signal's stability can be watched before measuring. Idle, it reads the Keithley
  in the background (once a second, or as fast as a slow NPLC/filter setting allows) and never blocks the
  window; it stops when you leave the tab. While a loop is measured it shows each point's own reading and
  reads nothing extra.

## 0.2.14 — 2026-11-27
- **Closing is instant, whatever state the instruments are in.** The window now disappears as soon as you
  close it (X, Alt+F4 or a restart after Setup) and the clean-up runs in the background: stop the run, magnet
  ramped to 0 V, multimeter released. Before, that clean-up ran in the window itself, so instruments switched
  off overnight (seconds per GPIB command) made Windows show "not responding". If releasing an instrument is
  still blocked after 60 s, the app quits anyway (the magnet ramp comes first).

## 0.2.13 — 2026-11-26
- A failed run now logs where it failed (cycle, point, magnet voltage, seconds into the run, Keithley range,
  NPLC, filter), to find what the intermittent Keithley 2000 GPIB hangs have in common. On 2026-11-26 the
  meter alone (10 min, 6209 reads, magnet at 0 V) and the same Continuous sweep at ±3 V run outside the
  window (30 cycles, 6000 reads) both ran without a hang.

## 0.2.12 — 2026-11-26
- **Faster recovery when the multimeter stops answering:** on GPIB the app now resets the bus with an
  interface clear (~0.1 s) instead of a device clear, which took 16 s with the Keithley 2000 whatever the
  timeout. A meter that has stopped answering is now reported ~7 s after the failed read instead of ~21 s,
  so Continuous no longer looks frozen for that long.

## 0.2.11 — 2026-11-26
- **A multimeter that stops answering no longer hangs the app.** On 2026-11-26 the Keithley 2000 stopped
  answering on GPIB during a Continuous run: the read timed out, the device clear took 16 s and failed, and
  closing then sent it goodbye commands that each waited the full timeout on the GUI thread (window "not
  responding" for ~30 s). Now the clear and the goodbye commands use a 2 s timeout; when the clear fails the
  meter is marked as not responding, no more commands are sent to it, and the run stops with: switch the
  multimeter off and on, then Connect. Only a power cycle brought that Keithley back.

## 0.2.10 — 2026-11-18
- **Only one MOKEapp at a time on the real instruments.** Two copies opened a minute apart fought over the
  GPIB bus (Connect took ~20 s per attempt and failed with VI_ERROR_ABORT) and could both drive the magnet.
  A second copy now explains that one is already open and does not start; a restart after Setup waits up to
  15 s for the old copy to close. Simulated mode (`--sim`) is not limited.

## 0.2.9 — 2026-11-18
- **Fix: closing the window froze the app ("not responding").** When a multimeter read hung on GPIB (timeout
  plus a ~16 s bus clear), closing waited for it on the GUI thread. Now the window keeps repainting while the
  background tasks stop (magnet to 0 V first), the multimeter close gives up on a meter another thread is still
  waiting for, and a call still blocked inside VISA no longer keeps the process alive. Disconnect waits the
  same way.
- Test fix: the variable-intervals panel test used the nominal magnet R where the panel uses the measured one.

## 0.2.8 — 2026-11-18
- **Field calibration up to saturation:** the Calibration tab's Model list adds polynomials of degree 5, 7,
  9 and 11 (same selector, no new controls), so one calibration can cover the whole range of an iron-yoke
  magnet. The fit is done in I / max|I| (well conditioned at high degree) and still stored as plain
  coefficients of I, so calibration files keep their format.
- A fit that goes up and down inside its current range is refused with the reason (a field would match two
  currents, and `current_for` could not invert it). A cubic over a deeply saturated range is refused this
  way, and so are degree 7 and 9 fits of the P-MOKE data, which wiggle near the ends.
- P-MOKE calibrated with an external USB Hall teslameter (sweeps to ±20, ±10 and ±2 V, both branches, probe
  ~5 mm from the pole): polynomial 11 over −14.6…15.0 A (≈ ±180 mT), −20.09 mT/A at 0 A, max residual
  5.2 mT; reproduces a sweep not used in the fit to 1.3 mT rms. Sweeps differ by ~2–3 % with coil
  temperature and magnetic history, which is the floor of any fit.

## 0.2.7 — 2026-11-17
- **Variable intervals** in Hysteresis: a "Variable intervals" button under Sweep unfolds a table of X
  intervals (From, To, Points, Settle), so the saturations can be swept coarse and fast and the switching
  fine and slow. Limits are typed in the X axis unit (A; mT / Oe through the field calibration, inverted
  numerically with `CoilCalibration.current_for`) and kept in magnet volts; a "Fine around 0" preset fills
  three intervals from the amplitude. The cycle goes up through the intervals and back down through the
  same points (same grid every cycle, so averaging works); boundary points get the longer settle. The
  table is remembered per PC and written to the CSV header (`intervals:`). Invalid tables block Start
  with the reason.
- The Instruments tab's manual control shows the live magnet temperature too (last value kept at 0 A).
- Faster GUI: the magnet indicator restyles only when its color changes, and closing the window removes
  its application-wide wheel filter (they piled up in the tests). Diagnostics' settle check has a 2 mA
  floor, so a disconnected magnet is detected without waiting.

## 0.2.6 — 2026-11-17
- **Live magnet temperature indicator** in Continuous and Hysteresis, next to Start/Stop: the magnet
  resistance V/I from the Kepco monitors (trimmed mean over one cycle of the points with enough current,
  so the coil's inductive lag, +2 % while |I| rises and -2 % while it falls, cancels), its rise
  over the cold R from the diagnostics and the estimated temperature rise (copper, +0.39 %/°C), with the
  run's maximum. Green, amber above `resistance_warn_frac`, red above `resistance_stop_frac`. The heating
  no longer pops up in the warnings box; it is logged and kept in the run's result.
- **Stopping on overheating is optional:** new setting `safety.stop_on_overheat` ("Stop the run if the
  magnet overheats" in Setup, on by default; off in P-MOKE).
- **The Setup's max current is a recommendation, not a limit:** the amplitude and manual-control boxes
  show "rec. max" (i_max × R) and allow going above it, up to what the Kepco (v_max) and the DAQ
  (|gain| × AO range) can deliver. Above it the current line says so and the run logs it.
- Raw files with monitors have a new column `R_magnet_ohm` (V/I at each point).
- Diagnostics wait for the magnet current to settle before measuring R (iron-core magnets: L/R), so the
  cold R is no longer overestimated (P-MOKE's new magnet read 1.35 Ω instead of 1.27 Ω).
- A hot magnet no longer triggers monitor re-reads at every point.

## 0.2.5 — 2026-11-03
- **Fix (install):** MOKEapp needs Python 3.14, not "3.12+": on 3.12 it fails at import
  (`threading.Lock | None` in `gui/state.py`). README and `install/setup_pc.ps1` now ask for 3.14,
  and the script prefers `py -3.14` when several Pythons are installed.

## 0.2.4 — 2026-11-02
- MOKEapp is archived on Zenodo: DOI 10.5281/zenodo.23890037 (all versions; v0.2.3 is
  10.5281/zenodo.23890038). DOI badge and citation in the README, `doi` in `CITATION.cff`.

## 0.2.3 — 2026-11-02
- Citation metadata for the archived release on Zenodo (DOI): authors' ORCID iDs and the current
  version in `CITATION.cff`, more keywords.

## 0.2.2 — 2026-11-02
- README rewritten around a measurement, step by step, with screenshots of the interface
  (`docs/screenshots/`); MOKEapp described for longitudinal and polar MOKE.
- The repository keeps only what is needed to install, use and modify the app: lab-specific setups,
  the LabVIEW notes and the hardware bring-up scripts stay local; `config/example_setup.yaml` is the
  shared template. Lab notes for future sessions move to `CLAUDE.local.md` (local); `CLAUDE.md` keeps the
  project's working rules.

## 0.2.1 — 2026-11-02
- **Fix:** field calibrations were stored per setup file (`config/calibrations_<setup>.yaml`), so saving
  a setup under a new name ("L-MOKE") made the calibration in use disappear (it was not deleted).
  Calibrations now live in the app's `calibrations/` folder, one file per calibration, shared by every
  setup; `active.yaml` names the one in use. Old per-setup files are imported automatically and left
  untouched.
- Calibration tab: **Load from file...** (use any saved or older calibration again, also from an old
  multi-calibration file) and **Open folder**. Deleting a coil moves its files to `calibrations/deleted/`.
- Project reorganised: `docs/` (developer guide, LabVIEW migration notes, screenshots), `tools/hardware_checks/`
  (former `pruebas/`), `CLAUDE.md` handoff notes, this changelog.

## 0.2.0 — 2026-11-02
- **Instruments → Setup...**: pick the multimeter (VISA scan, *IDN? identification) and any NI-DAQmx device
  and its channels; Kepco limits and nominal magnet R; validation before saving; the app restarts with
  the new setup and remembers the last setup per PC. A new PC opens Setup on first start.
- Multimeter profiles chosen from *IDN?: Keithley 2000 family (tested), DMM6500/7510, 2100/2110, generic SCPI.
- **Kepco monitors optional**: without them the current is the programmed V / nominal R (`I_set_A [X]`,
  always saved), diagnostics warn (or check the magnet with a Hall probe), current/overheating checks off.
- X axis switch: **I measured | I programmed | Field (mT) | Field (Oe)**, remembered. Calibrations record
  whether they were made with the measured or programmed current and always use that one.
- Manual magnet control: **Set current** (V = I·R). DAQ AO range read from the device.
- Drift warning only when a real loop is above the noise. `install/setup_pc.ps1` for new PCs; pinned
  package versions.

## 0.1.7 — 2026-10-30
- "Even part" checkbox with a guide to read it; the magnet-drive plot keeps a ±0.25 V minimum span.

## 0.1.6 — 2026-10-30
- Odd/even **symmetrization** in Analysis (odd part, even part shown for diagnosis).

## 0.1.5 — 2026-10-29
- Optional **robust drift correction** (saturation plateaus, outliers ignored) next to "close each cycle";
  measured drift shown in Analysis; drift warning during runs.
- **Laser stability test** in Continuous (drift %/min, noise, drift per cycle).
- Hall probe support on a DAQ input (disabled until configured).

## 0.1.4 — 2026-10-29
- Renamed **MOKEapp**. Decimal point everywhere. X axis in A, mT or Oe; `H_Oe [X]` column.
- "Force B = 0 at I = 0" fit option and warnings for one-sided calibrations / offsets.
- Panels fit a 1366×720 screen without clipping.

## 0.1.3 — 2026-10-29
- **Calibration tab** (Hall-probe points, linear/polynomial fit, library per coil); `B_mT [X]` column with
  an English description of every column in the CSV header. Header STOP button removed. Auto-scale in Analysis.

## 0.1.2 — 2026-10-29
- Red Stop buttons; Continuous shows the signal and the magnet drive (no saving); single Auto-scale
  switch; Analysis opens and saves the last measurement even if it was not saved.

## 0.1.1 — 2026-10-29
- Live readout off the GUI thread; Keithley timeout follows NPLC/filter; monitor glitches re-measured;
  DAQ reset on reconnect; plots auto-scale and sit side by side; no mouse-wheel tab switching.

## 0.1.0 — 2026-10-28
- First version replacing the LabVIEW VI: Instruments (diagnostics), Continuous, Hysteresis, Analysis tabs;
  CSV with metadata; simulated instruments and tests.
