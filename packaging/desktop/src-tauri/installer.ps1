# What the Windows installer does around the files of the app; nsis-hooks.nsh runs it.
# KT_APP_PYTHON is the folder of the app's Python, with a backslash at its end.
param([string] $Action)
$python = $env:KT_APP_PYTHON
$app = if ($python) { Split-Path -Parent $python.TrimEnd('\') }

. ([scriptblock]::Create([IO.File]::ReadAllText($env:KT_REMOVAL)))

# Writes LINES to KT_NOTE_FILE, where the uninstaller reads them.
function Write-Note([string[]] $Lines) {
    $Lines -join "`r`n" | Set-Content -NoNewline -Encoding Unicode -LiteralPath $env:KT_NOTE_FILE
}

# The programs of the app's Python that a person has open, each with whether another of them started it. Left out are
# the server, workers and the app's window, which setup or the uninstaller ends itself, and all that one of these started.
function Find-Open {
    $all = @{}
    Get-CimInstance Win32_Process | ForEach-Object { $all[[int] $_.ProcessId] = $_ }
    $ours = @($all.Values | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($python, 'OrdinalIgnoreCase') })
    $ended = @($all.Values | Where-Object { $_.ExecutablePath -eq (Join-Path $app 'kohakuterrarium.exe') })
    $ended += @($ours | Where-Object { $_.CommandLine -match '__run-server|\\(server-)?at-login\\keeper\.py' })
    foreach ($one in $ours) {
        $line, $from = @([int] $one.ProcessId), [int] $one.ParentProcessId
        while ($all[$from] -and $from -notin $line) {
            $line += $from
            $from = [int] $all[$from].ParentProcessId
        }
        if ($line | Where-Object { $_ -in $ended.ProcessId }) { continue }
        $inner = [bool] ($line | Select-Object -Skip 1 | Where-Object { $_ -in $ours.ProcessId })
        [pscustomobject] @{ Process = $one; Inner = $inner }
    }
}

# What a person has open, a line each. ForAll leaves out what was typed after the command: a key or the words of
# a prompt can stand there, and every account of the computer reads the log.
function Get-Open($Found = (Find-Open), [switch] $ForAll) {
    $lines = foreach ($one in ($Found | Where-Object { -not $_.Inner }).Process) {
        $words = if ($one.CommandLine -match '-m kohakuterrarium(?:\.launcher)?\s*(.*)$') { "kt $($Matches[1])".Trim() } else { $one.Name }
        if ($ForAll -and $words -cmatch '^kt\b') { $words = if ($words -cmatch '^kt [a-z][a-z-]*(?= |$)') { $Matches[0] } else { 'kt' } }
        if ($words.Length -gt 60) { $words = $words.Substring(0, 57) + '...' }
        "$words  (PID $($one.ProcessId))"
    }
    $lines | Select-Object -First 6
}

# Ends what a person has open, as Windows does for a silent .msi, and names it.
function Stop-Open {
    $found = @(Find-Open)
    if (-not $found) { return }
    'KohakuTerrarium was still open and was closed for the installation:'
    Get-Open $found -ForAll
    $found.Process | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
}

# What a login started from the app's Python: each keeps a worker or the server running.
function Get-Keepers {
    Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -and $_.CommandLine -match '\\(server-)?at-login\\keeper\.py' -and
        $_.ExecutablePath.StartsWith($python, 'OrdinalIgnoreCase')
    }
}

# Ends the workers that a login started from the app's Python. Their command lines go to KT_WORKERS_FILE, with that of
# the server of a login, which Stop-Server ends.
function Stop-Workers {
    $keepers = @(Get-Keepers)
    $keepers.CommandLine | Add-Content -Encoding Unicode -LiteralPath $env:KT_WORKERS_FILE
    $workers = @($keepers | Where-Object { $_.CommandLine -match '\\at-login\\' })
    $asked = @($workers | Where-Object { Test-Asked $_.CommandLine })
    if ($asked) { Wait-Process -Id $asked.ProcessId -Timeout 20 -ErrorAction SilentlyContinue }
    foreach ($one in $workers) {
        if (Get-Process -Id $one.ProcessId -ErrorAction SilentlyContinue) { taskkill /PID $one.ProcessId /T /F }
    }
}

