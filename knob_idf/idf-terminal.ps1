# Loads ESP-IDF into the current PowerShell window so idf.py works in it.
# Run it with a dot and a space in front:  . .\idf-terminal.ps1
$idf = if ($env:KNOB_IDF_PATH) { $env:KNOB_IDF_PATH } else { "$env:USERPROFILE\esp\v5.5.2\esp-idf" }
if (-not (Test-Path "$idf\export.ps1")) {
    Write-Host "ESP-IDF was not found at $idf. Set KNOB_IDF_PATH to its folder and try again."
    return
}
. "$idf\export.ps1"
