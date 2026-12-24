# ADR-0007　Funnel 公网入口使用 Google 单点登录

> 本文描述 Google 单入口。启用 [双登录首页](0008-login-portal.md) 后，请按新文档检查服务、停用公网和回滚。

沿用 [ADR-0006](0006-tailscale-funnel.md) 的用户态 Tailscale 节点、域名、HTTPS 证书和公网 443。把登录放在 OpenClaw 前面，个人终端只需浏览器。主机继续使用既有的 Codex 登录。Google 登录不改变模型、订阅或 API 设置。

~~~text
终端浏览器 → Funnel HTTPS 443 → oauth2-proxy 127.0.0.1:47443
                                 ↕ Google OIDC
                                 → OpenClaw 127.0.0.1:47357
~~~

## 访问和信任

- 任何人都能打开登录页。选择 Google 登录后，代理验证身份和邮箱，网关再次匹配邮箱。只允许一个主邮箱。Google 测试用户列表只用于设置应用受众，授权由主机落实。仅请求 `openid email`，不申请 Gmail 或 Drive 访问。
- 登录代理覆盖 `X-Forwarded-Email`。网关只接受来自 IPv4 回环的代理，要求有效的转发地址、协议和允许的来源。不要将回环端口暴露到局域网或让其他代理直达网关。启用 `allowLoopback` 也会信任本机能连接网关的进程，仅适用于受信任的个人主机。
- 登录后新浏览器自动配对，可查看、写入、回答问题和审批。任务审批仍由人决定。自动配对权限不含管理和设备授权。既有配对保留原权限，设备范围不能限制同一身份在所有 HTTP 接口的权限。按主机所有者权限保护该 Google 账号，建议启用两步验证或通行密钥。
- 代理设置 Secure、HttpOnly、SameSite=Lax 的主机 Cookie，期限一小时。访问同一站点的 `/oauth2/sign_out` 可清除登录 Cookie，然后关闭所有该站点标签页。退出不会撤销设备或登出 Google，已建立的 WebSocket 可能继续保持。设备丢失时先停止发布，再撤销相关设备，并检查 Google 登录会话。
- 维护密码仍使用原私有文件引用，用于本机直连。旧公网密码无法通过 Google 登录页。管理命令始终加 `--profile agenthub`。

## 在另一台主机部署

先完成密码版 Funnel 的验收。下列步骤针对 Linux x86_64、用户级 systemd 和仓库指定的 OpenClaw 版本。主机及浏览器需能访问 Google。请在没有待处理操作时切换，逐段确认成功再继续。

