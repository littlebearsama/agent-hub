#!/usr/bin/env bash
# Optional local mock views. Never change OpenClaw, Funnel or the live portal.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd -P)
demo="$HOME/.local/share/agenthub-visuals"
units="$HOME/.config/systemd/user"
bin="$HOME/.local/bin"
caddy="$HOME/.local/opt/agenthub/caddy-2.11.9"
office=def631a4533df2b0c8bb6aa19ef3e07c81f4fbc6
claw=51337f7f250459af61a7cf92b7b0015d59faed5c
hdr=7afe4c2f9700ee78c7477c53fa355463d7dda1fdede401432d6b5f9ff0a95696
check() {
    cd "$demo"
    test "$(git -C office rev-parse HEAD)" = "$office"
    test "$(git -C claw3d rev-parse HEAD)" = "$claw"
    echo "$hdr  runtime/city.hdr" | sha256sum -c -
    for file in Caddyfile web/index.html web/demo-switch.js web/office.png web/claw.png; do
        cmp "$root/templates/visuals/$file" "$file"
    done
    for port in 47500 47501 47502; do
        url="http://127.0.0.1:$port/"
        curl -q --noproxy '*' -fsS --retry 4 --retry-connrefused --retry-delay 1 --max-time 5 "$url" -o /dev/null
        test "$(curl -q --noproxy '*' -sS --max-time 5 -H 'Origin: https://example.org' -o /dev/null -w '%{http_code}' "$url")" = 403
    done
    curl -q --noproxy '*' -fsS --max-time 5 http://127.0.0.1:47502/office -o /dev/null
    echo '本地演示版本、入口、资源和跨来源请求检查通过'
}
case "${1:---check}" in
    --check) check; exit 0 ;;
    --apply) ;;
    *) echo 'Usage: install-visuals.sh [--check|--apply]' >&2; exit 2 ;;
esac
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]]
for path in "$demo" "$bin/agenthub-visuals" "$units"/agenthub-visual-{web,claw}.service; do
    if [[ -e "$path" || -L "$path" ]]; then
        echo "保留已有路径 $path，使用 --check 检查现有部署" >&2
        exit 1
    fi
done
export PATH="$(dirname "$(readlink -f "$bin/openclaw")")/bin:$PATH"
for tool in bwrap socat git npm pnpm curl python3 node systemctl ss; do command -v "$tool" >/dev/null; done
[[ -x "$caddy" && -r /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf ]] || {
    echo '缺少 AgentHub Caddy 2.11.9 或 DejaVu Sans，参见 docs/visuals.md' >&2; exit 1;
}
if ss -Hlt 'sport = :47500 or sport = :47501 or sport = :47502' | grep -q .; then
    echo '演示端口被占用' >&2; exit 1
fi
mkdir -p "$units" "$bin" "$(dirname "$demo")"
mkdir "$demo"
cd "$demo"
cp -R "$root/templates/visuals/." .
mkdir home runtime run state
ln -s "$(command -v node)" node
fetch_source() {
    git init -q "$1"
    git -C "$1" remote add origin "https://github.com/$2.git"
    git -C "$1" fetch --depth=1 origin "$3"
    git -C "$1" checkout -q --detach "$3"
}
fetch_source office WW-AI-Lab/openclaw-office "$office"
fetch_source claw3d iamlukethedev/Claw3D "$claw"
curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 120 \
    https://raw.githubusercontent.com/pmndrs/drei-assets/456060a26bbeb8fdf79326f224b6d99b8bcce736/hdri/potsdamer_platz_1k.hdr -o runtime/city.hdr
echo "$hdr  runtime/city.hdr" | sha256sum -c -
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf runtime/demo.ttf
(
    export HOME="$demo/home" XDG_DATA_HOME="$demo/home/data" XDG_CACHE_HOME="$demo/home/cache" XDG_CONFIG_HOME="$demo/home/config"
    (cd office && pnpm install --ignore-scripts --frozen-lockfile --registry=https://registry.npmjs.org)
    for dir in claw3d fonts; do (cd "$dir" && npm ci --ignore-scripts --no-audit --no-fund); done
)
./sandbox office
python3 patch.py
./sandbox build
DEMO_DIR="$demo" "$caddy" validate --config Caddyfile
install -m 600 agenthub-visual-{web,claw}.service "$units/"
ln -s "$demo/control" "$bin/agenthub-visuals"
systemctl --user daemon-reload
./control start
check
