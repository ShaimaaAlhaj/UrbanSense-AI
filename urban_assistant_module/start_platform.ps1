<#
    UrbanSense-AI: starts the whole platform with one command.

        powershell -ExecutionPolicy Bypass -File start_platform.ps1

    One server on http://localhost:8715 serves the site, the assistant and the backend.

    Detailed aerial imagery needs an ArcGIS key and is optional. The key is typed into a hidden
    prompt and handed only to the server process. It is not written to a file, not shown, not put
    on a command line, and not kept in this window. When the server stops, it is gone.

    -NoKey       do not ask for a key (Sentinel-2 imagery still works)
    -NoBrowser   do not open the browser
#>
param([switch]$NoKey, [switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$app   = Join-Path $here 'assistant'
$port  = 8715
$url   = "http://localhost:$port"
$build = Join-Path $here 'web_app\frontend\dist'
$venv  = Join-Path $here '.venv\Scripts\python.exe'

function Write-Problem($text) { Write-Host ''; Write-Host "  $text" -ForegroundColor Red }

Write-Host ''
Write-Host '  UrbanSense-AI' -ForegroundColor Green
Write-Host '  -------------'

# ---- things that must exist -------------------------------------------------------------
if (-not (Test-Path $venv)) {
    Write-Problem 'The project is not set up yet. Run this once:'
    Write-Host '    powershell -ExecutionPolicy Bypass -File setup.ps1'
    exit 1
}
if (-not (Test-Path (Join-Path $app 'api.py'))) {
    Write-Problem "assistant\api.py was not found next to this script ($here)."
    exit 1
}
if (-not (Test-Path (Join-Path $build 'index.html'))) {
    Write-Problem 'The website has not been built yet. Build it once with:'
    Write-Host '    npm --prefix web_app/frontend run build'
    exit 1
}

# ---- the port: stop only an earlier copy of THIS server, never another program ------------
$owners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($id in $owners) {
    $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
    if ($p -and $p.Name -like 'py*' -and $p.CommandLine -match '(^|[\s"\\/])api\.py("|\s|$)') {
        Write-Host "  An earlier copy is running (process $id). Stopping it."
        Stop-Process -Id $id -Force -Confirm:$false
    } else {
        $name = if ($p) { $p.Name } else { 'unknown' }
        Write-Problem "Port $port is used by another program: $name (process $id). Close it and try again."
        exit 1
    }
}
if ($owners.Count) {
    for ($i = 0; $i -lt 20; $i++) {
        if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 250
    }
}

# ---- the optional key ---------------------------------------------------------------------
$start = New-Object Diagnostics.ProcessStartInfo
$start.FileName         = $venv
$start.Arguments        = '-X utf8 api.py'
$start.WorkingDirectory = $app
$start.UseShellExecute  = $false
$start.EnvironmentVariables['URBAN_ASSISTANT_PORT']         = "$port"
$start.EnvironmentVariables['URBANSENSE_PLATFORM_DIR']      = $build
$start.EnvironmentVariables['URBANSENSE_IMAGERY_PROVIDER']  = 'none'
$start.EnvironmentVariables.Remove('URBANSENSE_IMAGERY_KEY')

if (-not $NoKey) {
    Write-Host ''
    Write-Host '  ArcGIS key for detailed aerial imagery (optional).' -ForegroundColor Yellow
    Write-Host '  Nothing appears while you type or paste. Press Enter to continue without it.'
    $secure = Read-Host -Prompt '  Key' -AsSecureString
    if ($secure.Length -gt 0 -and $secure.Length -lt 20) {
        Write-Host '  That is too short to be a key, so it was ignored.' -ForegroundColor Yellow
    } elseif ($secure.Length -gt 0) {
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try {
            $start.EnvironmentVariables['URBANSENSE_IMAGERY_KEY'] =
                [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim()
            $start.EnvironmentVariables['URBANSENSE_IMAGERY_PROVIDER'] = 'esri_world_imagery'
        } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
        Write-Host '  Key received. Detailed imagery is on for this run.' -ForegroundColor Green
    }
    $secure.Dispose()
}

# ---- run until Ctrl+C ----------------------------------------------------------------------
Write-Host ''
Write-Host '  Starting. This takes 10 to 40 seconds.'
$server = $null
try {
    $server = [Diagnostics.Process]::Start($start)
    $start.EnvironmentVariables.Remove('URBANSENSE_IMAGERY_KEY')
    $ready = $false
    for ($i = 0; $i -lt 180 -and -not $server.HasExited; $i++) {
        try {
            $r = Invoke-WebRequest "$url/platform/" -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) {
        if ($server.HasExited) {
            Write-Problem "The server stopped while starting (exit code $($server.ExitCode)). The reason is printed above."
        } else {
            Write-Problem 'The server did not answer within 3 minutes. It will be stopped.'
        }
        exit 1
    }
    Write-Host ''
    Write-Host "  Ready: $url/platform/#assistant" -ForegroundColor Green
    Write-Host '  Keep this window open. Press Ctrl+C to stop.'
    if (-not $NoBrowser) { Start-Process "$url/platform/#assistant" }
    while (-not $server.WaitForExit(500)) { }
} finally {
    # a virtual environment's python starts a child process, so the whole tree is stopped
    if ($server -and -not $server.HasExited) { & taskkill.exe /PID $server.Id /T /F *> $null }
    Write-Host ''
    Write-Host '  Stopped. The key, if one was given, is gone.' -ForegroundColor DarkGray
}
