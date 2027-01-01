#!/bin/sh
# KohakuTerrarium installer for Linux and macOS.
#
#   curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
#
# Installs, for this user only (no root):
#   ~/.kohakuterrarium/runtime/terminal/   a Python of its own and the launcher, each
#                                          version in its own folder
#   ~/.kohakuterrarium/runtime/versions/   the release, shared with the desktop app
#   ~/.local/bin/                          kt, kt-ui, kt-cli, kt-tui
# and adds one marked line to your shell's start file when ~/.local/bin is not on PATH.
# At the end it opens `kt setup` in this terminal, which connects a model.
#
# Options (after `sh -s --`), or the same as environment variables:
#   --channel stable|beta|nightly   KT_CHANNEL       (default stable)
#   --base URL                      KT_INSTALL_BASE  where the runtime archive lives
#   --feed-url URL                  KT_FEED_URL      a custom release feed (<channel>.json)
#   KT_CONFIG_DIR                   another home than ~/.kohakuterrarium
#   KT_NO_MODIFY_PATH=1             leave the shell's start file alone
#   KT_NO_SETUP=1                   do not open the setup at the end
#   KT_DOWNLOAD_SOURCES=china       mirrors in mainland China first; without it they are
#                                   taken when GitHub does not answer or crawls
#   HTTPS_PROXY, SSL_CERT_FILE      the proxy and the certificates of a company network
# Update later with `kt self-update`; remove with `kt self-uninstall`.

# Everything is in functions and runs from the last line, so a download cut short runs
# nothing.

set -eu

RECORD=archive.sha256  # in the runtime: the checksum of the archive it came from
# KT's own site hands on what is small, and the Python is at a mirror as well.
SITE=https://terrarium.kohaku-lab.org/get/releases
PYTHONS="https://registry.npmmirror.com/-/binary/python-build-standalone https://github.com/astral-sh/python-build-standalone/releases/download"
MARK="# added by the KohakuTerrarium installer"
MIN_GLIBC=2.28  # GLIBC_FLOOR in scripts/build_release_tree.py
USE_PIP="With Python 3.10 or newer, use instead:  python3 -m venv ~/kt-venv && ~/kt-venv/bin/pip install kohakuterrarium"

say() { printf '%s\n' "$*"; }
# The sentence $2 of launcher/trouble/installer.py, filled in with the name=value after it;
# $1 where the runtime does not have it.
tell() {
    plain="$1"
    shift
    sentence="$(PYTHONPATH="$bootstrap" PYTHONNOUSERSITE=1 "$python" \
        -P -m kohakuterrarium.launcher.trouble.installer "$@" </dev/null 2>&1)" || sentence="$plain"
    say "$sentence"
}
fail() { printf 'install: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
KohakuTerrarium installer (Linux, macOS)
  curl -fsSL .../install.sh | sh -s -- [--channel stable|beta|nightly] [--base URL] [--feed-url URL]
Environment: KT_CHANNEL, KT_INSTALL_BASE, KT_FEED_URL, KT_CONFIG_DIR,
  KT_NO_MODIFY_PATH, KT_NO_SETUP, KT_DOWNLOAD_SOURCES
EOF
}

detect_platform() {
    os="$(uname -s)"
    arch="$(uname -m)"
    case "$os" in
        Linux) os=linux ;;
        Darwin) os=macos ;;
        *) fail "unsupported system: $os (Windows: use install.ps1)" ;;
    esac
    case "$arch" in
        x86_64|amd64) arch=x64 ;;
        aarch64|arm64) arch=arm64 ;;
        *) fail "unsupported processor: $arch" ;;
    esac
    case "$os-$arch" in
        linux-x64|linux-arm64|macos-arm64) printf '%s' "$os-$arch" ;;
        *) fail "no KohakuTerrarium build for $os-$arch. $USE_PIP" ;;
    esac
}

