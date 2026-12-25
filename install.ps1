# Windows installer. Pass -Uninstall to remove.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$repoRaw = 'https://raw.githubusercontent.com/Fifth-Charmation-of-a-Name/Open-Close-steam-big-picture-with-controller/main'
$appDir = Join-Path $env:LOCALAPPDATA 'big-picture-controller'
$shortcut = Join-Path ([Environment]::GetFolderPath('Startup')) 'Big Picture Controller.lnk'
$files = 'app.py', 'backend_windows.py', 'icon/icon.ico'

function Stop-App {
    Get-CimInstance Win32_Process |
        Where-Object { ($_.CommandLine -like "*$appDir*app.py*") -or ($_.Name -eq 'Big_Picture_Launcher.exe') } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1
}

function Find-Python {
    $candidates = @('py', 'python') + @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
    foreach ($candidate in $candidates) {
        try {
            $path = & $candidate -c "import sys, venv; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $path) { return $path }
        } catch { }
    }
}

if ($Uninstall) {
    Stop-App
    Remove-Item $shortcut -Force -ErrorAction SilentlyContinue
    Remove-Item $appDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Uninstalled.'
    return
}

$python = Find-Python
if (-not $python) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Python 3 is required. Install it from https://www.python.org/downloads/ and run this again.'
    }
    Write-Host 'Installing Python...'
    winget install --id Python.Python.3.12 --exact --scope user --accept-package-agreements --accept-source-agreements
    $python = Find-Python
    if (-not $python) { throw 'Python was installed. Open a new terminal and run this again.' }
}

Stop-App
New-Item -ItemType Directory -Force (Join-Path $appDir 'icon') | Out-Null
foreach ($file in $files) {
    $target = Join-Path $appDir $file
    if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot $file))) {
        Copy-Item (Join-Path $PSScriptRoot $file) $target -Force
    } else {
        Invoke-WebRequest "$repoRaw/$file" -OutFile $target -UseBasicParsing
    }
}

Write-Host 'Setting up Python environment...'
$venv = Join-Path $appDir 'venv'
& $python -m venv --clear $venv
if ($LASTEXITCODE -ne 0) { throw 'Could not create a virtualenv.' }
& "$venv\Scripts\python.exe" -m pip install --quiet pystray pillow pygetwindow
if ($LASTEXITCODE -ne 0) { throw 'Could not install Python packages.' }

$link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
$link.TargetPath = "$venv\Scripts\pythonw.exe"
$link.Arguments = "`"$appDir\app.py`""
$link.WorkingDirectory = $appDir
$link.Save()
Start-Process $shortcut

Write-Host 'Installed and running. It starts automatically when you log in.'
