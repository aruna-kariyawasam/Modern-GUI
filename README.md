# SpectroPro Ultra

Desktop software for a serial spectrophotometer. It scans, plots, measures and reports spectra from a
microcontroller-based instrument, in one window.

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![PyQt5](https://img.shields.io/badge/PyQt-5.15-41CD52?logo=qt&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)

![Main window showing a real scan of room light, with six measurements above the graph](docs/screenshots/main-dark.png)

> The scan above is a real reading of room light from the spectrophotometer, taken on 5 July 2025 before wavelength
> calibration, so it shows positions. The absorbance and PDF report pictures use the built-in simulated device and an
> example calibration. They are not real measurements.

## Features

- **Live spectrum:** single or continuous scans, zoom, crosshair and peak marker. Once calibrated, the graph shows the
  real colour of each wavelength.
- **Six measurements:** peak, maximum, width (FWHM), centroid, area (AUC) and signal-to-noise ratio. Background light
  is removed from the last four.
- **Absorbance:** set a blank as the reference and see absorbance straight away.
- **Honest results:** saturated readings are marked in red, and a value that cannot be measured shows a dash.
- **PDF report:** details, written findings, the reference, sample and absorbance graphs, and the readings.
- **Export:** CSV, PNG, JPEG, SVG and screenshots, with optional auto-save and scan history.
- **Open saved scans:** *Open CSV* shows a scan again, also one from the first version of the app.
- **Reliable serial link:** unplugging the device keeps your readings, and the app can reconnect by itself.
- **Your way:** dark and light themes, accent colours, 19 editable shortcuts, high-contrast and colour-blind modes, and
  five interface languages (English, Chinese, Korean, French and Russian).
- **Any screen:** from 800 x 480 panels up to 4K.

## Screenshots

| Absorbance, dark theme | Absorbance, light theme |
|---|---|
| ![Absorbance curve in the dark theme](docs/screenshots/absorbance-dark.png) | ![Absorbance curve in the light theme](docs/screenshots/absorbance-light.png) |

| Graph settings | Keyboard shortcuts |
|---|---|
| ![Graph page of the settings window](docs/screenshots/settings-graph.png) | ![Shortcuts page of the settings window](docs/screenshots/settings-shortcuts.png) |

**PDF report**

![The three pages of an example PDF report](docs/screenshots/report.png)

<details>
<summary>On a small 800 x 480 screen</summary>

![Compact layout on a small screen, showing the same room light scan](docs/screenshots/small-screen.png)

</details>

## Getting started

You need Python 3.9 or newer.

```bash
git clone https://github.com/aruna-kariyawasam/Modern-GUI.git
cd Modern-GUI
pip install -r requirements.txt
python main_application.py
```

**No hardware?** Choose *Simulated device* as the port, press *Connect*, then *Start scan*. Files saved from it are
marked `SIMULATED`.

### Measure absorbance

1. Choose the port and baud rate, then press **Connect**.
2. Put the blank in place, scan it, and press **Set Ref.**
3. Put the sample in place and scan it.
4. Tick **Show absorbance**, or press **Report** for the full PDF.

## Wavelength calibration

The instrument sends positions, not wavelengths, so the axis says "Position" until you calibrate it:

1. Scan two light sources whose wavelengths you know, such as two lasers, and note each peak position.
2. Open *Settings > Measurement*, tick *Convert positions to nanometres*, and enter both pairs.

This assumes that wavelength changes in a straight line with position. Check it with a third known source.

## Device protocol

Messages are plain text, and each one ends with a new line.

| Direction | Message | Meaning |
|---|---|---|
| App to device | `d#101#1002` | Start scanning |
| App to device | `STOP` | Stop scanning |
| Device to app | `d#150#1433` | Position 150, intensity 1433 (decimals are accepted) |

A sweep ends when the position returns to the start, or when the device goes quiet. *Single* mode then stops.
*Continuous* mode carries on, and sends the start message again if the device has gone quiet.

## How the measurements work

| Measurement | Method |
|---|---|
| Background | Median of the darkest part of the scan |
| Peak | Position of the highest reading |
| Width (FWHM) | Full width of the tallest peak at half its height above the background |
| Centroid | Weighted centre of the tallest peak, above the background |
| Area (AUC) | Area of the whole scan above the background |
| SNR | Peak height above the background, divided by point-to-point noise (DER_SNR method) |
| Absorbance | `-log10(I / I0)`, where `I0` is the reference scan |

A dash means that the value cannot be measured, for example when the peak runs off the end of the scan or SNR is
below 5. The written findings in a report describe how the sample absorbs light. They do not identify the substance.

## Keyboard shortcuts

| Keys | Action | Keys | Action |
|---|---|---|---|
| `F5` / `F6` | Start / stop scan | `Ctrl+S` | Save now |
| `Ctrl+Shift+C` | Connect or disconnect | `Ctrl+E` | Export CSV |
| `Ctrl+B` | Set reference | `Ctrl+P` | Export report |
| `Ctrl+Shift+A` | Show or hide absorbance | `Ctrl+T` | Switch theme |
| `Ctrl+0` | Zoom or reset the view | `F11` | Full screen |
| `Ctrl+O` | Open CSV | `Ctrl+L` | Clear graph |

You can change all of them in *Settings > Shortcuts*.

## Project structure

| File | Purpose |
|---|---|
| `main_application.py` | Main window |
| `serial_handler.py` | Serial link and simulated device |
| `data_processor.py` | Scan data, measurements, CSV and raw logs |
| `report.py` | PDF report and graph pictures |
| `settings_dialog.py` | Settings window and storage |
| `theme.py`, `spectrum_bar.py` | Colours, styles, icons and the wavelength strip |
| `regional.py` | Translations, number, date and time formats |
| `about.py` | App details and support contacts |
| `ModernSpectro.ui` | Window layout for Qt Designer |
| `ModernSpectro.py` | Generated from the `.ui` file. Do not edit it |
| `CSV/` | Saved scans from the instrument |
| `tests/` | Automated tests |

After changing the layout in Qt Designer, run `pyuic5 ModernSpectro.ui -o ModernSpectro.py`.

## Tests and packaging

```bash
pip install -r requirements-dev.txt
python -m pytest tests
pyinstaller SpectroProUltra.spec --noconfirm
```

The packaged app is written to `dist/`. The tests replace the serial port with a simulated one, so they need no
hardware.

## Known limits

- Calibration uses two points and a straight line.
- Messages, help and PDF reports are in English only.

## Support

Open an [issue](https://github.com/aruna-kariyawasam/Modern-GUI/issues), or use *Settings > About > Report Bug* in the
app.