# The builds need glibc $MIN_GLIBC; a system whose C library cannot be told is let through.
check_libc() {
    libc="$(getconf GNU_LIBC_VERSION 2>/dev/null || true)"
    case "$libc" in
        "glibc "*) found="${libc#glibc }" ;;
        *)
            case "$(ldd --version 2>&1 || true)" in
                *musl*) fail "this system uses musl instead of glibc (Alpine and similar), which the builds do not run on. $USE_PIP" ;;
            esac
            return 0 ;;
    esac
    major="${found%%.*}"
    minor="${found#*.}"
    minor="${minor%%[!0-9]*}"
    case "$major$minor" in ''|*[!0-9]*) return 0 ;; esac
    if [ "$major" -lt "${MIN_GLIBC%.*}" ] || { [ "$major" -eq "${MIN_GLIBC%.*}" ] && [ "$minor" -lt "${MIN_GLIBC#*.}" ]; }; then
        fail "this system has glibc $found, the builds need $MIN_GLIBC or newer (Debian 10, Ubuntu 20.04, RHEL 8 or later). $USE_PIP"
    fi
}

# Download $1 to $2, or say what stands in the way.
fetch() {
    try_fetch "$1" "$2" && return 0
    case "$base $platform $(codes_in "$said $status")" in
        "https://github.com/$repo/"*" macos-"*[!0-9]404[!0-9]*)
            fail "The files for macOS follow a release by some hours, and these are not there yet ($channel).
  Nothing was installed on this Mac. Run the same line again later." ;;
    esac
    fail "$told"
}

# Download $1 to $2; when it fails, $told says why. With $3 it gives up early, for who
# knows another place.
try_fetch() {
    status=""  # of the proxy and of the server, which curl does not always name
    if command -v curl >/dev/null 2>&1; then
        limits="--connect-timeout 20 --speed-limit 1 --speed-time 60"
        [ -z "${3:-}" ] || limits="--connect-timeout 6 --speed-limit 50000 --speed-time $3"
        # shellcheck disable=SC2086
        said="$(curl -fsSL $limits -w '%{http_connect} %{http_code}' "$1" -o "$2" 2>&1)" && return 0
        status="$(say "$said" | tail -n 1)"
        said="$(say "$said" | head -n 1)"  # advice of curl follows
    elif command -v wget >/dev/null 2>&1; then
        said="$(with_wget "$1" "$2" 2>&1)" && return 0
    else
        fail "needs curl or wget"
    fi
    told="could not download $1
  $said
  $(what_helps "$said $status" "$1")"
    return 1
}

# wget knows the proxy only in small letters and, in some builds, no SSL_CERT_FILE.
with_wget() {
    https_proxy="${https_proxy:-${HTTPS_PROXY:-${all_proxy:-${ALL_PROXY:-}}}}" \
        wget -nv --timeout=20 --tries=2 \
        ${SSL_CERT_FILE:+--ca-certificate="$SSL_CERT_FILE"} "$1" -O "$2"
}

# The error $1 without its times in ms, and a space at both ends, to find a status in.
codes_in() { say " $1 " | sed 's/[0-9]* ms//g'; }

# What to do about the error $1 of the download from $2.
what_helps() {
    host="${2#*://}"
    host="${host%%/*}"
    case "$(codes_in "$1")" in
        *[!0-9]407[!0-9]*|*[Pp]"roxy tunneling failed: Proxy Auth"*)
            say "The proxy of this network wants a name and a password: export HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, then run this again." ;;
        *[!0-9]403[!0-9]*|*[Pp]"roxy tunneling failed: Forbidden"*)
            [ "$host" != github.com ] || host="github.com and githubusercontent.com"
            say "The network does not let you there. Ask whoever runs it to allow $host, then run this again." ;;
        *certificate*)
            if [ -n "${SSL_CERT_FILE:-}" ] && [ ! -f "$SSL_CERT_FILE" ]; then
                say "SSL_CERT_FILE names a file that is not there: $SSL_CERT_FILE"
                return
            fi
            say "This network may use a certificate of its own. Ask for its file and add it to the certificates of the system, or export SSL_CERT_FILE=/path/to/it, then run this again." ;;
        *[!0-9]404[!0-9]*)
            say "Nothing is there. Check --base, or use another --channel." ;;
        *)
            say "Check the connection. If this network needs a proxy: export HTTPS_PROXY=http://HOST:PORT, then run this again." ;;
    esac
}

