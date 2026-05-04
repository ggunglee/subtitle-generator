$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$root = (Get-Location).Path
$candidateExePaths = @(
  (Join-Path $root "YouTube Subtitle Translator\YouTube Subtitle Translator.exe"),
  (Join-Path $root "dist\YouTube Subtitle Translator\YouTube Subtitle Translator.exe"),
  (Join-Path $root "dist\YouTube Subtitle Translator Package\YouTube Subtitle Translator\YouTube Subtitle Translator.exe")
)

$exePath = $candidateExePaths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $exePath) {
  $searched = $candidateExePaths -join "`n"
  throw "exe file not found. Searched:`n$searched"
}
$exePath = (Resolve-Path -LiteralPath $exePath).Path

$protocolRoot = "HKCU:\Software\Classes\yst"
New-Item -Path $protocolRoot -Force | Out-Null
New-ItemProperty -Path $protocolRoot -Name "(default)" -Value "URL:YouTube Subtitle Translator" -PropertyType String -Force | Out-Null
New-ItemProperty -Path $protocolRoot -Name "URL Protocol" -Value "" -PropertyType String -Force | Out-Null

$commandKey = Join-Path $protocolRoot "shell\open\command"
New-Item -Path $commandKey -Force | Out-Null
New-ItemProperty -Path $commandKey -Name "(default)" -Value "`"$exePath`" `"%1`"" -PropertyType String -Force | Out-Null

Write-Host "yst:// protocol registered"
Write-Host $exePath