# Asks the worker of a keeper with this command line to save its sessions and end; false when it cannot be asked, as
# that of a KT 2.
function Test-Asked([string] $Line) {
    if ($Line -notmatch '(?:"([^"\s][^"]*)|(\S+))\\keeper\.py') { return $false }
    $file = Join-Path "$($Matches[1])$($Matches[2])" 'stop-event'
    (Test-Path -LiteralPath $file) -and (Test-Told ([IO.File]::ReadAllText($file)))
}

# Sets the event NAME, with which a process of KT is asked to end; false when nobody has it.
function Test-Told([string] $Name) {
    try {
        $stop = [Threading.EventWaitHandle]::OpenExisting($Name)
        $stop.Set()
        $stop.Close()
    } catch { $false }
}

# Asks the app's window to save its sessions and end. Windows ends one that cannot be asked, as that of a KT 2, and with
# it the Python that saves, for an .msi names both to it.
function Stop-App {
    $open = @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq (Join-Path $app 'kohakuterrarium.exe') })
    $asked = @($open | Where-Object { Test-Told "Local\KohakuTerrarium-app-stop-$($_.ProcessId)" })
    if ($asked) { Wait-Process -Id $asked.ProcessId -Timeout 30 -ErrorAction SilentlyContinue }
}

function Test-System {
    [Security.Principal.WindowsIdentity]::GetCurrent().IsSystem
}

# Starts again what Stop-Workers wrote down.
function Start-Workers {
    if (-not (Test-Path -LiteralPath $env:KT_WORKERS_FILE)) { return }
    Get-Content -Encoding Unicode -LiteralPath $env:KT_WORKERS_FILE | Where-Object { $_ } | ForEach-Object {
        Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $_ } | Out-Null
    }
}

# Has KT remove what it downloaded and what it added to this computer; sessions and settings stay.
# With WORDS it runs that kt command instead.
function Invoke-SelfUninstall([string[]] $Words) {
    & "$($python)python.exe" -I (Join-Path $app 'bootstrap\kohakuterrarium\launcher\leave_app.py') @Words
}

# The servers of `kt serve start` that run from an installed app, each with the file that describes it.
# Not one that a command started for itself, and that of a login only with OfLogin.
function Get-Servers([switch] $OfLogin) {
    $all = @{}
    Get-CimInstance Win32_Process | ForEach-Object { $all[[int] $_.ProcessId] = $_ }
    foreach ($one in $all.Values) {
        if (-not $one.ExecutablePath -or $one.CommandLine -notmatch '__run-server .*--state-path (?:"([^"]+)"|(\S+))') { continue }
        $file = "$($Matches[1])$($Matches[2])"
        if ($one.CommandLine -match ' --idle-exit ') { continue }
        if (-not $OfLogin -and $all[[int] $one.ParentProcessId].CommandLine -match '__serve-at-login') { continue }
        $folder = Split-Path -Parent (Split-Path -Parent $one.ExecutablePath)
        if (-not (Test-Path -LiteralPath (Join-Path $folder 'kohakuterrarium.exe'))) { continue }
        [pscustomobject] @{ File = $file; Program = $one.ExecutablePath; Id = $one.ProcessId }
    }
}

# Keeps in KT_SERVERS_FILE how the servers that run were started; a stop takes their own files away.
function Save-Servers {
    foreach ($one in Get-Servers) {
        if (-not (Test-Path -LiteralPath $one.File)) { continue }
        $kept = @{ File = $one.File; State = [IO.File]::ReadAllText($one.File) } | ConvertTo-Json -Compress
        Add-Content -Encoding Unicode -LiteralPath $env:KT_SERVERS_FILE $kept
    }
}

