#!/bin/bash
# One user's life with the packages, as root in a fresh container of a distribution:
#   in_container.sh PACKAGE VERSION [NEWER_VERSION]
# The stages the server knows: now, newer, bad-signature, bad-list, bad-package (see run.py).
set -euo pipefail

package=$1 version=$2 newer=${3:-}
site=http://site.test
data=$HOME/.kohakuterrarium
export DEBIAN_FRONTEND=noninteractive

step() { printf '\n--- %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }
# not a pipe into grep -q: that ends the writer, which pipefail reports as a failure
holds() { [[ $1 == *"$2"* ]]; }
stage() { curl -fsS --retry 9 --retry-connrefused "$site/stage/$1"; }

if command -v apt-get >/dev/null; then
    manager=apt
    prepare() { apt-get update -qq; apt-get install -y -qq curl >/dev/null; }
    add_source() { curl -fsSL "$site/apt/kohakuterrarium.sources" -o /etc/apt/sources.list.d/kohakuterrarium.sources; }
    refresh() { apt-get update 2>&1; }
    install() { apt-get install -y "$1" 2>&1; }
    remove() { apt-get remove -y "$1"; }
    version_of() { dpkg-query -W -f '${Version}' "$1"; }
    exact() { printf '%s=%s' "$1" "$2"; }
    forget() { apt-get clean; }
    versions() { apt-cache madison "$1"; }
else
    manager=dnf
    prepare() { command -v curl >/dev/null || dnf install -y -q curl; }
    add_source() { curl -fsSL "$site/rpm/kohakuterrarium.repo" -o /etc/yum.repos.d/kohakuterrarium.repo; }
    refresh() { dnf makecache -y --refresh --repo kohakuterrarium 2>&1; }
    install() { dnf install -y "$1" 2>&1; }
    remove() { dnf remove -y "$1"; }
    version_of() { rpm -q --qf '%{VERSION}' "$1"; }
    exact() { printf '%s-%s' "$1" "$2"; }
    forget() { dnf clean packages >/dev/null; }
    versions() { dnf list --showduplicates "$1" 2>/dev/null; }
fi

# The commands, or for the desktop app its own Python, which has no command by itself.
case $package in
    kt) home=/usr/lib/kt; kt() { command kt "$@"; } ;;
    *)
        home=/usr/lib/KohakuTerrarium
        kt() {
            PYTHONPATH=$home/bootstrap KT_PYTHON=$home/python/bin/python3 \
                KT_BOOTSTRAP_DIR=$home/bootstrap KT_LAUNCHER_TERMINAL=1 \
                "$home/python/bin/python3" -m kohakuterrarium.launcher "$@"
        } ;;
esac
# what KT says of itself, one space between a name and its value
told() { kt --version | tr -s ' '; }
runs() {
    local said; said=$(told)
    echo "$said"
    holds "$said"$'\n' "version: $1"$'\n' || fail "KT is not $1"
}
# whether KT finds the Python library that a package of KT brought
library() {
    PYTHONPATH=$home/bootstrap "$home/python/bin/python3" -c "
from kohakuterrarium.launcher.interpreter_mode import activate_release
activate_release('$home/release/site-packages')
import ujson" || fail "the library of a KT package is gone"
}
offered() { holds "$(versions "$package")" "$(cat /srv-newer)"; }

prepare
stage now

step "an older KT in the home folder, which must not win"
mkdir -p "$data/runtime/versions/1.0.0/site-packages/kohakuterrarium" "$data/sessions"
echo '{"version": "1.0.0"}' > "$data/runtime/active"
echo '{"update": {"mode": "auto-on-launch"}}' > "$data/app-settings.json"
echo kept > "$data/sessions/mine"

step "install"
add_source
refresh
install "$package"
runs "$version"
holds "$(told)" "install: $manager package $package" || fail "KT does not know who installed it"

step "the server"
start=$(date +%s)
kt serve start
curl -fsS http://127.0.0.1:8001/healthz; echo
holds "$(curl -fsS http://127.0.0.1:8001/)" '<title>' || fail "no page"
echo "up after $(($(date +%s) - start)) s"
kt serve stop

step "a package of KT with a library compiled for this Python"
mkdir -p /tmp/extra
printf 'name: extra\nversion: 1.0.0\npython_dependencies: [ujson]\n' > /tmp/extra/kohaku.yaml
kt install /tmp/extra
library

step "KT with another Python: the library comes again at the next start, or says it is missing"
deps=$data/runtime/package-deps
mv $deps/cp3* $deps/cp30
said=$(PIP_INDEX_URL=http://127.0.0.1:9 kt model list 2>&1) || true
holds "$said" "The Python libraries of extra are missing" || fail "nothing said of the library: $said"
kt model list
library
[ -d $deps/cp30 ] || fail "the libraries of the other Python are gone"

step "files in the package's folder are only the package's"
if [ $manager = apt ]; then dpkg -L "$package"; else rpm -ql "$package"; fi | sort > /tmp/listed
find $home -type f | sort > /tmp/found
extra=$(comm -13 /tmp/listed /tmp/found)
[ -z "$extra" ] || fail "written into the package: $extra"

if [ -n "$newer" ]; then
    if [ $manager = dnf ]; then
        step "minutes after a release the list and its signature may differ: the rest still updates"
        stage bad-signature
        dnf install -y --refresh hostname
    fi
    for changed in bad-signature bad-list; do
        step "an index somebody changed is refused: $changed"
        stage $changed
        refresh || true
        if offered; then fail "the changed index was taken"; fi
        runs "$version"
    done

    step "a package somebody changed is refused"
    stage bad-package
    refresh
    forget
    offered || fail "the newer version is not offered"
    if install "$(exact "$package" "$(cat /srv-newer)")"; then fail "the changed package was taken"; fi
    runs "$version"

    step "upgrade, with the command kt self-update names"
    stage newer
    forget
    command=$(kt self-update | tee /dev/stderr | grep -E '^  sudo ' | sed 's/sudo //g') || true
    [ -n "$command" ] || fail "kt self-update names no command"
    bash -c "$command" < <(yes)
    runs "$newer"
    kt model list
    library

    step "back to the version before, by its number"
    if [ $manager = apt ]; then apt-get install -y --allow-downgrades "$(exact "$package" "$(cat /srv-now)")"
    else dnf downgrade -y "$(exact "$package" "$(cat /srv-now)")"; fi
    runs "$version"
    kt model list
    library
fi

step "remove"
remove "$package"
[ ! -e $home ] || fail "$home is still there: $(find $home | head -3)"
[ "$(cat "$data/sessions/mine")" = kept ] || fail "the data are gone"
[ -d "$data/runtime/versions/1.0.0" ] || fail "the versions of the home folder are gone"
printf '\nALL GOOD: %s %s\n' "$package" "$(. /etc/os-release; echo "$PRETTY_NAME")"
