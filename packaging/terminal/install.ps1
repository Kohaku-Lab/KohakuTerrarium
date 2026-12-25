# KohakuTerrarium installer for Windows PowerShell.
#
#   irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
#
# Installs, for this user only (no admin rights):
#   %USERPROFILE%\.kohakuterrarium\runtime\terminal\   a Python of its own and the launcher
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
    $base = if ($env:KT_INSTALL_BASE) { $env:KT_INSTALL_BASE.TrimEnd("/") } else {
        "https://github.com/$repo/releases/download/manifests-$channel"
    }

    $arch = $env:PROCESSOR_ARCHITECTURE
    if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
    if ($arch -ne "AMD64") {
        throw "KohakuTerrarium ships for 64-bit x86 Windows only (this is $arch)."
    }
    $platform = "win-x64"
    $KtRecord = "archive.sha256"  # in the runtime: the checksum of the archive it came from

    $home_dir = if ($env:KT_CONFIG_DIR) { $env:KT_CONFIG_DIR } else {
        Join-Path $env:USERPROFILE ".kohakuterrarium"
    }
    $runtime = Join-Path $home_dir "runtime"
    $terminal = Join-Path $runtime "terminal"
    $name = "kt-runtime-$platform.zip"
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null

    # downloaded and unpacked beside the runtime (same drive), swapped in once complete
    $staging = Join-Path $runtime "terminal.new"
    if (Test-Path $staging) { Remove-Item -Recurse -Force $staging }
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        $sums = (Get-KtFile "$base/$name.sha256").Content
        if ($sums -is [byte[]]) { $sums = [System.Text.Encoding]::UTF8.GetString($sums) }
        $wanted = ($sums.Trim() -split "\s+")[0].ToLower()
        if (Test-KtRuntime $terminal $wanted) {
            Write-Host "The KohakuTerrarium runtime is already in place."
        } else {
            Write-Host "Downloading the KohakuTerrarium runtime ($channel, $platform)..."
            $archive = Join-Path $staging $name
            Get-KtFile "$base/$name" $archive
            # .NET directly: Get-FileHash is missing where PSModulePath points elsewhere
            $stream = [System.IO.File]::OpenRead($archive)
            try {
                $bytes = [System.Security.Cryptography.SHA256]::Create().ComputeHash($stream)
            } finally { $stream.Dispose() }
            $actual = -join ($bytes | ForEach-Object { $_.ToString("x2") })
            if ($actual -ne $wanted) {
                throw "checksum mismatch for $name (expected $wanted, got $actual)"
            }
            Write-Host "Unpacking..."
            $fresh = Join-Path $staging "kt-runtime"
            Expand-KtArchive $archive $staging
            [System.IO.File]::WriteAllText((Join-Path $fresh $KtRecord), $wanted)

            $old = Join-Path $runtime "terminal.old"
            Get-ChildItem $runtime -Filter "terminal.old*" |
                Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
            # what still runs from an earlier runtime keeps its folder
            if (Test-Path $old) { $old += "-" + [guid]::NewGuid().ToString("N").Substring(0, 8) }
            $had = Test-Path $terminal
            if ($had) { Rename-Item $terminal (Split-Path -Leaf $old) }
            try {
                Move-Item $fresh $terminal
            } catch {
                if ($had) { Rename-Item $old "terminal" }  # the previous runtime stays
                throw
            }
            if ($had) { Remove-Item -Recurse -Force $old -ErrorAction SilentlyContinue }
        }
    } finally {
        Remove-Item -Recurse -Force $staging -ErrorAction SilentlyContinue
    }

    $python = Join-Path $terminal "python\python.exe"
    $bootstrap = Join-Path $terminal "bootstrap"
    $names = @("PYTHONPATH", "PYTHONNOUSERSITE", "KT_PYTHON", "KT_BOOTSTRAP_DIR", "KT_LAUNCHER_TERMINAL")
    $saved = @{}
    foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, "Process") }
    try {
        $env:PYTHONPATH = $bootstrap
        $env:PYTHONNOUSERSITE = "1"
        $env:KT_PYTHON = $python
        $env:KT_BOOTSTRAP_DIR = $bootstrap
        $env:KT_LAUNCHER_TERMINAL = "1"

        Write-Host "Installing the newest $channel release..."
        $install = @("-m", "kohakuterrarium.launcher", "--install", "--channel", $channel)
        if ($env:KT_FEED_URL) { $install += @("--feed-url", $env:KT_FEED_URL) }
        & $python @install
        if ($LASTEXITCODE -ne 0) { throw "the release did not install (see above)" }

        $bin = Join-Path $env:LOCALAPPDATA "KohakuTerrarium\bin"
        if ($env:KT_NO_MODIFY_PATH) {
            Write-Host "PATH left as it is (KT_NO_MODIFY_PATH): add $bin to use the commands."
        } else {
            Add-UserPath $bin
        }
        if (($env:Path -split ";") -notcontains $bin) { $env:Path = "$env:Path;$bin" }

        & $python -m kohakuterrarium.launcher shims install | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "the kt commands were not created" }
    } finally {
        foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], "Process") }
    }

    Write-Host ""
    Write-Host "KohakuTerrarium is installed."
    if (-not $env:KT_NO_SETUP -and (Test-KtTerminal)) {
        Write-Host "Opening the setup; the first start takes a little longer."
        & (Join-Path $bin "kt.cmd") setup --if-needed  # leaving it is no failure
        $global:LASTEXITCODE = 0
    }
    Show-KtLostSettings
    Write-Host "Start with:  kt-ui in the terminal, or kt web in the browser"
    Write-Host "(open a new terminal if 'kt-ui' is not found yet)"
}

