$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$root = (Get-Location).Path
$icon = Join-Path $root "build_assets\app_icon.ico"
$entry = Join-Path $root "updater.py"
$packageZip = Join-Path $root "dist\YouTube Subtitle Translator Package.zip"

if (-not (Test-Path -LiteralPath $packageZip)) {
  throw "Package zip not found. Run build_exe.ps1 and package_release.ps1 first."
}

python -m PyInstaller `
  --noconfirm `
  --clean `
  --name "YouTube Subtitle Translator Updater" `
  --icon $icon `
  --add-data "$packageZip;." `
  $entry
