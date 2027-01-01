# KohakuTerrarium installer for Windows PowerShell.
#
#   irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
#
# Installs, for this user only (no admin rights):
#   %USERPROFILE%\.kohakuterrarium\runtime\terminal\   a Python of its own and the launcher,
#                                                      each version in its own folder
#   %USERPROFILE%\.kohakuterrarium\runtime\versions\   the release, shared with the desktop app
#   %LOCALAPPDATA%\KohakuTerrarium\bin\                kt, kt-ui, kt-cli, kt-tui, kt-link (put on PATH)
#
# Options as environment variables (irm | iex takes no arguments):
#   KT_CHANNEL        stable (default), beta or nightly
#   KT_INSTALL_BASE   where kt-runtime-win-x64.zip lives (default: the channel's release)
#   KT_FEED_URL       a custom release feed (a URL holding <channel>.json)
#   KT_CONFIG_DIR     another home than %USERPROFILE%\.kohakuterrarium
#   KT_NO_MODIFY_PATH set to leave the user PATH alone
#   KT_NO_SETUP       set to not open `kt setup` at the end, which connects a model
#   KT_DOWNLOAD_SOURCES  china: mirrors in mainland China first; without it they are taken
#                     when GitHub does not answer or crawls
#   HTTPS_PROXY       a proxy, where Windows has none set or it wants a name and a password
# Update later with `kt self-update`; remove with `kt self-uninstall`.

