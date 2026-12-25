<#
    One-time setup on Windows:

        powershell -ExecutionPolicy Bypass -File setup.ps1

    Makes a private Python environment (.venv), installs the packages, builds the website and
    checks the data files. Run it again at any time.

    -SkipCnn     leave out PyTorch (the land-cover image model is then off)
    -SkipTests   leave out the packages used only by the tests
#>
param([switch]$SkipCnn, [switch]$SkipTests)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $here '.venv\Scripts\python.exe'
$site = Join-Path $here 'web_app\frontend'

function Stop-Here($text) { Write-Host ''; Write-Host "  $text" -ForegroundColor Red; exit 1 }
function Show-Step($text) { Write-Host ''; Write-Host "  $text" -ForegroundColor Green }

if (-not (Test-Path $venv)) {
    Show-Step 'Making the Python environment (.venv)'
    # the tested package versions exist for Python 3.12 and 3.13 only
    $found = $null
    foreach ($c in @('py -3.13', 'py -3.12', 'python')) {
        cmd /c "$c -c ""import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))"" >nul 2>nul"
        if ($LASTEXITCODE -eq 0) { $found = $c; break }
    }
    if (-not $found) { Stop-Here 'Python 3.12 or 3.13 was not found. Install Python 3.13 from python.org and try again.' }
    $exe, $rest = @($found -split ' ')
    $rest = @($rest | Where-Object { $_ })
    & $exe @rest -m venv (Join-Path $here '.venv')
    if (-not (Test-Path $venv)) { Stop-Here 'The Python environment could not be made.' }
}
$files = @('requirements.txt')
if (-not $SkipCnn)   { $files += 'requirements-cnn.txt' }
if (-not $SkipTests) { $files += 'requirements-dev.txt' }
foreach ($f in $files) {
    Show-Step "Installing $f"
    & $venv -m pip install --disable-pip-version-check -q -r (Join-Path $here $f)
    if ($LASTEXITCODE) { Stop-Here "Installing $f failed. The reason is printed above." }
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Stop-Here 'Node.js was not found. Install the LTS version from nodejs.org (22 or newer) and try again.'
}
Show-Step 'Building the website'
Push-Location $site
try {
    & npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { Stop-Here 'npm ci failed. The reason is printed above.' }
    & npm.cmd run build
    if ($LASTEXITCODE) { Stop-Here 'The website build failed. The reason is printed above.' }
} finally { Pop-Location }

Show-Step 'Checking'
& $venv -X utf8 (Join-Path $here 'scripts\check_setup.py')
exit $LASTEXITCODE