# The folder with the settings of KT.
function Get-Settings {
    if ($env:KT_CONFIG_DIR) { $env:KT_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.kohakuterrarium' }
}

# Runs kt with WORDS for the server that FILE and STATE describe, where the command that started it ran.
# Setup does not wait longer than three minutes for it.
function Invoke-ForServer([string] $File, $State, [string[]] $Words) {
    $run = Split-Path -Parent $File
    $settings = if ($State.given.home_dir) { Split-Path -Parent $run } elseif ($State.home) { $State.home } else { Get-Settings }
    $before = $env:KT_CONFIG_DIR, $env:KT_SERVER_RUN_DIR, $env:KT_START_IN
    if ($settings -ne (Join-Path $env:USERPROFILE '.kohakuterrarium')) { $env:KT_CONFIG_DIR = $settings } else { $env:KT_CONFIG_DIR = $null }
    $env:KT_SERVER_RUN_DIR = if ($run -ne (Join-Path $settings 'run')) { $run }
    $env:KT_START_IN = if ($State.cwd -and (Test-Path -LiteralPath $State.cwd)) { $State.cwd }
    $order = "-I `"$(Join-Path $app 'bootstrap\kohakuterrarium\launcher\leave_app.py')`" $Words"
    $kt = Start-Process -FilePath "$($python)python.exe" -ArgumentList $order -NoNewWindow -PassThru
    if (-not $kt.WaitForExit(180000)) { taskkill /PID $kt.Id /T /F }
    $env:KT_CONFIG_DIR, $env:KT_SERVER_RUN_DIR, $env:KT_START_IN = $before
}

# Ends the servers that run from the app's Python and hold its files. KT ends them itself, with everything saved, and the
# keeper of a login ends with its server; one that is still there, as that of a KT 2, is ended as the workers are.
function Stop-Server {
    $servers = { Get-Servers -OfLogin | Where-Object { $_.Program.StartsWith($python, 'OrdinalIgnoreCase') } }
    foreach ($one in & $servers) {
        $state = if (Test-Path -LiteralPath $one.File) { [IO.File]::ReadAllText($one.File) | ConvertFrom-Json }
        Invoke-ForServer $one.File $state 'serve', 'stop'
    }
    Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -and $_.CommandLine -match '__run-server' -and
        $_.ExecutablePath.StartsWith($python, 'OrdinalIgnoreCase')
    } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }
    Get-Keepers | Where-Object { $_.CommandLine -match '\\server-at-login\\' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }
}

# The options of `kt serve start` that STATE was started with. KT 2 wrote down only where its server listened.
function Get-Options($State) {
    $given = if ($State.home) { $State.given } else { $State | Select-Object host, port, log_level, dev }
    foreach ($one in @($given.PSObject.Properties | Where-Object { $null -ne $_.Value -and $_.Value -isnot [bool] -or $_.Value })) {
        "--$($one.Name -replace '_', '-')"
        if ($one.Value -isnot [bool]) { "`"$("$($one.Value)".TrimEnd('\'))`"" }
    }
}

