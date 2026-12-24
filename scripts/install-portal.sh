#!/usr/bin/env bash
# User installation only. Does not switch the public route.
set -euo pipefail
umask 077
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
base="$HOME/.local/opt/agenthub"
units="$HOME/.config/systemd/user"
mkdir -p "$base" "$units"
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
archives=${1:-$work}
install_missing() {
    if [[ -e "$2" || -L "$2" ]]; then
        [[ ! -L "$2" ]] && cmp "$1" "$2" || { echo "保留已有文件 $2" >&2; exit 1; }
    else
        install -m "$3" "$1" "$2"
    fi
}
unpack_release() {
    local app=$1 version=$2 url=$3 digest=$4 archive="$archives/$1.tgz"
    if [[ "$archives" == "$work" ]]; then
        curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 180 "$url" -o "$archive"
    fi
    echo "$digest  $archive" | sha256sum --check
    tar -xzf "$archive" -C "$work" "$app"
    install_missing "$work/$app" "$base/$app-$version" 700
}
unpack_release caddy 2.11.9 \
    https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_linux_amd64.tar.gz \
    5b8cb7faf8726a2028ad96a66e54e6e81e8f361bc6175e5d22bbd997cc5177fb
unpack_release authelia 4.39.28 \
    https://github.com/authelia/authelia/releases/download/v4.39.28/authelia-v4.39.28-linux-amd64.tar.gz \
    e8ad9ff965cbf3b93138945e13cb4b7874c999c254772b2bb77952863177699c
for file in "$root"/templates/portal/*.service; do
    install_missing "$file" "$units/$(basename "$file")" 600
done
systemd-analyze --user verify "$root"/templates/portal/*.service
systemctl --user daemon-reload
