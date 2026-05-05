$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$root = (Get-Location).Path
$dist = Join-Path $root "dist"
$appDir = Join-Path $dist "YouTube Subtitle Translator"
$updaterDir = Join-Path $dist "YouTube Subtitle Translator Updater"
$packageDir = Join-Path $dist "YouTube Subtitle Translator Package"
$stagingDir = Join-Path $dist "package-staging"
$zipPath = Join-Path $dist "YouTube Subtitle Translator Package.zip"

if (-not (Test-Path -LiteralPath (Join-Path $appDir "YouTube Subtitle Translator.exe"))) {
  throw "Built app not found. Run build_exe.ps1 first."
}

$distFull = [System.IO.Path]::GetFullPath($dist)
foreach ($path in @($packageDir, $stagingDir)) {
  $full = [System.IO.Path]::GetFullPath($path)
  if (-not $full.StartsWith($distFull, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to recreate package outside dist: $full"
  }
}

function Copy-PackageContent($targetDir) {
  Copy-Item -LiteralPath $appDir -Destination (Join-Path $targetDir "YouTube Subtitle Translator") -Recurse -Force
  if (Test-Path -LiteralPath (Join-Path $updaterDir "YouTube Subtitle Translator Updater.exe")) {
    Copy-Item -LiteralPath (Join-Path $updaterDir "YouTube Subtitle Translator Updater.exe") -Destination $targetDir -Force
  }
  Copy-Item -LiteralPath (Join-Path $root "chrome-extension") -Destination (Join-Path $targetDir "chrome-extension") -Recurse -Force
  Copy-Item -LiteralPath (Join-Path $root "register_yst_protocol.bat") -Destination $targetDir -Force
  Copy-Item -LiteralPath (Join-Path $root "register_yst_protocol.ps1") -Destination $targetDir -Force
  Copy-Item -LiteralPath (Join-Path $root "install-guide.html") -Destination $targetDir -Force
  Copy-Item -LiteralPath (Join-Path $root "install-guide.txt") -Destination $targetDir -Force
  Copy-Item -LiteralPath (Join-Path $root "update-guide.txt") -Destination $targetDir -Force
  Copy-Item -LiteralPath (Join-Path $root "install-assets") -Destination (Join-Path $targetDir "install-assets") -Recurse -Force
}

if (Test-Path -LiteralPath $stagingDir) {
  Remove-Item -LiteralPath $stagingDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $stagingDir | Out-Null
Copy-PackageContent $stagingDir

if (Test-Path -LiteralPath $zipPath) {
  Remove-Item -LiteralPath $zipPath -Force
}
Compress-Archive -Path (Join-Path $stagingDir "*") -DestinationPath $zipPath -Force

try {
  if (Test-Path -LiteralPath $packageDir) {
    Remove-Item -LiteralPath $packageDir -Recurse -Force
  }
  New-Item -ItemType Directory -Force -Path $packageDir | Out-Null
  Copy-PackageContent $packageDir
  Write-Host "Created package folder: $packageDir"
}
catch {
  Write-Warning "Package zip was created, but package folder could not be refreshed. Close the app and rerun if you need the folder refreshed. $($_.Exception.Message)"
}
finally {
  Remove-Item -LiteralPath $stagingDir -Recurse -Force
}

Write-Host "Created package zip: $zipPath"