function Install-KohakuTerrarium {
    # in the function: `irm | iex` runs in the caller's session, which keeps its own settings
    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is far slower with its bar

    $repo = "Kohaku-Lab/KohakuTerrarium"
    $channel = if ($env:KT_CHANNEL) { $env:KT_CHANNEL } else { "stable" }
    if ($channel -notin @("stable", "beta", "nightly")) {
        throw "KT_CHANNEL must be stable, beta or nightly (got '$channel')"
    }
    # where else to look: nowhere beside a base of the user's own
    $mirrors = if ($env:KT_INSTALL_BASE -or "$env:KT_DOWNLOAD_SOURCES" -match "\bofficial\b") { "" }
        elseif ("$env:KT_DOWNLOAD_SOURCES" -match "\bchina\b") { "first" } else { "later" }
    $base = if ($env:KT_INSTALL_BASE) { $env:KT_INSTALL_BASE.TrimEnd("/") } else {
        "https://github.com/$repo/releases/download/manifests-$channel"
    }

    $arch = $env:PROCESSOR_ARCHITECTURE
    if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
    if ($arch -ne "AMD64") {
        throw "KohakuTerrarium ships for 64-bit x86 Windows only (this is $arch)."
    }
    $platform = "win-x64"
    # KT's own site hands on what is small, and the Python is at a mirror as well.
    $KtSite = "https://terrarium.kohaku-lab.org/get/releases"
    $KtWait = 10  # seconds for an answer where another place can be asked; the last one gets more
    $KtRecord = "archive.sha256"  # in the runtime: the checksum of the archive it came from

    # `kt self-uninstall` has ended, but not yet freed the places of the KT before
    $removing = Join-Path $env:LOCALAPPDATA "KohakuTerrarium\removing"
    $until = (Get-Date).AddSeconds($KtWait)
    while ((Test-Path $removing) -and (Get-Date) -lt $until) { Start-Sleep -Milliseconds 200 }

    $home_dir = if ($env:KT_CONFIG_DIR) { $env:KT_CONFIG_DIR } else {
        Join-Path $env:USERPROFILE ".kohakuterrarium"
    }
    $runtime = Join-Path $home_dir "runtime"
    $terminal = Join-Path $runtime "terminal"
    $name = "kt-runtime-$platform.zip"
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null

    # downloaded and unpacked beside the runtimes (same drive), moved there once complete
    $staging = Join-Path $runtime "terminal.new"
    if (Test-Path $staging) { Remove-Item -Recurse -Force $staging }
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        $places = @("$base/$name.sha256", "$KtSite/$channel/$name.sha256")
        if (-not $mirrors) { $places = @($places[0]) } elseif ($mirrors -eq "first") { $places = @($places[1], $places[0]) }
        $sums = (Get-KtFirst $places).Content
        if ($sums -is [byte[]]) { $sums = [System.Text.Encoding]::UTF8.GetString($sums) }
        $wanted = ($sums.Trim() -split "\s+")[0].ToLower()
        New-Item -ItemType Directory -Force -Path $terminal | Out-Null
        $own = Get-ChildItem $terminal -Directory | ForEach-Object { $_.FullName } |
            Where-Object { Test-KtRuntime $_ $wanted } | Select-Object -First 1
        if (-not $own) {
            Write-Host "KohakuTerrarium ($channel, $platform)"
            $fresh = Join-Path $staging "kt-runtime"
            $whole = {
                param([bool] $hurried)
                $archive = Join-Path $staging $name
                Write-Host "  $name ($(([uri] $base).Host))..."
                Get-KtChecked "$base/$name" $archive $wanted $hurried
                Expand-KtArchive $archive $staging
            }
            $parts = { Get-KtParts "$KtSite/$channel" $platform $staging }
            if (-not $mirrors) { & $whole $false }
            elseif ($mirrors -eq "first") { try { & $parts } catch { & $whole $false } }
            else {
                try { & $whole $true } catch {
                    $first = $_
                    try { & $parts } catch { throw $first }
                }
            }
            [System.IO.File]::WriteAllText((Join-Path $fresh $KtRecord), $wanted)

            # earlier ones stay: KT deletes them once nothing runs from them
            $own = Join-Path $terminal $wanted.Substring(0, 12)
            if (Test-Path $own) { $own += "-" + [guid]::NewGuid().ToString("N").Substring(0, 8) }
            Move-Item $fresh $own
        }
    } finally {
        Remove-Item -Recurse -Force $staging -ErrorAction SilentlyContinue
    }

    $python = Join-Path $own "python\python.exe"
    $bootstrap = Join-Path $own "bootstrap"
    $names = @("PYTHONPATH", "PYTHONNOUSERSITE", "KT_PYTHON", "KT_BOOTSTRAP_DIR", "KT_LAUNCHER_TERMINAL")
    $saved = @{}
    foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, "Process") }
    try {
        $env:PYTHONPATH = $bootstrap
        $env:PYTHONNOUSERSITE = "1"
        $env:KT_PYTHON = $python
        $env:KT_BOOTSTRAP_DIR = $bootstrap
        $env:KT_LAUNCHER_TERMINAL = "1"

        $bin = Join-Path $env:LOCALAPPDATA "KohakuTerrarium\bin"
        if ($env:KT_NO_MODIFY_PATH) {
            Write-KtWords $python $bootstrap "To type just kt, add $bin to your PATH." path-folder "folder=$bin"
        }
        if (($env:Path -split ";") -notcontains $bin) { $env:Path = "$env:Path;$bin" }

        # the same last step as in setup.nsi: the release, the kt commands, PATH, and
        # what remembers the runtime before
        $install = @("-P", "-m", "kohakuterrarium.launcher", "--install", "--channel", $channel, "--add-commands")
        if ($env:KT_FEED_URL) { $install += @("--feed-url", $env:KT_FEED_URL) }
        Show-KtSaid { & $python @install }
        if ($LASTEXITCODE -ne 0) { throw "KohakuTerrarium did not install (see above)" }
    } finally {
        foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], "Process") }
    }

    Write-Host ""
    if (-not $env:KT_NO_SETUP -and (Test-KtTerminal)) {
        Write-KtWords $python $bootstrap "Starting. The first time takes a little longer." setup
        & (Join-Path $bin "kt.cmd") setup --if-needed  # leaving it is no failure
        $global:LASTEXITCODE = 0
    }
    Show-KtLostSettings $python $bootstrap
    if (Test-KtOther (Join-Path $bin "kt.cmd")) { return }
    $plain = "Start KT with kt in the terminal, or with kt serve start for the browser."
    Write-KtWords $python $bootstrap $plain start "kt=kt" "serve=kt serve start"
    Write-KtWords $python $bootstrap "If kt is not found, open a new terminal." not-found
}

# A sentence of launcher/trouble/installer.py, filled in with the name=value after it;
# $plain where the runtime does not have it.
function Write-KtWords([string] $python, [string] $bootstrap, [string] $plain) {
    $code = @'
import sys
sys.path.insert(0, sys.argv.pop(1))
try:
    from kohakuterrarium.launcher.trouble.installer import main
    main(sys.argv[1:])
except Exception:
    sys.exit(1)
'@
    & $python -s -P -c $code $bootstrap @args
    if ($LASTEXITCODE -ne 0) { Write-Host $plain }
    $global:LASTEXITCODE = 0
}

# Runs $run, a command of KT, and shows what it says: UTF-8, whatever this window reads.
function Show-KtSaid([scriptblock] $run) {
    $before = [Console]::OutputEncoding
    try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
    try { & $run | Out-Host } finally {
        try { [Console]::OutputEncoding = $before } catch { }
    }
}

# Whether new terminals start another kt than $kt, which has then said so.
function Test-KtOther([string] $kt) {
    Show-KtSaid { & $kt shims check --shell (Get-Process -Id $PID).Path }
    $other = $LASTEXITCODE -eq 3
    $global:LASTEXITCODE = 0
    return $other
}

