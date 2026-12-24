# 本机 Web 控制中心

## 日常使用

已配对的浏览器可打开 本机控制台 `http://127.0.0.1:47357/`。新浏览器在主机终端运行 `openclaw --profile agenthub dashboard`。只在自己的可信浏览器操作，这个命令会配对所有者设备。不要转发配对链接、令牌或终端输出。参考[官方说明](https://docs.openclaw.ai/cli/dashboard)。

服务名为 `openclaw-gateway-agenthub.service`。用户登录后自动启动，关闭终端和网页不会停止服务。未开启 lingering，退出最后一个系统登录会话后服务可能停止。回环地址只在本机可用。

```bash
python3 checks/web_gateway.py
systemctl --user status openclaw-gateway-agenthub.service --no-pager
systemctl --user restart openclaw-gateway-agenthub.service
```

重启会中断任务，先核实无在途操作。诊断时分别检查服务就绪、浏览器连接和模型调用。即使网关返回 200，Codex 仍可能因为本机代理没有传递给用户服务而报告 workspace routing discovery failed。日志和本地配置只在本机查看。

## 在另一台 Linux 主机复现

先完成[独立安装](install-linux.md)和[订阅设置](subscription.md)，结束试运行的前台网关。以下步骤用于本项目安装器创建的运行环境，端口 47357 为空闲端口。已有相同名称的服务先检查版本与配置。

1. 若 Codex 依赖当前终端的本机代理，在仓库根执行 `python3 scripts/service-proxy.py`。脚本只接受无账号密码的回环代理，首次创建用户私有的 `~/.openclaw-agenthub/agenthub-proxy.env`。不需要代理时跳过。代理变化时先把旧文件改名备份，再从已验证的终端重新生成。不要将文件提交到仓库。
2. 使用下面的命令，先配置服务覆盖项，再按[上游服务指南](https://docs.openclaw.ai/cli/gateway/service)安装。覆盖项限制服务继承的 API Key 并关闭局域网发现。请勿在其他加载的配置或插件中配置付费回退。

```bash
set -eu
unit=openclaw-gateway-agenthub.service
entry=$(readlink -f "$(command -v openclaw)")
test "$(basename "$entry")" = agenthub-openclaw
runtime="$(dirname "$entry")/bin/node"
test -x "$runtime"
dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit.d"
mkdir -p "$dir"
test ! -e "$dir/20-agenthub-subscription.conf"
install -m 600 templates/agenthub-subscription.conf "$dir/20-agenthub-subscription.conf"
systemctl --user daemon-reload
env -u OPENAI_API_KEY -u CODEX_API_KEY -u OPENAI_ADMIN_KEY openclaw --profile agenthub gateway install --runtime node --runtime-path "$runtime" --port 47357
```

3. 等待启动完成，执行 `python3 checks/web_gateway.py`。该脚本默认不生成模型请求或审批。配对自己的浏览器，确认页面显示已连接。新环境先创建或打开 agenthub-check 测试会话，再用下方步骤复验。

## 本地验收记录

- 2026-12-24 在 Ubuntu 22.04 验证了用户服务重启、页面自动重连、历史对话回读和回环监听。对应测试会话为 `agent:main:agenthub-check`。
- 保持 Web 页面在线，执行 `python3 checks/web_gateway.py --request deny`。核对页面上的随机标记与终端一致，再选拒绝。换用 `--request allow-once` 可验证仅允许一次。模拟操作只请求决定，没有执行器。脚本检查回执和审批历史，不会替用户点击按钮。
- 本次网页实际收到两种模拟决定，对应回执为 deny 与 allow-once。另通过 chat.send 向测试会话发送真实文件变更测试，网页收到原生 item/fileChange/requestApproval，请求被拒绝，测试文件没有创建，待批队列清空。
- 实测范围为同一台主机的 CLI 与已连接网页。未测试真实写入放行、其他物理设备、离线通知和跨端并发决定。页面关闭时不能依赖站内通知，无接收端时可能直接拒绝。

## 停用与回滚

临时停止用 `systemctl --user stop openclaw-gateway-agenthub.service`，恢复用 `systemctl --user start openclaw-gateway-agenthub.service`。若需移除服务，先确认无在途任务，再运行 `openclaw --profile agenthub gateway uninstall`。将本项目创建的覆盖文件和代理文件分别移出原位置，保存在用户私有目录，执行 `systemctl --user daemon-reload`。账号、已配对设备与历史会话的生命周期独立，移除服务不会自动撤销配对。