1. 在 [Google Auth Platform](https://console.cloud.google.com/auth/clients) 建立自己的项目。配置外部测试应用和自己的支持邮箱，添加本人为测试用户。创建专用 Web 客户端，唯一重定向地址为节点的 HTTPS 源站加 `/oauth2/callback`。节点名取自 `agenthub-ts status --json` 的 Self.DNSName，去掉末尾的点。不填 JavaScript 来源。
2. 将下载的 Web 客户端 JSON 保存到自己主目录下的私有目录，权限 600。密钥、账号、路由地址、备份均不进 Git。生成配置的脚本拒绝覆盖已有目录。
3. 先在本机验证登录代理。安装脚本校验 [oauth2-proxy v7.15.6](https://github.com/oauth2-proxy/oauth2-proxy/releases/tag/v7.15.6) 归档，支持把已下载的同一归档作为参数传入。示例中的路径和邮箱按本机替换。

~~~bash
python3 checks/tailscale_funnel.py
bash scripts/install-google-sso.sh
python3 checks/google_sso_test.py
python3 scripts/prepare-google-sso.py "$HOME/.config/agenthub-google-import/client.json" --email owner@example.com
systemctl --user start agenthub-google.service
curl -qfsS --noproxy '*' http://127.0.0.1:47443/ready
~~~

4. 仅在上一步成功后备份、释放托管路由并切换。用完整认证对象保留本机密码引用。本版 CLI 单设 `gateway.auth.mode` 会移除该引用。

~~~bash
d="$HOME/.config/agenthub-google"
(umask 077 && set -C && cat "$HOME/.openclaw-agenthub/openclaw.json" > "$d/funnel-before.json")
systemctl --user stop openclaw-gateway-agenthub.service
agenthub-ts funnel status --json
~~~

确认备份成功且无剩余路由。新模式由独立用户服务持有前台路由，OpenClaw 自带的 Tailscale 发布模式必须关闭。

~~~bash
openclaw --profile agenthub config set --batch-file "$d/gateway.batch.json"
openclaw --profile agenthub config validate
systemctl --user start openclaw-gateway-agenthub.service
curl -qfsS --noproxy '*' --retry 25 --retry-all-errors --retry-delay 2 http://127.0.0.1:47357/readyz
python3 checks/web_gateway.py
~~~

5. 本机 RPC 正常后把公网 443 指向登录代理。确认匿名请求看不到控制台，再启用自启动。

~~~bash
systemctl --user start agenthub-google-funnel.service
python3 checks/google_sso.py
systemctl --user enable agenthub-google.service agenthub-google-funnel.service
~~~

用浏览器验证指定账号能进入历史会话、连接网关。用其他账号验证拒绝时不要把该账号加入白名单。另用新终端验证跨网登录和模拟审批。测试命令 `python3 checks/web_gateway.py --request deny` 只发起一次无执行器的模拟请求，需在浏览器拒绝。

`operator.approvals` 不保证能处理其他设备的全部请求。请求方、明确指定的审批设备和管理员的可见范围不同。主机 CLI 直接发起的模拟请求可能返回 `no-route / deny`，表示没有合格的在线接收者，系统拒绝了请求。只有记录为 `user / deny` 才表示人工拒绝通过。不要把管理员权限加入新设备自动配对列表。

## 可选的跨设备审批

默认安装不授予会话管理员权限。若主机所有者需要在自己的浏览器接收主机 CLI 发起的审批，并接受管理网关配置和设备的权限，可在第 3 步的准备命令和第 5 步的检查命令中都加 `--session-admin`。授权只使用白名单中的唯一邮箱，写入 `gateway.auth.identityScopes`。每个以该账号通过代理登录的连接都会获得权限。新设备持久授权仍然只有原来的四项。既有管理员配对需另行管理。

本实例在启用前收到 `no-route / deny`。启用后重新加载控制台，主机 CLI 发出三次模拟审批，网关记录两次 `user / allow-once` 和一次 `user / deny`。按审批记录中的设备标识核对，处理请求的控制台设备没有持久管理员权限。前后所有设备的权限列表一致。该测试覆盖主机 CLI 与浏览器之间的投递和回执，未验证异地网络或离线推送。

撤销时，仅在确认授权表只有本次单一邮箱授权后，运行 `openclaw --profile agenthub config unset gateway.auth.identityScopes`。同时移除私有 `gateway.batch.json` 里 `gateway.auth` 对象的同一字段，避免重放旧配置。重新连接后执行 `python3 checks/google_sso.py` 验证普通模式。撤销身份授权不会撤销原有管理员设备。

## 停止公网或回滚

先执行以下命令，确认没有 AllowFunnel。紧急停用时不要重新启用旧入口。

~~~bash
systemctl --user disable --now agenthub-google-funnel.service agenthub-google.service
agenthub-ts funnel status --json
~~~

需要恢复密码版公网时先核对备份与当前配置。若切换后没有其他变更，停掉网关，用权限 600 的私有备份恢复配置。若有其他变更，只恢复本次涉及的网关字段。启动网关将重新公开密码版入口。备份不会撤销设备授权。

~~~bash
systemctl --user stop openclaw-gateway-agenthub.service
install -m 600 "$HOME/.config/agenthub-google/funnel-before.json" "$HOME/.openclaw-agenthub/openclaw.json"
openclaw --profile agenthub config validate
systemctl --user start openclaw-gateway-agenthub.service
~~~

等待就绪后运行 `python3 checks/web_gateway.py` 和 `python3 checks/tailscale_funnel.py`。彻底退役时单独处理 Google 客户端和本机密钥。

参考 [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)、[OpenClaw 代理认证与自动配对](https://docs.openclaw.ai/gateway/trusted-proxy-auth) 和 [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)。
