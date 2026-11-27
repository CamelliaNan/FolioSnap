# Package 素拓 (FolioSnap) into a standalone Windows .exe using PyInstaller
$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

Write-Host "[1/2] Installing build dependency (PyInstaller)..." -ForegroundColor Cyan
uv sync --extra build

Write-Host "[2/2] Building standalone Windows executable (FolioSnap.exe)..." -ForegroundColor Cyan
uv run pyinstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onefile `
    --name "FolioSnap" `
    --paths "src" `
    --exclude-module "PySide6.QtWebEngine" `
    --exclude-module "PySide6.QtWebEngineCore" `
    --exclude-module "PySide6.QtWebEngineWidgets" `
    --exclude-module "PySide6.Qt3DCore" `
    --exclude-module "PySide6.Qt3DRender" `
    --exclude-module "PySide6.QtMultimedia" `
    --exclude-module "PySide6.QtQuick" `
    --exclude-module "PySide6.QtQml" `
    run.py

Write-Host "Done! Executable generated at: $ProjectDir\dist\FolioSnap.exe" -ForegroundColor Green
