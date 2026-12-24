# What the Windows installer does around the files of the app; nsis-hooks.nsh runs it.
# KT_APP_PYTHON is the folder of the app's Python, with a backslash at its end.
param([string] $Action)
$python = $env:KT_APP_PYTHON
$app = if ($python) { Split-Path -Parent $python.TrimEnd('\') }

# Ends the workers and the server that a login started from the app's Python; their command lines go to KT_WORKERS_FILE.
function Stop-Workers {
    $keepers = @(Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -and $_.CommandLine -match '\\(server-)?at-login\\keeper\.py' -and
        $_.ExecutablePath.StartsWith($python, 'OrdinalIgnoreCase')
    })
    $keepers.CommandLine | Set-Content -Encoding Unicode -LiteralPath $env:KT_WORKERS_FILE
    foreach ($one in $keepers) { taskkill /PID $one.ProcessId /T /F }
}

# Has KT remove what it downloaded and what it added to this computer; sessions and settings stay.
function Invoke-SelfUninstall {
    if (-not (Test-Path -LiteralPath (Join-Path (Get-Runtime) 'active'))) { return }
    $env:PYTHONPATH = $env:KT_BOOTSTRAP_DIR = Join-Path $app 'bootstrap'
    $env:PYTHONNOUSERSITE = $env:KT_LAUNCHER_TERMINAL = '1'
    $env:KT_PYTHON = "$($python)python.exe"
    & $env:KT_PYTHON -m kohakuterrarium.launcher self-uninstall --yes
}

# Removes the app's Python and launcher when the Python to be installed (KT_NEW_PYTHON) is another version, so that their files do not mix.
# The libraries of packages in it are for the old one; KT installs them again.
function Remove-OtherPython {
    $new = ([IO.File]::ReadAllText($env:KT_NEW_PYTHON) | ConvertFrom-Json).python -split '\.'
    $old = @(Get-ChildItem -Path "$($python)python3?*.dll" -ErrorAction SilentlyContinue)
    if (-not $old -or ($old.Count -eq 1 -and $old[0].BaseName -eq "python$($new[0])$($new[1])")) { return }
    Remove-Programs
}

# Removes the app's Python and its launcher, with the libraries of packages and what Python compiled in them.
# Unlike Remove-Item of Windows PowerShell, rd neither follows links nor stops at long paths.
function Remove-Programs {
    foreach ($one in 'python', 'bootstrap' | ForEach-Object { Join-Path $app $_ }) {
        if (Test-Path -LiteralPath $one) { cmd /d /c rd /s /q "\\?\$one" }
    }
}

function Remove-EmptyKey($path) {
    $key = Get-Item -LiteralPath "HKCU:\$path" -ErrorAction SilentlyContinue
    if ($key -and $key.ValueCount + $key.SubKeyCount -eq 0) { Remove-Item -LiteralPath "HKCU:\$path" }
}

# Removes where setup.exe installed the app, else a later .msi takes that folder. The .msi has values of its own in this key.
function Remove-KnownFolder {
    $path = 'Software\kohaku\KohakuTerrarium'
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($path, $true)
    if (-not $key) { return }
    if ([string] $key.GetValue('') -eq $app) { '', 'Installer Language' | ForEach-Object { $key.DeleteValue($_, $false) } }
    $key.Close()
    $path, (Split-Path -Parent $path) | ForEach-Object { Remove-EmptyKey $_ }
}

# Removes the file types of sessions that name the app. The backup that Tauri puts back can be the app's own type.
function Remove-FileTypes {
    $type = 'KohakuTerrarium session'
    foreach ($path in '.kohakutr', '.kohakutr-v4' | ForEach-Object { "Software\Classes\$_" }) {
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($path, $true)
        if (-not $key) { continue }
        $key.DeleteValue("${type}_backup", $false)
        if ([string] $key.GetValue('') -in '', $type) { $key.DeleteValue('', $false) }
        $key.Close()
        Remove-EmptyKey $path
    }
}

# Removes the starts at login of workers and the server that name the app's Python.
function Remove-Starts {
    $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $approved = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'
    $key = Get-Item -LiteralPath $run
    foreach ($name in $key.GetValueNames()) {
        if ($name -notmatch '^com\.kohaku\.terrarium\.(worker|server)\.') { continue }
        if (-not ([string] $key.GetValue($name)).StartsWith("`"$python", 'OrdinalIgnoreCase')) { continue }
        Remove-ItemProperty -LiteralPath $run -Name $name
        Remove-ItemProperty -LiteralPath $approved -Name $name -ErrorAction SilentlyContinue
    }
    Remove-ItemProperty -LiteralPath $approved -Name 'KohakuTerrarium' -ErrorAction SilentlyContinue
}

# Removes the kt commands that run the app's Python, and their folder from PATH once it is empty.
function Remove-Commands {
    $folder = Join-Path $env:LOCALAPPDATA 'KohakuTerrarium\bin'
    if (-not (Test-Path -LiteralPath $folder)) { return }
    foreach ($file in Get-ChildItem -LiteralPath $folder -Filter *.cmd) {
        if ([IO.File]::ReadAllText($file.FullName).Contains("`"$($python)python.exe`"")) { Remove-Item -LiteralPath $file.FullName }
    }
    if (Get-ChildItem -LiteralPath $folder) { return }
    Remove-Item -LiteralPath $folder
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
    $path = [string] $key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    $kept = @($path -split ';' | Where-Object { $_ -and $_.TrimEnd('\') -ne $folder }) -join ';'
    if ($kept -ne $path) { $key.SetValue('Path', $kept, $key.GetValueKind('Path')) }
}

function Get-Runtime {
    $settings = if ($env:KT_CONFIG_DIR) { $env:KT_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.kohakuterrarium' }
    [IO.Path]::GetFullPath((Join-Path $settings 'runtime'))
}

# Removes the releases the app unpacked, unless the commands of the one-line installer run from there.
# What a running KT of another installation keeps beside them stays.
function Remove-Releases {
    $runtime = Get-Runtime
    if (-not (Test-Path -LiteralPath $runtime) -or (Test-Path -LiteralPath (Join-Path $runtime 'terminal'))) { return }
    foreach ($name in 'versions', 'manifest-cache') {
        $one = Join-Path $runtime $name
        if (Test-Path -LiteralPath $one) { cmd /d /c rd /s /q "\\?\$one" }
    }
    Remove-Item -LiteralPath (Join-Path $runtime 'active') -Force -ErrorAction SilentlyContinue
    if (-not (Get-ChildItem -LiteralPath $runtime -Force)) { Remove-Item -LiteralPath $runtime -Force }
}

switch ($Action) {
    'before' { Stop-Workers }
    'leave' { Invoke-SelfUninstall }
    'before-install' { Stop-Workers; Remove-OtherPython }
    'removed' { Remove-Starts; Remove-Commands; Remove-Programs; Remove-Releases; Remove-KnownFolder; Remove-FileTypes }
}