# The settings of this window that KT needs in every one, and how to keep them.
function Show-KtLostSettings {
    $lost = "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE", "PIP_INDEX_URL", "KT_MARKETPLACE_SOURCES" | Where-Object {
        [Environment]::GetEnvironmentVariable($_) -and
        -not [Environment]::GetEnvironmentVariable($_, "User") -and
        -not [Environment]::GetEnvironmentVariable($_, "Machine")
    }
    if (-not $lost) { return }
    Write-Host "KT needs these settings of this window in new ones too: $($lost -join ', '). To keep them:"
    foreach ($name in $lost) {
        Write-Host "    [Environment]::SetEnvironmentVariable('$name', `$env:$name, 'User')"
    }
}

# Download $uri, to $file when one is given, or say what stands in the way.
function Get-KtFile([string] $uri, [string] $file) {
    $way = Get-KtProxy $uri
    if ($file) { $way.OutFile = $file }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $uri @way
    } catch {
        $said = "$($_.Exception.Message) $($_.Exception.InnerException.Message)".Trim()
        $helps = if ($said -match "407") {
            'The proxy of this network wants a name and a password: $env:HTTPS_PROXY = "http://NAME:PASSWORD@HOST:PORT", then run this again.'
        } elseif ($said -match "403") {
            $there = if (([uri] $uri).Host -eq "github.com") { "github.com and githubusercontent.com" } else { ([uri] $uri).Host }
            "The network does not let you there. Ask whoever runs it to allow $there, then run this again."
        } elseif ($said -match "SSL|TLS|certificate|trust") {
            "This network may use a certificate of its own. Ask for its file, add it to the trusted root certificates of Windows, then run this again."
        } elseif ($said -match "404") {
            "Nothing is there. Check KT_INSTALL_BASE and KT_CHANNEL."
        } else {
            'Check the connection. If this network needs a proxy: $env:HTTPS_PROXY = "http://HOST:PORT", then run this again.'
        }
        throw "could not download $uri`n  $said`n  $helps"
    }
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
        & $python -s -c $code (Join-Path $dir "bootstrap") 2>&1 | Out-Null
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

function Add-UserPath([string] $dir) {
    # the raw value: entries like %USERPROFILE%\x stay as written, the value stays expandable
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
    try {
        $raw = [string] $key.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $entries = @($raw -split ";" | Where-Object { $_ })
        if ($entries -contains $dir) { return }
        $key.SetValue("Path", (($entries + $dir) -join ";"), [Microsoft.Win32.RegistryValueKind]::ExpandString)
    } finally { $key.Close() }
    # new terminals see it: setting a user variable through .NET tells Windows it changed
    [Environment]::SetEnvironmentVariable("KT_INSTALL_PATH_CHANGED", "1", "User")
    [Environment]::SetEnvironmentVariable("KT_INSTALL_PATH_CHANGED", $null, "User")
    Write-Host "Added $dir to your PATH."
}

Install-KohakuTerrarium
