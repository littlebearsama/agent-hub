#!/usr/bin/env bash
# Initialize a new sibling repository. Never merge into an existing directory.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd -P)
dest="$(dirname "$root")/agent-hub-workspace"
if [[ -e "$dest" || -L "$dest" ]]; then
    echo "工作区路径已存在，未写入任何文件。" >&2
    exit 1
fi
mkdir -m 700 -- "$dest"
git -C "$dest" init -b main
install -m 600 "$root/templates/workspace/gitignore" "$dest/.gitignore"
install -m 600 "$root/templates/workspace/manifest.yaml" "$dest/manifest.yaml"
install -m 600 "$root/templates/workspace/context.json" "$dest/context.json"
mkdir "$dest/local"
for folder in profile agents skills knowledge workflows policies memory; do
    mkdir "$dest/$folder"
    touch "$dest/$folder/.gitkeep"
done
cat > "$dest/README.md" <<'DOC'
# 我的 AgentHub 工作区

个人资料使用独立 Git 历史。目录约定见 manifest.yaml。新建时未配置远端。context.json 为空时不加载个人资料。
本机设备映射和运维记录放入被忽略的 local/。凭据、配对、日志和原始会话留在运行环境。
分享通用改进前请脱敏并独立评审。先检查暂存差异，再提交自己的工作区。
DOC
git -C "$dest" add -- .gitignore manifest.yaml README.md context.json */.gitkeep
git -C "$dest" check-ignore -q local/check.md
echo "已创建 $dest。请在该目录检查 git diff --cached 后进行首次提交。"
