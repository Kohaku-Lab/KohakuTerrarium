# What the Windows installer does around the files of the app; nsis-hooks.nsh runs it.
# KT_APP_PYTHON is the folder of the app's Python, with a backslash at its end.
param([string] $Action)
$python = $env:KT_APP_PYTHON

# Ends the workers and the server that a login started from the app's Python; their command lines go to KT_WORKERS_FILE.
function Stop-Workers {
    $keepers = @(Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -and $_.CommandLine -match '\\(server-)?at-login\\keeper\.py' -and
        $_.ExecutablePath.StartsWith($python, 'OrdinalIgnoreCase')
    })
    $keepers.CommandLine | Set-Content -Encoding Unicode -LiteralPath $env:KT_WORKERS_FILE
    foreach ($one in $keepers) { taskkill /PID $one.ProcessId /T /F }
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

# Removes what Python compiled in the app's folders, and the folders that are empty then.
function Remove-Compiled {
    $app = Split-Path -Parent $python.TrimEnd('\')
    foreach ($root in 'python', 'bootstrap' | ForEach-Object { Join-Path $app $_ }) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        Get-ChildItem -LiteralPath $root -Recurse -Force -Directory -Filter __pycache__ |
            ForEach-Object { Get-ChildItem -LiteralPath $_.FullName -Force -Filter *.pyc } | Remove-Item -Force
        $folders = @(Get-ChildItem -LiteralPath $root -Recurse -Force -Directory) + (Get-Item -LiteralPath $root)
        foreach ($one in $folders | Sort-Object { $_.FullName.Length } -Descending) {
            if (-not (Get-ChildItem -LiteralPath $one.FullName -Force)) { Remove-Item -LiteralPath $one.FullName -Force }
        }
    }
}

switch ($Action) {
    'before' { Stop-Workers }
    'removed' { Remove-Starts; Remove-Commands; Remove-Compiled }
}
