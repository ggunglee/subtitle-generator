$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$root = (Get-Location).Path
$dist = Join-Path $root "dist"
$appDir = Join-Path $dist "YouTube Subtitle Translator"
$packageDir = Join-Path $dist "YouTube Subtitle Translator Package"
$zipPath = Join-Path $dist "YouTube Subtitle Translator Package.zip"

if (-not (Test-Path -LiteralPath (Join-Path $appDir "YouTube Subtitle Translator.exe"))) {
  throw "Built app not found. Run build_exe.ps1 first."
}

$distFull = [System.IO.Path]::GetFullPath($dist)
$packageFull = [System.IO.Path]::GetFullPath($packageDir)
if (-not $packageFull.StartsWith($distFull, [System.StringComparison]::OrdinalIgnoreCase)) {
  throw "Refusing to recreate package outside dist: $packageFull"
}

if (Test-Path -LiteralPath $packageDir) {
  Remove-Item -LiteralPath $packageDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $packageDir | Out-Null

Copy-Item -LiteralPath $appDir -Destination (Join-Path $packageDir "YouTube Subtitle Translator") -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root "chrome-extension") -Destination (Join-Path $packageDir "chrome-extension") -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root "register_yst_protocol.bat") -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $root "register_yst_protocol.ps1") -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $root "install-guide.html") -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $root "install-guide.txt") -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $root "install-assets") -Destination (Join-Path $packageDir "install-assets") -Recurse -Force

if (Test-Path -LiteralPath $zipPath) {
  Remove-Item -LiteralPath $zipPath -Force
}
Compress-Archive -Path (Join-Path $packageDir "*") -DestinationPath $zipPath -Force

Write-Host "Created package folder: $packageDir"
Write-Host "Created package zip: $zipPath"
