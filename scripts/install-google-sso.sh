#!/usr/bin/env bash
# Install the authentication proxy without enabling it or publishing a route.
set -euo pipefail
umask 077
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
base="$HOME/.local/opt/agenthub"
units="$HOME/.config/systemd/user"
version=7.15.6
sha=91b3e86d9c2de679a516e6696704e3fd1acf67e8b8f7be77b618f086f72fb1f0
dist="oauth2-proxy-v$version.linux-amd64"
exe="$base/oauth2-proxy-$version"
mkdir -p "$base" "$units"
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
archive="${1:-$work/proxy.tar.gz}"
if [[ $# == 0 ]]; then
    curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 180 \
        "https://github.com/oauth2-proxy/oauth2-proxy/releases/download/v$version/$dist.tar.gz" -o "$archive"
fi
echo "$sha  $archive" | sha256sum --check
tar -xzf "$archive" -C "$work" "$dist/oauth2-proxy"
install_missing() {
    if [[ -e $2 || -L $2 ]]; then
        [[ ! -L $2 ]] && cmp "$1" "$2" || { echo "保留已有文件 $2" >&2; exit 1; }
    else
        install -m "$3" "$1" "$2"
    fi
}
install_missing "$work/$dist/oauth2-proxy" "$exe" 700
for unit in agenthub-google.service agenthub-google-funnel.service; do
    install_missing "$root/templates/$unit" "$units/$unit" 600
done
systemd-analyze --user verify "$units/agenthub-google.service" "$units/agenthub-google-funnel.service"
systemctl --user daemon-reload
"$exe" --version
