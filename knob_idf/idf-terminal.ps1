# Loads ESP-IDF into the current PowerShell window so idf.py works in it.
# Run it with a dot and a space in front:  . .\idf-terminal.ps1
$idf = if ($env:KNOB_IDF_PATH) { $env:KNOB_IDF_PATH } else { "$env:USERPROFILE\esp\v5.5.2\esp-idf" }
if (-not (Test-Path "$idf\export.ps1")) {
    Write-Host "ESP-IDF was not found at $idf. Set KNOB_IDF_PATH to its folder and try again."
    return
}

# ESP-IDF expects a Python environment that matches whichever Python is first on PATH, even when
# it was installed with another version. Use the first installed environment that passes ESP-IDF's
# own requirements check instead.
$idfTools = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { "$env:USERPROFILE\.espressif" }
$oldPath = $env:IDF_PATH
$env:IDF_PATH = $idf
$idfPython = $null
foreach ($dir in Get-ChildItem "$idfTools\python_env" -Directory -Filter "idf5.5_py*_env" -ErrorAction SilentlyContinue) {
    $python = Join-Path $dir.FullName "Scripts\python.exe"
    if (-not (Test-Path $python)) { continue }
    $env:IDF_PYTHON_ENV_PATH = $dir.FullName
    & $python "$idf\tools\idf_tools.py" check-python-dependencies *> $null
    if ($LASTEXITCODE -eq 0) { $idfPython = $dir.FullName; break }
    Write-Host "Skipping $($dir.Name): out of date for this ESP-IDF version"
}
if (-not $idfPython) {
    $env:IDF_PYTHON_ENV_PATH = $null
    $env:IDF_PATH = $oldPath
    Write-Host "No up-to-date ESP-IDF 5.5 Python environment was found. Create one, then run this again:"
    Write-Host "  & `"$idf\install.ps1`" esp32c3"
    return
}
Write-Host "Using $idfPython"
. "$idf\export.ps1"
