#!/usr/bin/env bash
# User-local install. Does not sign in, edit shell profiles or start a daemon.
set -euo pipefail
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 || $EUID == 0 ]]; then
    echo '请用普通用户在 Linux x86_64 上安装。' >&2
    exit 1
fi
here=$(cd "$(dirname "$0")" && pwd)
node=24.24.0
claw=2026.12.19
sha=e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17
base="$HOME/.local/opt/agenthub"
prefix="$base/openclaw-$claw-node-$node"
entry="$HOME/.local/bin/openclaw"
launcher="$prefix/agenthub-openclaw"
if [[ -e "$entry" || -L "$entry" ]]; then
    if [[ ! -L "$entry" || $(readlink "$entry") != "$launcher" ]]; then
        echo "保留已有入口 $entry，未安装。" >&2
        exit 1
    fi
fi
mkdir -p "$base" "$HOME/.local/bin"
if [[ ! -e "$prefix" && ! -L "$prefix" ]]; then
    work=$(mktemp -d "$base/.install.XXXXXXXX")
    trap 'rm -rf -- "$work"' EXIT
    archive="node-v$node-linux-x64.tar.xz"
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 240 \
        -o "$work/$archive" "https://nodejs.org/dist/v$node/$archive"
    (cd "$work" && echo "$sha  $archive" | sha256sum -c - && tar -xJf "$archive")
    runtime="$work/node-v$node-linux-x64"
    PATH="$runtime/bin:$PATH" "$runtime/bin/npm" install --global --prefix "$runtime" \
        --registry=https://registry.npmjs.org --no-audit --no-fund \
        --allow-scripts=openclaw "openclaw@$claw"
    install -m 755 "$here/agenthub-openclaw" "$runtime/agenthub-openclaw"
    "$runtime/agenthub-openclaw" --version
    mv -T --no-clobber "$runtime" "$prefix"
fi
[[ $("$prefix/bin/node" -v) == "v$node" ]]
installed=$("$prefix/bin/node" -p 'require(process.argv[1]).version' "$prefix/lib/node_modules/openclaw/package.json")
[[ "$installed" == "$claw" ]]
if [[ ! -e "$launcher" && ! -L "$launcher" ]]; then
    install -m 755 "$here/agenthub-openclaw" "$launcher"
fi
cmp "$here/agenthub-openclaw" "$launcher"
"$launcher" --version
if [[ ! -L "$entry" ]]; then ln -s "$launcher" "$entry"; fi
echo "已安装 $entry"
if [[ $(command -v openclaw || true) != "$entry" ]]; then
    echo '当前 shell 请先执行 export PATH="$HOME/.local/bin:$PATH"'
fi