# The settings of this window that KT needs in every one, and how to keep them.
function Show-KtLostSettings([string] $python, [string] $bootstrap) {
    $lost = "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE", "PIP_INDEX_URL", "KT_MARKETPLACE_SOURCES", "KT_DOWNLOAD_SOURCES" | Where-Object {
        [Environment]::GetEnvironmentVariable($_) -and
        -not [Environment]::GetEnvironmentVariable($_, "User") -and
        -not [Environment]::GetEnvironmentVariable($_, "Machine")
    }
    if (-not $lost) { return }
    $names = $lost -join ", "
    $plain = "KT needs these settings of this terminal in new ones too: $names"
    Write-KtWords $python $bootstrap $plain settings "names=$names"
    foreach ($name in $lost) {
        Write-Host "    [Environment]::SetEnvironmentVariable('$name', `$env:$name, 'User')"
    }
}

# The answer of the first of $uris that has one.
function Get-KtFirst([string[]] $uris) {
    $first = $null
    foreach ($uri in $uris) {
        try { return Get-KtFile $uri "" ($uri -ne $uris[-1]) } catch { if (-not $first) { $first = $_ } }
    }
    throw $first
}

# Download $uri to $file and compare it with the checksum $wanted.
function Get-KtChecked([string] $uri, [string] $file, [string] $wanted, [bool] $hurried = $false) {
    if ($hurried) { Get-KtHurried $uri $file } else { Get-KtFile $uri $file }
    # .NET directly: Get-FileHash is missing where PSModulePath points elsewhere
    $stream = [System.IO.File]::OpenRead($file)
    try {
        $bytes = [System.Security.Cryptography.SHA256]::Create().ComputeHash($stream)
    } finally { $stream.Dispose() }
    $actual = -join ($bytes | ForEach-Object { $_.ToString("x2") })
    if ($actual -ne $wanted) { throw "checksum mismatch for $uri (expected $wanted, got $actual)" }
}

# As Get-KtFile, but it gives up on a place that crawls. curl.exe is part of Windows since 2018.
function Get-KtHurried([string] $uri, [string] $file) {
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (-not (Test-Path $curl) -or $env:HTTPS_PROXY) { return Get-KtFile $uri $file $true }
    $way = Get-KtProxy $uri
    # What it says of itself comes in the message, not on the screen beside the next place.
    # Like Invoke-WebRequest it asks nobody whether a certificate was withdrawn: many networks
    # do not let that question out.
    $given = @("-fsSL", "--stderr", "-", "--ssl-no-revoke", "--connect-timeout", "6", "--speed-limit", "50000", "--speed-time", "10", "-o", $file)
    if ($way.Proxy) { $given += @("--proxy", $way.Proxy, "--proxy-anyauth", "--proxy-user", ":") }
    $said = "$(& $curl @given $uri)".Trim()
    if ($LASTEXITCODE -ne 0) { throw (Get-KtTrouble $uri $said) }
}

# The runtime in two parts: the Python from a mirror, the rest from KT's site at $site.
function Get-KtParts([string] $site, [string] $platform, [string] $dir) {
    $fresh = Join-Path $dir "kt-runtime"
    if (Test-Path $fresh) { Remove-Item -Recurse -Force $fresh }
    New-Item -ItemType Directory -Path $fresh | Out-Null
    $pythons = "https://registry.npmmirror.com/-/binary/python-build-standalone", "https://github.com/astral-sh/python-build-standalone/releases/download"
    $list = (Get-KtFile "$site/kt-parts-$platform.txt").Content
    if ($list -is [byte[]]) { $list = [System.Text.Encoding]::UTF8.GetString($list) }
    foreach ($line in $list.Trim() -split "\r?\n") {
        $sum, $part, $path = $line -split "\s+"
        $places = if ($part -eq "python") { $pythons } elseif ($part -eq "bootstrap") { @($site) } else { continue }
        $into = if ($part -eq "python") { $fresh } else { $dir }
        $file = Join-Path $dir ($path -split "/")[-1]
        $first = $null
        $found = $null
        foreach ($place in $places) {
            try { Get-KtChecked "$place/$path" $file $sum; $found = $place; break } catch { if (-not $first) { $first = $_ } }
        }
        if (-not $found) { throw $first }
        Expand-KtArchive $file $into
        Write-Host "  $part ($(([uri] $found).Host))"
    }
}

