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
    $then = "cmd /d /c rd /s /q `"$rest`" & rd `"$Beside`""
    $above = Split-Path $Beside
    if ((Split-Path $above -Leaf) -like '*kohakuterrarium*') { $then += " & rd `"$above`"" }
    Set-ItemProperty $once "KohakuTerrarium $name" $then
    $rest
}
