$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$root = (Get-Location).Path
$icon = Join-Path $root "build_assets\app_icon.ico"
$fonts = Join-Path $root "fonts"
$design = Join-Path $root "build_assets\design"
$config = Join-Path $root "config.json"
$src = Join-Path $root "src"
$entry = Join-Path $root "run_app.py"

python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "YouTube Subtitle Translator" `
  --icon $icon `
  --paths $src `
  --add-data "$fonts;fonts" `
  --add-data "$design;design" `
  --add-data "$config;." `
  $entry