# The settings of this terminal that KT needs in every one, and where to keep them.
keep_the_way() {
    lost=""
    for name in HTTPS_PROXY https_proxy ALL_PROXY all_proxy NO_PROXY no_proxy \
        SSL_CERT_FILE PIP_INDEX_URL KT_MARKETPLACE_SOURCES KT_DOWNLOAD_SOURCES; do
        eval "value=\"\${$name:-}\""
        [ -n "$value" ] || continue
        grep -qs "$name=" /etc/environment /etc/profile /etc/profile.d/* "$HOME/.profile" \
            "$HOME/.bash_profile" "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.zprofile" ||
            lost="$lost $name"
    done
    [ -n "$lost" ] || return 0
    tell "KT needs these settings of this terminal in new ones too:$lost" \
        settings "names=${lost# }"
    tell "Put their export lines into $(shell_start_file)." \
        settings-file "file=$(shell_start_file)"
}

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | cut -d' ' -f1
    else
        fail "needs sha256sum or shasum"
    fi
}

# The first of its login files that bash finds is the only one it reads.
login_file() {
    for name in .bash_profile .bash_login .profile; do
        if [ -e "$HOME/$name" ]; then printf '%s' "$HOME/$name"; return; fi
    done
    printf '%s' "$HOME/.bash_profile"
}

# The file the user's shell reads at its start, and the line that extends PATH there.
# `kt self-uninstall` removes the line by $MARK (PATH_MARK in cli/install/shell_path.py).
shell_start_file() {
    case "${SHELL:-}" in
        */fish) printf '%s' "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d/kohakuterrarium.fish" ;;
        */zsh) printf '%s' "${ZDOTDIR:-$HOME}/.zshrc" ;;
        */bash) if [ "$(uname -s)" = Darwin ]; then login_file; else printf '%s' "$HOME/.bashrc"; fi ;;
        *) printf '%s' "$HOME/.profile" ;;
    esac
}

path_line() {
    case "${SHELL:-}" in
        */fish) printf '%s' "fish_add_path \"\$HOME/.local/bin\"  $MARK" ;;
        *) printf '%s' "export PATH=\"\$HOME/.local/bin:\$PATH\"  $MARK" ;;
    esac
}

add_to_path() {
    file="$(shell_start_file)"
    grep -qF "$MARK" "$file" 2>/dev/null && return 0
    mkdir -p "$(dirname "$file")" 2>/dev/null || return 1
    (printf '\n%s\n' "$(path_line)" >> "$file") 2>/dev/null || return 1
    tell "$file now puts ~/.local/bin on your PATH (KT_NO_MODIFY_PATH=1 leaves it alone)." \
        path-added "folder=~/.local/bin" "file=$file"
}

# What to say when new terminals start another kt than the one installed here.
other_kt() {
    found="$("$python" -P -m kohakuterrarium.launcher shims check </dev/null 2>&1)" && return
    [ $? -ne 3 ] || say "$found"
}

# Whether somebody is at this terminal: under `curl | sh` only stdin is taken.
at_terminal() {
    [ -t 1 ] && (: < /dev/tty) 2>/dev/null
}

