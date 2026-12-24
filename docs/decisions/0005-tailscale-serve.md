# ADR-0005　单用户远程访问改用 Tailscale Serve

本次部署取代 [ADR-0004](0004-cloudflare-access.md) 中的 Cloudflare 入口。不购买域名，保留旧方案的通用文件和停用状态。只向同一所有者授权的设备提供私有 HTTPS 入口。远端需要加入该私有网络，Codex 仍在主机登录。

## 第一步，建立独立节点

适用于无法使用 sudo 的 Ubuntu x86_64。安装脚本校验官方稳定包，安装独立命令 agenthub-ts 和 systemd 用户服务。不会接管已有的系统级 tailscaled，不修改主机 DNS 和路由。节点状态保存在用户私有目录，禁止提交到 Git。关闭日志上传后无法使用依赖上传日志的厂商诊断。未开启用户常驻时，最后一次系统登录结束可能导致断连。

在平台仓库根目录执行。新节点默认先关闭入站连接。已有节点先查看状态，避免重复注册。

```bash
bash scripts/install-tailscale.sh
systemctl --user start agenthub-tailscaled.service
agenthub-ts up --hostname=agenthub --shields-up --accept-dns=false --accept-routes=false --ssh=false --timeout=15m
python3 checks/tailscale_ready.py
```

只在本人浏览器打开一次性登录入口，选择自己的私人网络。预检返回 2 表示还未达到 Running，返回 0 表示已登录且仍在隔离阶段。脚本仅用于上线前，不能代替远端验收。

## 第二步，限制访问后再上线

用户态网络可能把未被 Serve 接管的流量转发到本机回环服务。保持 shields-up，直到核对目标网络所有有效授权。新网络的默认允许全部规则会使额外的限制规则失效。仅允许本人受信设备访问专用节点的 HTTPS 端口，不随意改动既有网络其他设备的授权。避免在 Serve 下线后将相同端口留给其他本机服务。参阅 [Tailscale 访问规则](https://tailscale.com/docs/reference/examples/acls)。

核对 MagicDNS 和 HTTPS。申请证书会将节点完整 DNS 名写入[证书透明度公开日志](https://tailscale.com/docs/how-to/set-up-https-certificates)，所以使用通用节点名。保持 OpenClaw 监听回环地址，启用私有 [Serve](https://docs.openclaw.ai/gateway/tailscale)，保留令牌及设备配对，关闭基于 Tailscale 身份头的免令牌认证。禁止开启公网 Funnel。登录或策略尚未就绪时不改网关启动参数。

上线后从另一台授权设备测试 HTTPS、WebSocket、历史消息和模拟拒绝。关闭远程访问时先执行 `agenthub-ts set --shields-up=true`，撤回 Serve 配置后停用专用服务。删除本机状态前先在管理台撤销设备。

## 登录后的上线准备

将节点注册到自己的私人网络之后，在管理台核对用户、设备和全网策略。单设备新网络可以把默认全通授权替换为下列单条 grant。将示例邮箱与地址换成本人和目标节点的信息。现有多人网络需保留无关授权，核对所有可叠加规则。仅增加此规则无法收窄已有的全通授权。

```json
{
  "grants": [
    {"src": ["owner@example.com"], "dst": ["100.64.0.1"], "ip": ["tcp:443"]}
  ]
}
```

确认启用 HTTPS 后，在仍然禁止入站且没有已有 Serve 路由的情况下运行以下检查。端口检查覆盖节点收到的 IPv4、IPv6 规则，不验证账号归属。若尚无匹配设备，规则可能未下发，先添加本人终端再验证。单独的 MCP Apps 隔离端口未授权，依赖它的组件可能不可用。

```bash
python3 checks/tailscale_ready.py
python3 checks/tailscale_policy.py
openclaw --profile agenthub config set --batch-file templates/tailscale-serve.batch.json --dry-run
```

检查通过后，首次运行 `python3 scripts/prepare-tailscale-serve.py` 生成网关专用 systemd 配置。脚本只准备命令搜索路径和服务顺序，不修改 OpenClaw 或防火墙。网关软件升级或重装后要核对该配置中的 PATH 是否仍匹配。私有 CLI 通过 agenthub-ts 连接专用用户套接字。实际启用前要备份网关配置并确认无进行中的任务。先在入站关闭状态验证托管路由和本机网关，再接受远端连接。若网关启动失败，恢复原配置并移走本次生成的 30-agenthub-serve.conf，执行 daemon-reload 后重启网关。

## 托管 Serve 启用与复验

完成上述准备后，记录备份路径。配置生效和服务重启会短暂中断连接。以下命令分段执行，失败时停止并保持入站关闭。

```bash
umask 077
profile="$HOME/.openclaw-agenthub"
mkdir -p "$profile/backups"
backup=$(mktemp "$profile/backups/before-serve.XXXXXXXX")
cp "$profile/openclaw.json" "$backup"
printf '%s\n' "$backup"
systemctl --user enable agenthub-tailscaled.service
openclaw --profile agenthub config set --batch-file templates/tailscale-serve.batch.json
openclaw --profile agenthub config validate
systemctl --user restart openclaw-gateway-agenthub.service
```

等待网关就绪及 Tailscale 完成 HTTPS 签发。查看 `agenthub-ts serve status --json` 的 Foreground。托管路由由网关进程持有，普通文本状态可能显示 No serve config。内置入口会转发到专用的动态回环端口，普通本机入口保留。核实策略、HTTPS 和 WebSocket，确认宿主机 443 没有其他监听服务。只有上述检查成功后方可接受入站。

```bash
python3 checks/web_gateway.py
python3 checks/tailscale_serve.py
ss -Hlnt 'sport = :443'
```

```bash
agenthub-ts set --shields-up=false
python3 checks/tailscale_serve.py
```

检查脚本通过节点自己的拨号器验证证书链、域名、网页及 WebSocket 升级。它不代表另一台设备已经通过路由、配对和审批验收。若有意修改私有网络授权，先恢复 shields-up，再检查端口，避免用户态模式将本机其他服务转发给新设备。

在自己的第二台设备安装 Tailscale 并加入同一网络，用移动数据或另一条网络访问管理台显示的节点完整 HTTPS 地址。首次在可信浏览器选择 Pair this browser，在网关主机终端手动执行网页显示的配对命令，核对浏览器 ID 后批准。配对会授予管理权限，不转发配对码和命令。详见[官方配对说明](https://docs.openclaw.ai/web/control-ui/connect-and-pair)。最后检查历史和模拟审批。用户态主机自身的普通浏览器仍用本机回环地址。