# Starts the servers of KT_SERVERS_FILE again as they were started, and names those that do not run then, in the
# words of KT_SERVER_STAYS where setup gives them.
# The release that starts them can be another KT than the one that wrote the file, also a KT 2.
function Start-Servers {
    if (-not (Test-Path -LiteralPath $env:KT_SERVERS_FILE)) { return }
    $kept = @{}
    Get-Content -Encoding Unicode -LiteralPath $env:KT_SERVERS_FILE | ForEach-Object { $one = $_ | ConvertFrom-Json; $kept[$one.File] = $one.State }
    foreach ($file in $kept.Keys) {
        $running = @(Get-Servers)
        if ($file -in $running.File) { continue }
        $state = $kept[$file] | ConvertFrom-Json
        Invoke-ForServer $file $state (@('serve', 'start') + @(Get-Options $state)) | Out-Null
        if (Get-Servers | Where-Object { $_.Id -notin $running.Id }) { continue }
        $port = if ($state.port -and $state.port -ne 8001) { " --port $($state.port)" }
        $folder = if ($state.given.home_dir) { " --home-dir `"$($state.given.home_dir)`"" }
        $said = if ($env:KT_SERVER_STAYS) { $env:KT_SERVER_STAYS } else { 'The KT server at {0} did not start again. To start it: {1}' }
        $said -f $state.url, "kt serve start$port$folder"
    }
}

# Puts the note into the Application log of Windows, where an .msi writes what it did.
function Write-Log {
    $text = [IO.File]::ReadAllText($env:KT_NOTE_FILE)
    if ($text) { [Diagnostics.EventLog]::WriteEntry('Application', "KohakuTerrarium setup: $text", 'Warning', 1) }
}

# Has the start of the app at login name this app when the one it named is gone.
function Update-AppStart {
    $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $line = [string] (Get-ItemProperty -LiteralPath $run -ErrorAction SilentlyContinue).KohakuTerrarium
    if ($line -notmatch '^"?(.+?\\kohakuterrarium\.exe)"?(.*)$' -or (Test-Path -LiteralPath $Matches[1])) { return }
    Set-ItemProperty -LiteralPath $run -Name KohakuTerrarium "$(Join-Path $app 'kohakuterrarium.exe')$($Matches[2])"
}

# Has Explorer read the icons again: it keeps that of a path, also for shortcuts, until it is told SHCNE_ASSOCCHANGED
# by a program of 64 bits. setup.exe and what it runs have 32.
function Show-NewIcons {
    if (-not [Environment]::Is64BitProcess) {
        & "$env:SystemRoot\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command '& ([scriptblock]::Create([IO.File]::ReadAllText($env:KT_INSTALLER))) show-icons'
        return
    }
    $shell = Add-Type -PassThru -Name Shell -Namespace Kt -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int what, uint flags, IntPtr first, IntPtr second);'
    $shell::SHChangeNotify(0x08000000, 0x1000, [IntPtr]::Zero, [IntPtr]::Zero)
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
function Remove-Programs {
    Remove-All ('python', 'bootstrap' | ForEach-Object { Join-Path $app $_ }) $app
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
    [IO.Path]::GetFullPath((Join-Path (Get-Settings) 'runtime'))
}

# Removes the releases the app unpacked, unless the commands of the one-line installer run from there.
# What a running KT of another installation keeps beside them stays.
function Remove-Releases {
    $runtime = Get-Runtime
    if (-not (Test-Path -LiteralPath $runtime) -or (Test-Path -LiteralPath (Join-Path $runtime 'terminal'))) { return }
    Remove-All ('versions', 'manifest-cache', 'active' | ForEach-Object { Join-Path $runtime $_ }) $runtime
    if (-not (Get-ChildItem -LiteralPath $runtime -Force)) { Remove-Item -LiteralPath $runtime -Force }
}

switch ($Action) {
    'open' { Write-Note (Get-Open) }
    'before' { Stop-Workers }
    'leave' { Stop-Server; Invoke-SelfUninstall }
    'save-servers' { Save-Servers }
    'before-install' { Save-Servers; Stop-Workers; Stop-Server; Remove-OtherPython }
    'close-open' { Write-Note (Stop-Open) }
    'after-install' { Update-AppStart; Show-NewIcons }
    'show-icons' { Show-NewIcons }
    'start-servers' { Write-Note (Start-Servers) }
    'log' { Write-Log }
    'end-server' { Stop-Server }
    # The servers are those of people, whom the system account is not.
    'before-msi' { if (-not (Test-System)) { Save-Servers; Stop-App; Stop-Workers; Stop-Server } }
    'after-msi' { Show-NewIcons; Start-Workers; Write-Note (Start-Servers); Write-Log }
    'replaced' { Remove-KnownFolder; Remove-FileTypes }
    'removed' {
        Remove-Starts; Remove-Commands; Remove-KnownFolder; Remove-FileTypes
        Write-Note @(Remove-Programs; Remove-Releases)
    }
}
