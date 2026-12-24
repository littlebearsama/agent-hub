#!/usr/bin/env bash
# Run from a checked-out tree. Never publish an ingress or replace a user profile.
set -euo pipefail
umask 077
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
cd "$root"
mode=${1:---local}
case "$mode" in
    --local|--local-only|--check|--skill-only) ;;
    -h|--help) echo 'bash install.sh [--local | --local-only | --skill-only | --check]'; exit 0 ;;
    *) echo '未知选项，请使用 --help' >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || exit 2
fail() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 && "$HOME" == /* ]] || fail '请用有独立主目录的普通用户运行，无需 sudo。'
skill="$HOME/.agents/skills/agenthub-setup"
source_dir="$root/skills/agenthub-setup"
[[ -f "$source_dir/SKILL.md" ]] || fail '缺少 Skill，请使用完整的 AgentHub 仓库。'
if [[ "$mode" != --check && "$mode" != --local-only ]]; then
    if [[ -e "$skill" || -L "$skill" ]]; then
        [[ "$skill" -ef "$source_dir" ]] || fail "已有同名 Skill，已保留 $skill。请从原仓库运行。"
    else
        mkdir -p "$(dirname "$skill")"
        ln -sT "$source_dir" "$skill"
    fi
    echo '已注册 $agenthub-setup。请保留当前仓库目录。'
fi
if [[ "$mode" == --skill-only ]]; then exit 0; fi
[[ $(uname -sm) == 'Linux x86_64' ]] || fail '本机部署要求 Linux x86_64。其他平台可使用浏览器访问。'
export PATH="$HOME/.local/bin:$PATH"
for tool in python3 git curl tar xz sha256sum systemctl ss; do
    command -v "$tool" >/dev/null || fail "缺少 $tool，请先安装该依赖。"
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || fail '需要 Python 3.9 或更高版本。'
python3 checks/preflight.py
systemctl --user show-environment >/dev/null || fail '需要可用的 systemd 用户会话。'
profile="$HOME/.openclaw-agenthub"
unit=openclaw-gateway-agenthub.service
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
dropin="$units/$unit.d/20-agenthub-subscription.conf"
workspace="$(dirname "$root")/agent-hub-workspace"
unset OPENAI_API_KEY CODEX_API_KEY OPENAI_ADMIN_KEY
for var in OPENCLAW_HOME OPENCLAW_CONFIG_PATH OPENCLAW_STATE_DIR OPENCLAW_GATEWAY_PORT OPENCLAW_GATEWAY_TOKEN OPENCLAW_GATEWAY_PASSWORD OPENCLAW_PROFILE; do
    [[ -z "${!var:-}" ]] || fail "当前终端设置了 $var。请在干净的终端中安装，以免写入其他实例。"
done
if [[ -e "$profile" || -L "$profile" || -e "$units/$unit" || -e "$units/$unit.d" || -L "$units/$unit.d" ]] ||
    systemctl --user cat "$unit" >/dev/null 2>&1; then
    echo '已检测到 agenthub 配置或服务。保留原配置，只检查现有网关。'
    [[ ! -L "$profile" && -f "$profile/openclaw.json" ]] || fail '安装不完整，请检查 docs/install-linux.md。'
    python3 checks/web_gateway.py || fail '现有服务未通过检查，请用 $agenthub-setup 诊断，勿覆盖配置。'
    echo '已验证本机控制台 http://127.0.0.1:47357/'
    exit 0
fi
[[ -z "$(ss -H -ltn 'sport = :47357')" ]] || fail '47357 端口已占用，本机部署已停止。'
if [[ "$mode" == --check ]]; then
    echo '安装前环境检查通过。尚未安装或启动网关。'
    exit 0
fi
bash scripts/install-linux-x64.sh
runtime=$(dirname "$(readlink -f "$HOME/.local/bin/openclaw")")
if ! command -v codex >/dev/null; then
    # Keep the fallback Codex CLI separate from the OpenClaw npm prefix.
    prefix="$HOME/.local/opt/agenthub/codex-0.180.0"
    [[ ! -L "$prefix" && ! -e "$HOME/.local/bin/codex" && ! -L "$HOME/.local/bin/codex" ]] || fail '请先检查已有 Codex 链接。'
    if [[ ! -x "$prefix/bin/codex" ]]; then
        PATH="$runtime/bin:$PATH" "$runtime/bin/npm" install --global --prefix "$prefix" \
            --registry=https://registry.npmjs.org --ignore-scripts --no-audit --no-fund @openai/codex@0.180.0
    fi
    # npm uses /usr/bin/env node. Pin the interpreter without changing the system PATH.
    ( set -C; cat > "$HOME/.local/bin/codex" <<WRAPPER
#!/usr/bin/env bash
exec $(printf '%q' "$runtime/bin/node") $(printf '%q' "$prefix/bin/codex") "\$@"
WRAPPER
    )
    chmod 700 "$HOME/.local/bin/codex"
fi
codex --version
chatgpt_login() { codex login status 2>&1 | grep -qi 'logged in using ChatGPT'; }
if ! chatgpt_login; then
    if codex login status >/dev/null 2>&1; then
        fail '现有 Codex 登录并非 ChatGPT，已保留。请自行切换后重新运行。'
    fi
    [[ -t 0 && -t 1 ]] || fail '请在主机终端运行 ~/.local/bin/codex login（或已有的 codex login），完成后重跑安装。'
    echo '请在主机浏览器完成自己的 ChatGPT 登录。'
    codex login
    chatgpt_login || fail '未检测到 ChatGPT 登录，未配置网关。'
fi
if [[ ! -e "$workspace" && ! -L "$workspace" ]]; then
    bash scripts/init-workspace.sh
else
    echo '保留已有工作区路径，不加载或改写其中的内容。'
fi
mkdir -m 700 "$profile"
claw=(openclaw --profile agenthub)
"${claw[@]}" plugins install --no-enable --pin npm:@openclaw/codex@2026.12.19
"${claw[@]}" config set --batch-file templates/subscription.batch.json --dry-run
"${claw[@]}" config set --batch-file templates/subscription.batch.json
"${claw[@]}" doctor --generate-gateway-token --non-interactive >/dev/null
"${claw[@]}" config validate
mkdir -p "$units/$unit.d"
( set -C; cat templates/agenthub-subscription.conf > "$dropin" )
systemctl --user daemon-reload
"${claw[@]}" gateway install --runtime node --runtime-path "$runtime/bin/node" --port 47357
curl -qfsS --noproxy '*' --retry 45 --retry-all-errors --retry-delay 2 --max-time 3 \
    -o /dev/null http://127.0.0.1:47357/readyz 2>/dev/null || fail '网关尚未就绪，请检查 docs/web-service.md。'
python3 checks/web_gateway.py
echo '本机服务已就绪。首次配对请在主机终端运行 ~/.local/bin/openclaw --profile agenthub dashboard'
