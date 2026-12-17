# Run in an approved Windows Python environment after installing requirements-build.txt.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -m PyInstaller --noconfirm --clean --windowed --onefile --name FocusPet --collect-submodules pywinauto run_focuspet.py
    if ($LASTEXITCODE -ne 0) { throw "FocusPet build failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
