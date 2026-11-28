# NEXUS Rescue Check

**Version 2.0 · Windows desktop utility**

A local, read-only quality-control tool for recovered files. Built with Python, Tkinter and Pillow. German interface.

## Features

- Image verification and decoding, EXIF dates where available
- SHA-256 detection of byte-identical duplicates
- Empty files and read errors reported
- Live progress, cancellation and CSV/text reports
- No automatic deletion, moving or modification of source files

## Getting started

1. Install Python 3 for Windows with Tkinter.
2. Download or clone the repository.
3. Run `START_NEXUS.bat` and install Pillow if prompted.
4. Select a folder of recovered files and a separate report directory.
5. Start the scan.

Alternatively: `python -m pip install -r requirements.txt` then `python nexus_rescue_gui.pyw`.

For the command line: `python engine.py --source "D:\Recovered" --output "D:\Reports"`.

## Optional Windows executable

Run `EXE_ERSTELLEN.bat` to build an unsigned executable locally using PyInstaller. A compiled EXE is not included; the Windows build has not yet been verified.

## Limitations and privacy

This tool checks recovered files; it is not a disk imaging or filesystem recovery program. A decodable image can still contain visual corruption. Other formats are read and hashed, not fully validated. Reports may contain filenames, paths and metadata; do not publish them without reviewing them. The scan does not require network access.

See `ANLEITUNG.txt` for German instructions.
