#!/usr/bin/env bash
# Install the user service without creating a route or enabling it.
set -euo pipefail
umask 077
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]]
/usr/bin/python3 -c 'import yaml'
root=$(cd "$(dirname "$0")/.." && pwd -P)
base="$HOME/.local/opt/agenthub"
bin="$HOME/.local/bin/cloudflared"
version=2026.12.2
sha=758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2
exe="$base/cloudflared-$version"
unit=agenthub-cloudflared.service
units="$HOME/.config/systemd/user"
mkdir -p "$base" "$HOME/.local/bin" "$units" "$HOME/.config/agenthub-cloudflare"
if [[ ! -e $exe && ! -L $exe ]]; then
    tmp=$(mktemp "$base/.cf.XXXXXXXX")
    trap 'unlink "$tmp"' EXIT
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 180 \
        "https://github.com/cloudflare/cloudflared/releases/download/$version/cloudflared-linux-amd64" -o "$tmp"
    echo "$sha  $tmp" | sha256sum --check
    install -m 700 "$tmp" "$exe"
fi
echo "$sha  $exe" | sha256sum --check
if [[ ! -e $bin && ! -L $bin ]]; then
    ln -s "$exe" "$bin"
fi
[[ $(readlink -f "$bin") == "$exe" ]] || { echo '保留已有 cloudflared 入口' >&2; exit 1; }
copy_new() {
    if [[ -e $2 || -L $2 ]]; then
        cmp "$1" "$2"
    else
        install -m 600 "$1" "$2"
    fi
}
copy_new "$root/scripts/cloudflare.py" "$base/cloudflare.py"
copy_new "$root/templates/$unit" "$units/$unit"
systemd-analyze --user verify "$units/$unit"
systemctl --user daemon-reload
"$bin" --version