# Finds the runtime that came from the archive with checksum $1 and starts, as $own.
find_runtime() {
    for own in "$terminal"/*/; do
        own="${own%/}"
        [ "$(cat "$own/$RECORD" 2>/dev/null || true)" = "$1" ] || continue
        PYTHONPATH="$own/bootstrap" PYTHONNOUSERSITE=1 "$own/python/bin/python3" \
            -P -c "import kohakuterrarium.launcher" </dev/null >/dev/null 2>&1 && return 0
    done
    return 1
}

# Download $1 to $2 and compare it with the checksum $3; $4 as in try_fetch.
fetch_checked() {
    try_fetch "$1" "$2" "${4:-}" || return 1
    actual="$(sha256 "$2")"
    [ "$3" = "$actual" ] && return 0
    told="checksum mismatch for $1 (expected $3, got $actual)"
    return 1
}

# The runtime as one archive. $1 as $3 in try_fetch.
whole_runtime() {
    host="${base#*://}"
    say "  $name (${host%%/*})..."
    fetch_checked "$base/$name" "$staging/$name" "$wanted" "${1:-}" || return 1
    tar -xzf "$staging/$name" -C "$staging"
}

# The same runtime in two parts: the Python from a mirror, the rest from KT's site.
runtime_in_parts() {
    parts="$staging/parts.txt"
    try_fetch "$SITE/$channel/kt-parts-$platform.txt" "$parts" || return 1
    rm -rf "$staging/kt-runtime"
    mkdir -p "$staging/kt-runtime"
    while read -r sum part path; do
        case "$part" in
            python) places="$PYTHONS" into="$staging/kt-runtime" ;;
            bootstrap) places="$SITE/$channel" into="$staging" ;;
            *) continue ;;
        esac
        found=""
        for place in $places; do
            fetch_checked "$place/$path" "$staging/part.tar.gz" "$sum" </dev/null || continue
            found="$place"
            break
        done
        [ -n "$found" ] || return 1
        tar -xzf "$staging/part.tar.gz" -C "$into" || return 1
        host="${found#*://}"
        say "  $part (${host%%/*})"
    done < "$parts"
    [ -x "$staging/kt-runtime/python/bin/python3" ] && [ -d "$staging/kt-runtime/bootstrap" ]
}

install_runtime() {
    say "KohakuTerrarium ($channel, $platform)"
    if [ -z "$mirrors" ]; then
        whole_runtime || fail "$told"
    elif [ "$mirrors" = first ]; then
        runtime_in_parts || whole_runtime || fail "$told"
    elif ! whole_runtime 10; then
        first="$told"
        runtime_in_parts || fail "$first"
    fi
    printf '%s\n' "$wanted" > "$staging/kt-runtime/$RECORD"

    # earlier ones stay: KT deletes them once nothing runs from them
    own="$terminal/$(printf '%.12s' "$wanted")"
    [ ! -e "$own" ] || own="$own-$$"
    mkdir -p "$terminal"
    mv "$staging/kt-runtime" "$own" || fail "could not put the runtime in place"
}

main() {
    repo="Kohaku-Lab/KohakuTerrarium"
    channel="${KT_CHANNEL:-stable}"
    base="${KT_INSTALL_BASE:-}"
    feed_url="${KT_FEED_URL:-}"
    while [ $# -gt 0 ]; do
        case "$1" in
            --channel) channel="${2:?--channel needs a value}"; shift 2 ;;
            --base) base="${2:?--base needs a value}"; shift 2 ;;
            --feed-url) feed_url="${2:?--feed-url needs a value}"; shift 2 ;;
            -h|--help) usage; exit 0 ;;
            *) fail "unknown option: $1" ;;
        esac
    done
    case "$channel" in
        stable|beta|nightly) ;;
        *) fail "channel must be stable, beta or nightly (got '$channel')" ;;
    esac
    # where else to look: nowhere beside a base of the user's own
    mirrors=""
    if [ -z "$base" ]; then
        case " ${KT_DOWNLOAD_SOURCES:-} " in
            *" official "*) ;;
            *" china "*) mirrors=first ;;
            *) mirrors=later ;;
        esac
    fi
    base="${base:-https://github.com/$repo/releases/download/manifests-$channel}"
    base="${base%/}"
    platform="$(detect_platform)"
    case "$platform" in linux-*) check_libc ;; esac

    home_dir="${KT_CONFIG_DIR:-$HOME/.kohakuterrarium}"
    runtime="$home_dir/runtime"
    terminal="$runtime/terminal"
    name="kt-runtime-$platform.tar.gz"
    mkdir -p "$runtime"
    # downloaded and unpacked beside the runtimes, moved there once complete
    staging="$runtime/terminal.new"
    rm -rf "$staging"
    mkdir -p "$staging"
    trap 'rm -rf "$staging"' EXIT
    trap 'rm -rf "$staging"; exit 130' INT TERM

    if [ -z "$mirrors" ]; then
        fetch "$base/$name.sha256" "$staging/$name.sha256"
    elif [ "$mirrors" = first ] || ! try_fetch "$base/$name.sha256" "$staging/$name.sha256" 10; then
        try_fetch "$SITE/$channel/$name.sha256" "$staging/$name.sha256" ||
            fetch "$base/$name.sha256" "$staging/$name.sha256"
    fi
    wanted="$(cut -d' ' -f1 < "$staging/$name.sha256")"
    find_runtime "$wanted" || install_runtime

    python="$own/python/bin/python3"
    bootstrap="$own/bootstrap"
    export PYTHONPATH="$bootstrap" PYTHONNOUSERSITE=1 KT_PYTHON="$python" \
        KT_BOOTSTRAP_DIR="$bootstrap" KT_LAUNCHER_TERMINAL=1

    # stdin is not theirs: under `curl | sh` it is the rest of this script
    if [ -n "$feed_url" ]; then
        "$python" -P -m kohakuterrarium.launcher --install --channel "$channel" \
            --feed-url "$feed_url" </dev/null || fail "the release did not install (see above)"
    else
        "$python" -P -m kohakuterrarium.launcher --install --channel "$channel" \
            </dev/null || fail "the release did not install (see above)"
    fi
    if ! shims="$("$python" -P -m kohakuterrarium.launcher shims install </dev/null)"; then
        say "$shims"
        fail "the kt commands were not created"
    fi
    say "$shims" | sed '/^$/,$d'  # the advice on PATH after the blank line is given below

    bin="$HOME/.local/bin"
    say ""
    start=kt
    others=""
    case ":$PATH:" in
        *":$bin:"*) others="$(other_kt)" ;;
        *)
            start="$bin/kt"
            if [ -n "${KT_NO_MODIFY_PATH:-}" ] || ! add_to_path; then
                others="$(other_kt)"
                tell "To type just kt, add this line to $(shell_start_file):" \
                    path-line "file=$(shell_start_file)"
                say "    $(path_line)"
            elif others="$(other_kt)" && [ -z "$others" ]; then
                tell "New terminals find the command kt. For this one, type:" path-here
                say "    $(path_line | sed 's/ *#.*//')"
            fi ;;
    esac
    unset PYTHONPATH PYTHONNOUSERSITE KT_PYTHON KT_BOOTSTRAP_DIR KT_LAUNCHER_TERMINAL
    # another program has the place of kt: the setup waits for the next run
    if [ -n "$others" ] && ! grep -qs kohakuterrarium-shim "$bin/kt"; then KT_NO_SETUP=1; fi
    if [ -z "${KT_NO_SETUP:-}" ] && at_terminal; then
        tell "Starting. The first time takes a little longer." setup
        "$bin/kt" setup --if-needed < /dev/tty > /dev/tty 2>&1 || true  # leaving it is no failure
    fi
    keep_the_way
    if [ -n "$others" ]; then say "$others"; return; fi
    tell "Start KT with $start in the terminal, or with $start serve start for the browser." \
        start "kt=$start" "serve=$start serve start"
}

main "$@"
