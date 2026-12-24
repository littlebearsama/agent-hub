# 远程访问 AgentHub

先确认[本机服务](web-service.md)正常。以下流程适用于已托管域名、已开启 Zero Trust 的 Cloudflare 账户与 Ubuntu x86_64 普通用户。使用全新子域名，避免影响现有记录。不要把密码、认证链接、证书或任何令牌复制到聊天、仓库或工单。

## 安装与离线验证

从平台目录运行。需要 systemd 用户服务、Python 3.9+、python3-yaml、curl 和 sha256sum。安装程序只新增文件，遇到已有不同版本时停止。升级前请先核对已有文件及版本。

```bash
bash scripts/install-cloudflared.sh
python3 checks/cloudflare_test.py
python3 checks/web_gateway.py
```

## 先保护整个主机名

按 [Access 自托管应用指南](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/)创建 Self-hosted 应用。使用计划中的完整主机名，路径留空，覆盖所有路径。只允许指定的本人邮箱，可使用一次性邮箱验证码。检查没有更具体路径、Everyone、Bypass 或其他放行策略。记下团队短名和应用 AUD。确认 Cloudflare 支持 WebSocket 转发。不缓存控制台及其 API 响应。

## 创建专用命名隧道

使用 [cloudflared 本机管理流程](https://developers.cloudflare.com/tunnel/advanced/local-management/create-local-tunnel/)。在本机浏览器登录并选择域名所属区域。管理证书权限较大，仅用于管理，运行服务只需专属隧道凭据。已有证书时先核对其归属。以下命令应在同一个终端分段运行，任何错误均先停止。不要覆盖已存在的隧道或 DNS 记录。

```bash
umask 077
dir="$HOME/.config/agenthub-cloudflare"
read -rp '完整子域名 ' host
read -rp '团队短名 ' team
read -rp '应用 AUD ' aud
cloudflared tunnel login
cloudflared tunnel create --credentials-file "$dir/tunnel.json" agenthub
python3 scripts/cloudflare.py create "$host" "$team" "$aud"
cloudflared tunnel --config "$dir/config.yml" ingress validate
```

核对 OpenClaw 原有的 controlUi 设置，保留认证和现有本机入口。对仓库基线配置，可在备份后按如下方式增加确切来源。现有自定义来源需要单独合并和评审。配置更新可能使会话短暂断开。

```bash
origins=$(python3 -c 'import json,sys; print(json.dumps(["http://127.0.0.1:47357","http://localhost:47357","http://[::1]:47357","https://"+sys.argv[1]]))' "$host")
openclaw --profile agenthub config set gateway.controlUi.allowedOrigins "$origins" --strict-json --dry-run
openclaw --profile agenthub config set gateway.controlUi.allowedOrigins "$origins" --strict-json
openclaw --profile agenthub config validate
python3 scripts/cloudflare.py check
python3 checks/web_gateway.py
```

## 上线与验收

先确保 Access 策略完整、域名未被他用。先添加专用隧道的 DNS，隧道保持停止。使用无登录态浏览器分别访问根路径和目标会话路径，确认都出现预期团队的 Access 登录页。遇到普通 404、证书错误或其他应用时暂停核查。仅在完成以上确认后启动服务。

```bash
cloudflared tunnel route dns agenthub "$host"
```

```bash
systemctl --user start agenthub-cloudflared.service
systemctl --user is-active agenthub-cloudflared.service
```

再次检查未认证访问受到拦截。允许的邮箱完成 Access 验证后，在受信任的设备上完成 OpenClaw 认证与配对。核对设备后再批准。确认历史消息、WebSocket 重连和一次模拟拒绝，最后启用自启动。

```bash
python3 checks/web_gateway.py --request deny
systemctl --user enable agenthub-cloudflared.service
```

## 撤回

先用 `systemctl --user disable --now agenthub-cloudflared.service` 断开，再撤销专用 DNS 和隧道。恢复原来的来源设置并复验本机网关。确认外部路由已撤回后再移除 Access 应用。凭据和设备配对需分别撤销。不要在还有公网路由时先删除 Access 策略。