# Download $uri, to $file when one is given, or say what stands in the way. A place that
# stays silent is given up, sooner when $hurried.
function Get-KtFile([string] $uri, [string] $file, [bool] $hurried = $false) {
    $way = Get-KtProxy $uri
    if ($file) { $way.OutFile = $file }
    $way.TimeoutSec = if ($hurried) { $KtWait } else { 6 * $KtWait }  # until the answer begins
    # between two pieces of it; Windows PowerShell has a limit of its own there
    $between = "OperationTimeoutSeconds"
    if ((Get-Command Invoke-WebRequest).Parameters.ContainsKey($between)) { $way[$between] = 6 * $KtWait }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $uri @way
    } catch {
        $said = "$($_.Exception.Message) $($_.Exception.InnerException.Message)".Trim()
        throw (Get-KtTrouble $uri $said)
    }
}

# That $uri did not come, why ($said), and what helps.
function Get-KtTrouble([string] $uri, [string] $said) {
    $helps = if ($said -match "\b407\b(?! ms)") {
        'The proxy of this network wants a name and a password: $env:HTTPS_PROXY = "http://NAME:PASSWORD@HOST:PORT", then run this again.'
    } elseif ($said -match "\b403\b(?! ms)") {
        $there = if (([uri] $uri).Host -eq "github.com") { "github.com and githubusercontent.com" } else { ([uri] $uri).Host }
        "The network does not let you there. Ask whoever runs it to allow $there, then run this again."
    } elseif ($said -match "SSL|TLS|certificate|trust") {
        "This network may use a certificate of its own. Ask for its file, add it to the trusted root certificates of Windows, then run this again."
    } elseif ($said -match "\b404\b(?! ms)") {
        "Nothing is there. Check KT_INSTALL_BASE and KT_CHANNEL."
    } else {
        'Check the connection. If this network needs a proxy: $env:HTTPS_PROXY = "http://HOST:PORT", then run this again.'
    }
    "could not download $uri`n  $said`n  $helps"
}

# The proxy to $uri as Invoke-WebRequest takes it: HTTPS_PROXY, else that of Windows,
# where the user signs in as in Windows.
function Get-KtProxy([string] $uri) {
    $target = [uri] $uri
    $spared = "$env:NO_PROXY" -split "[, ]+" | Where-Object { $_ }
    if ($target.IsLoopback -or $spared -contains $target.Host -or $spared -contains "*") { return @{} }
    $given = if ($target.Scheme -eq "https") { $env:HTTPS_PROXY } else { $env:HTTP_PROXY }
    if (-not $given) {
        $found = [System.Net.WebRequest]::GetSystemWebProxy().GetProxy($target)
        if (-not $found -or $found -eq $target) { return @{} }
        return @{ Proxy = $found; ProxyUseDefaultCredentials = $true }
    }
    if ($given -notmatch "://") { $given = "http://$given" }
    $proxy = [uri] $given
    $way = @{ Proxy = [uri] $proxy.GetLeftPart([System.UriPartial]::Scheme).Insert($proxy.Scheme.Length + 3, $proxy.Authority) }
    if ($proxy.UserInfo) {
        $name, $password = $proxy.UserInfo -split ":", 2 | ForEach-Object { [uri]::UnescapeDataString($_) }
        $secret = (New-Object System.Net.NetworkCredential($name, $password)).SecurePassword
        $way.ProxyCredential = New-Object System.Management.Automation.PSCredential($name, $secret)
    }
    return $way
}

# Whether somebody is at this terminal to answer questions.
function Test-KtTerminal {
    try { return -not ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) }
    catch { return $false }
}

# Whether the runtime at $dir came from the archive with checksum $wanted and starts.
function Test-KtRuntime([string] $dir, [string] $wanted) {
    $record = Join-Path $dir $KtRecord
    $python = Join-Path $dir "python\python.exe"
    if (-not (Test-Path $record) -or -not (Test-Path $python)) { return $false }
    if ([System.IO.File]::ReadAllText($record).Trim() -ne $wanted) { return $false }
    $code = "import sys; sys.path.insert(0, sys.argv[1]); import kohakuterrarium.launcher"
    try {
        & $python -s -P -c $code (Join-Path $dir "bootstrap") 2>&1 | Out-Null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

# Expand-Archive takes minutes on thousands of small files.
function Expand-KtArchive([string] $archive, [string] $dir) {
    $tar = Join-Path $env:SystemRoot "System32\tar.exe"  # by path: another tar may not read zip
    if (Test-Path $tar) {
        & $tar -xf $archive -C $dir
        if ($LASTEXITCODE -eq 0) { return }
        $partial = Join-Path $dir "kt-runtime"
        if (Test-Path $partial) { Remove-Item -Recurse -Force $partial }
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($archive, $dir)
}

Install-KohakuTerrarium
