# What the removal of KT on Windows needs in more than one place.

# What a person has open that runs in the app's Python, whose folder ends with a backslash: a line each. Left out are
# the server, workers and the app's window, which end by themselves, and all that one of these or an open one started.
function Get-Open([string] $Python) {
    $app = Split-Path -Parent $Python.TrimEnd('\')
    $all = @{}
    Get-CimInstance Win32_Process | ForEach-Object { $all[[int] $_.ProcessId] = $_ }
    $ours = @($all.Values | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Python, 'OrdinalIgnoreCase') })
    $ended = @($all.Values | Where-Object { $_.ExecutablePath -eq (Join-Path $app 'kohakuterrarium.exe') })
    $ended += @($ours | Where-Object { $_.CommandLine -match '__run-server|\\leave_app\.py|\\(server-)?at-login\\keeper\.py' })
    $lines = foreach ($one in $ours) {
        if ($one.ProcessId -in $ended.ProcessId) { continue }
        $from, $seen = [int] $one.ParentProcessId, @([int] $one.ProcessId)
        while ($all[$from] -and $from -notin $seen -and $from -notin $ours.ProcessId -and $from -notin $ended.ProcessId) {
            $seen += $from
            $from = [int] $all[$from].ParentProcessId
        }
        if ($from -in $ours.ProcessId -or $from -in $ended.ProcessId) { continue }
        $words = if ($one.CommandLine -match '-m kohakuterrarium(?:\.launcher)?\s*(.*)$') { "kt $($Matches[1])".Trim() } else { $one.Name }
        if ($words.Length -gt 60) { $words = $words.Substring(0, 57) + '...' }
        "$words  (process $($one.ProcessId))"
    }
    $lines | Select-Object -First 6
}

# Removes files and folders of KT, also when a program that still runs holds some of their files.
# Those go to one folder inside Beside, which Windows deletes when this user signs in next;
# a KT installed before that is not touched. Returns that folder when there is one.
function Remove-All([string[]] $Paths, [string] $Beside) {
    foreach ($one in $Paths) {
        if (Test-Path -LiteralPath $one -PathType Container) { cmd /d /c rd /s /q "\\?\$one" 2>$null }
        else { Remove-Item -LiteralPath $one -Force -ErrorAction SilentlyContinue }
    }
    $left = @($Paths | Where-Object { Test-Path -LiteralPath $_ })
    if (-not $left) { return }
    $files = @(Get-ChildItem -LiteralPath $left -Recurse -File -Force)
    $name = "removed-$((New-Guid).Guid.Substring(0, 8))"
    $rest = Join-Path $Beside $name
    $null = New-Item -ItemType Directory -Force $rest
    # Windows lets a program in use be moved on its own disk, but not deleted.
    foreach ($file in $files) {
        Move-Item -LiteralPath $file.FullName (Join-Path $rest "$(New-Guid)-$($file.Name)") -ErrorAction SilentlyContinue
    }
    foreach ($one in $left) {
        if (Test-Path -LiteralPath $one -PathType Container) { cmd /d /c rd /s /q "\\?\$one" 2>$null }
    }
    $once = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
    if (-not (Test-Path $once)) { $null = New-Item $once }
    Set-ItemProperty $once "KohakuTerrarium $name" "cmd /d /c rd /s /q `"$rest`" & rd `"$Beside`" & rd `"$(Split-Path $Beside)`""
    $rest
}
