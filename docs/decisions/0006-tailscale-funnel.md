# ADR-0006　用 Tailscale Funnel 发布浏览器入口

> 本文描述密码版入口。使用 [Google 登录](0007-google-sso.md) 后，关闭公网需停止独立的发布服务，按新文档操作。

本实例沿用 [ADR-0005](0005-tailscale-serve.md) 的用户态节点、MagicDNS、HTTPS、回环网关和私网授权。公网入口改为 OpenClaw 托管的 Funnel，只使用 443。使用者可以在未加入私网的设备上用 HTTPS 打开控制台。无需另购域名，主机休眠、停止网关或用户服务退出都会中断访问。

## 访问边界

- [Funnel](https://tailscale.com/docs/features/tailscale-funnel) 的发布权限由 Tailscale 的 nodeAttrs 控制。目标只填所有者账户，该账户下的节点有资格发布。仅在 AgentHub 主机实际启用 Funnel。私网 grants 只管私网连接。任何人均可打开公开登录页，公网访客没有 Google 邮箱白名单。
- [OpenClaw 托管 Funnel](https://docs.openclaw.ai/gateway/tailscale) 使用网关密码，保留设备身份检查与配对，禁止用 Tailscale 身份头免密登录。密码验证失败按来源和认证类型限速，每分钟 5 次失败后锁定 5 分钟，也适用于回环请求。不要在公共电脑上配对或转发设备配对码。已有浏览器可能需要重新连接。
- 网关配置只保存文件引用。密码、原配置备份与个人账号均不进 Git。使用者应保护主机账号和备份。私有文件权限不能阻止以同一 Linux 用户运行的进程读取文件。
- 隧道模式切换期间本机网关会短暂重启。保持回环监听，不开放本机端口，不使用手动后台路由。公网 443 与私网 443 不能由两个独立服务同时占用。

## 从私有 Serve 迁移

只适用于已经通过私网验收的新部署。先确认本机无待批任务，使用 Tailscale 管理台为指定发布者单独配置 funnel 属性，保留已有私网授权。核实当前授权后，在平台仓库根目录分段执行。每一步都需成功，已有目录应保留并核对，禁止覆盖密码或回滚文件。

```bash
python3 checks/tailscale_serve.py
umask 077
dir="$HOME/.config/agenthub-funnel"
mkdir -m 700 "$dir"
install -m 600 "$HOME/.openclaw-agenthub/openclaw.json" "$dir/serve-before.json"
python3 - <<'PY'
import secrets
from pathlib import Path
with (Path.home()/'.config/agenthub-funnel/password').open('x') as f:
    print(secrets.token_urlsafe(30), file=f)
PY
openclaw --profile agenthub config set --batch-file templates/tailscale-funnel-auth.batch.json --dry-run
openclaw --profile agenthub config set --batch-file templates/tailscale-funnel-auth.batch.json
openclaw --profile agenthub config validate
systemctl --user restart openclaw-gateway-agenthub.service
```

网关就绪后运行 `python3 checks/web_gateway.py` 验证命令行密码认证。确认配置中的 token 已移除，认证模式为 password，文件引用可用，远端设备身份检查与限速已生效。确认要将登录页公开后再继续。

```bash
openclaw --profile agenthub config set gateway.tailscale.mode '"funnel"' --strict-json
openclaw --profile agenthub config validate
systemctl --user restart openclaw-gateway-agenthub.service
```

等待就绪后执行以下验收。路由由网关托管，需查看 JSON 中的 Foreground 和 AllowFunnel；普通文本输出可能不显示前台路由。

```bash
agenthub-ts funnel status --json
python3 checks/web_gateway.py
python3 checks/tailscale_funnel.py
```

第三条检查通过系统解析器和普通网络直连 HTTPS，不使用浏览器代理。DNS 刚变更时，可以使用当时公共 DNS 返回的中继地址作为 `--relay-ip` 参数来区分 DNS 和服务问题。保留 TLS 主机名校验，禁止固定 IP。WebSocket 101 仅验证握手。还应从外部浏览器验证登录、配对、历史和审批。使用本人主机终端查看密码，切勿将输出发到聊天中。

## 撤回公网访问

紧急情形先执行 `systemctl --user stop openclaw-gateway-agenthub.service` 释放托管路由，核实 `agenthub-ts funnel status --json` 已无公开路由。随后在管理台移除本次新增的 funnel 属性，保留其他授权。不要仅依赖私网 grants 阻止公网访问。

切回私网并保留新密码时，执行以下命令。若要完全恢复旧令牌，需先比较迁移前后的配置，只恢复相关认证字段，避免覆盖其他更改。

```bash
openclaw --profile agenthub config set gateway.tailscale.mode '"serve"' --strict-json
openclaw --profile agenthub config validate
systemctl --user restart openclaw-gateway-agenthub.service
```

确认 AllowFunnel 已清除，再核对本地网页、私网路由及用户授权。已配对设备的授权需独立管理。
