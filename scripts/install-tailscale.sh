#!/usr/bin/env bash
# User-local installation only. Does not enroll a node or enable inbound access.
set -euo pipefail
umask 077
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
version=1.106.6
sha=c5913f5e0ffe507759df6bdc318c6668b808dd798dd48ccdb085403c3b702eb7
prefix="$HOME/.local/opt/agenthub/tailscale-$version"
units="$HOME/.config/systemd/user"
unit=agenthub-tailscaled.service
mkdir -p "$prefix" "$HOME/.local/bin" "$units" "$HOME/.local/state/agenthub-tailscale"
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
dist="tailscale_${version}_amd64"
file="${1:-$work/archive.tgz}"
if [[ $# == 0 ]]; then
    curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 180 \
        "https://pkgs.tailscale.com/stable/$dist.tgz" -o "$file"
fi
echo "$sha  $file" | sha256sum --check
tar -xzf "$file" -C "$work" "$dist/tailscale" "$dist/tailscaled"
install_missing() {
    if [[ -e $2 || -L $2 ]]; then
        [[ ! -L $2 ]] && cmp "$1" "$2" || { echo "保留已有文件 $2" >&2; exit 1; }
    else
        install -m "$3" "$1" "$2"
    fi
}
for name in tailscale tailscaled; do
    install_missing "$work/$dist/$name" "$prefix/$name" 700
done
install_missing "$root/scripts/agenthub-ts" "$HOME/.local/bin/agenthub-ts" 700
install_missing "$root/templates/$unit" "$units/$unit" 600
systemd-analyze --user verify "$units/$unit"
systemctl --user daemon-reload
"$HOME/.local/bin/agenthub-ts" version
