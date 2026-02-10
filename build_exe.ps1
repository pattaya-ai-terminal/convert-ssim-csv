$ErrorActionPreference = "Stop"

$python = ".\\.venv\\Scripts\\python.exe"
& $python -m PyInstaller --noconfirm --windowed --name "SSIM CSV Converter" --runtime-hook pyi_rth_six_path.py gui_app.py
