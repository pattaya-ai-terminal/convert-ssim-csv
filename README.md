# SSIM CSV Converter

Convert airline SSIM schedule files to CSV and back.

This repo includes:
- A desktop GUI built with PySide6 (`gui_app.py`)
- The original Streamlit app (`app.py`)
- Build scripts for a portable `.exe` and an Inno Setup installer

## Features
- SSIM -> CSV conversion with selectable date format (`iso`, `eng`, `thai`)
- CSV -> SSIM conversion matching the sample fixed-width layout
- Handles common Thai encodings when reading files

## Requirements
- Windows
- Python 3.12+

### Python packages
Install dependencies (in the included venv if available):
```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```

For desktop GUI build:
```powershell
.\.venv\Scripts\python -m pip install pyside6 pyinstaller
```

## Run Desktop GUI
```powershell
.\.venv\Scripts\python gui_app.py
```

## Run Streamlit App
```powershell
.\.venv\Scripts\python -m streamlit run app.py --server.port 8501
```

## Build Portable EXE
```powershell
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```
Output:
- `dist\SSIM CSV Converter\SSIM CSV Converter.exe`

## Build Installer (Inno Setup)
1. Install Inno Setup (so `iscc` is on PATH).
2. Build:
```powershell
powershell -ExecutionPolicy Bypass -File build_installer.ps1
```
Output:
- `dist_installer\SSIM-CSV-Converter-Setup.exe`

