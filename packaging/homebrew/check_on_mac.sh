#!/bin/bash
# Install, run and remove the formula and the cask on a Mac, from files on this machine:
#   check_on_mac.sh ASSETS VERSION
# For the release workflow's dry run: it leaves nothing of KT behind, but it uses the
# Homebrew and the /Applications folder of the machine.
set -euo pipefail

assets=$(cd "$1" && pwd) version=$2
here=$(cd "$(dirname "$0")" && pwd)
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_ENV_HINTS=1
export KT_CONFIG_DIR; KT_CONFIG_DIR=$(mktemp -d)

brew tap-new --no-git kohaku-lab/check
tap=$(brew --repository kohaku-lab/check)
python3 "$here/write_tap.py" --version "$version" --assets "$assets" \
    --base-url "file://$assets" --out "$tap"
# brew cannot read the version from the address of a local file
sed -i '' "s|^  sha256|  version \"$version\"\\
  sha256|" "$tap/Formula/kt.rb"
brew trust kohaku-lab/check 2>/dev/null || true
trap 'brew untap --force kohaku-lab/check' EXIT

brew install --formula kohaku-lab/check/kt
said=$(kt --version)
echo "$said"
[[ $said == *"$version"* && $said == *"brew package kt"* ]]
brew test kohaku-lab/check/kt
kt serve start
curl -fsS http://127.0.0.1:8001/healthz
kt serve stop
brew uninstall --formula kt

brew install --cask kohaku-lab/check/kohakuterrarium
resources=/Applications/KohakuTerrarium.app/Contents/Resources
# a dry run without an Apple account has an app nobody notarized
xattr -dr com.apple.quarantine /Applications/KohakuTerrarium.app
codesign --verify --deep --strict /Applications/KohakuTerrarium.app
said=$(PYTHONPATH="$resources/bootstrap" KT_PYTHON="$resources/python/bin/python3" \
    KT_BOOTSTRAP_DIR="$resources/bootstrap" \
    "$resources/python/bin/python3" -m kohakuterrarium.launcher --version)
echo "$said"
# the app installs and updates its release itself, as the one from the download does
[[ $said == *"$version"* && $said != *"brew package"* ]]
[ -s "$KT_CONFIG_DIR/runtime/active" ]
brew uninstall --cask kohakuterrarium
[ -d "$KT_CONFIG_DIR/runtime" ]
