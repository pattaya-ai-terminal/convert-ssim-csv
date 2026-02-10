$ErrorActionPreference = "Stop"

function Find-Iscc {
    # 0) Explicit override
    if ($env:INNO_SETUP_ISCC -and (Test-Path $env:INNO_SETUP_ISCC)) {
        return $env:INNO_SETUP_ISCC
    }

    # 1) PATH
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    # 2) Common install locations
    $candidates = @(
        "$env:ProgramFiles\\Inno Setup 6\\ISCC.exe",
        "$env:ProgramFiles(x86)\\Inno Setup 6\\ISCC.exe",
        "$env:LocalAppData\\Programs\\Inno Setup 6\\ISCC.exe",
        "$env:ProgramFiles\\Inno Setup 5\\ISCC.exe",
        "$env:ProgramFiles(x86)\\Inno Setup 5\\ISCC.exe"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return $p }
    }

    # 3) Registry (Uninstall entries)
    $regPaths = @(
        "HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*",
        "HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*"
    )
    foreach ($reg in $regPaths) {
        $items = Get-ItemProperty -Path $reg -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -like "Inno Setup*" -and $_.InstallLocation }
        foreach ($item in $items) {
            $guess = Join-Path $item.InstallLocation "ISCC.exe"
            if (Test-Path $guess) { return $guess }
        }
    }

    return $null
}

$iscc = Find-Iscc
if (-not $iscc) {
    Write-Error "Inno Setup (ISCC.exe) not found."
    Write-Error "Install Inno Setup 6, or add ISCC.exe to PATH, then re-run."
    exit 1
}

& $iscc installer.iss
