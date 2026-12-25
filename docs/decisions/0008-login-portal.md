# ADR-0008　Authelia 和 Google 共用登录首页

每次访问公网首页都先选择入口，包括已有有效会话时。选择认证方式后可复用有效会话，进入聊天或[可选工作台](../office.md)。受保护的深链接仍保留原有回跳。

同一个 HTTPS 域名的 `/` 和 `/login` 展示两种登录选择。用户仍只需要浏览器。网页不加载外部脚本或字体。主机上的 Codex、工作区、对话记录和既有设备配对保持原样。

~~~text
浏览器 → Tailscale Funnel :443 → Caddy 127.0.0.1:47444
                                 ├─ Authelia 127.0.0.1:47445 验证通过 → OpenClaw :47357
                                 └─ oauth2-proxy 127.0.0.1:47443 验证 Google → OpenClaw :47357
~~~

部署主机可收藏 本机快捷入口 `http://127.0.0.1:47444/`，它跳转到同一 HTTPS 域名的 `/login/resume`。Caddy 用 [Authelia](https://www.authelia.com/integration/proxies/caddy/) 或 [OAuth2 Proxy](https://oauth2-proxy.github.io/oauth2-proxy/features/endpoints/) 验证当前浏览器的会话。有效时直达受保护的工作台或聊天，未登录、过期或未完成双因素时返回 `/login`。保留当前选择的身份，验证失败时不自动换账号。本机入口没有额外认证权限。此入口需要 HTTPS 站点可达。其他设备请直接使用 HTTPS 域名。启用代理登录后，直连 `47357` 能加载页面，但浏览器缺少代理提供的身份信息，网关会拒绝连接。

## 身份与权限

- 本地路径使用独立用户名 `agenthub`、随机密码和验证器动态码。Authelia 默认拒绝访问，只放行指定域名的这一个账号。采用 Argon2id 保存密码摘要。按账号和 IP 限制登录尝试，两分钟内失败五次暂停十分钟。会话闲置 30 分钟或总计 1 小时失效。已连接的 WebSocket 可能继续保持。
- Caddy 根据选择设置的 Cookie 只负责分流。它清理外部身份头，用 [forward_auth](https://caddyserver.com/docs/caddyfile/directives/forward_auth) 校验本地请求。仅在 Authelia 返回成功且用户匹配时转发。向网关传递单独的身份 `agenthub-local`，限制为读取、写入、审批和问题处理。与 Google 共用同一台网关和数据，不适合在相互不信任的用户间隔离工作区。
- Google 路径继续使用 [ADR-0007](0007-google-sso.md) 的单邮箱校验和会话授权。跨设备管理请走 Google。本地用户没有会话管理员授权，不能指望它收到所有其他设备的审批。两个入口沿用同一浏览器来源和设备身份。原有设备权限保留。
- 首页始终显示两个按钮。切换路径会影响同一浏览器配置下的新请求，返回首页不会登出或关闭旧连接。切换账号时先关闭原会话，测试不同身份可分开用浏览器配置或隐私窗口。不要在公用终端保存凭据。
- 网关、认证代理和 Caddy 只监听本机回环。与原方案一致，信任能连到网关的本机进程。保护 Ubuntu 用户及其私有目录。配置、数据库、绑定二维码和初始密码均保存在 Git 外，禁止将私有目录作为网页目录。

## 选择入口和返回

Authelia 密码和动态码页顶部保留返回选择、Authelia、Google 与 Ubuntu 本机入口。Google 在新标签页打开，原标签页保留。返回选择不会注销会话。只有部署主机可使用回环快捷入口。

[Authelia 原生静态资源覆盖](https://www.authelia.com/reference/guides/server-asset-overrides/)提供图标、标志和翻译。此部署由 Caddy 对 4.39.28 的公开入口模块加载额外导航，按原路径加固定查询参数载入原模块。导航独立于表单，保留原 CSP 和认证 API。升级 Authelia 时先核对 HTML 中的脚本 URL，并在隔离环境验证延迟加载、二次验证和回跳。

### 已有 P2.2 标准工作台升级

先运行 `python3 checks/office_routes_test.py` 与 `python3 checks/portal_browser_test.py`。后者使用临时 HTTPS 服务、独立 Authelia 数据库、测试账号和模拟工作台，需要本机 Chrome、OpenSSL 与演示环境的 Playwright。使用 `python3 scripts/upgrade_login.py` 验证标准旧版本，追加 `--apply` 切换。保存输出的私有目录，Caddy 及其 Funnel 路由会短暂重启。已修改的门户需先人工比对。回退时只恢复该次的入口文件。

~~~bash
python3 scripts/upgrade_login.py --rollback "$LOGIN_BACKUP" --apply
~~~

## 登录成功后返回聊天

本地入口 `/login/local` 设置分流偏好后先访问受保护的 `/chat/main`。已有双因素会话可直接进入聊天。需要验证时，Authelia 根据本次请求生成带有 `rd` 的登录链接，完成验证后回到同一 HTTPS 域名的聊天页。

Authelia 可以在浏览器内切到动态码页，不再请求服务器。为避免已登录用户停在“已认证”，Caddy 在首次打开 `/authelia`、`/authelia/` 或动态码页时就检查回跳目标。缺少 `rd` 时重新走 `/login/local`。已有目标时补齐末尾斜杠会保留完整查询参数，由 Authelia 判断目标是否可用。

如果页面停在“已认证”，从首页重新选择本地入口。若 OpenClaw 提示“此 Gateway 需要令牌”，先核对当前身份和网关连接日志。出现 `device_token_mismatch` 时可先重新打开同一登录入口，检查身份菜单是否显示“已连接”。不要把维护密码、Google 登录凭据或动态码填进网关密钥框。

## 初始化

已验证的起点是使用单个 Google 账号的 [Google 登录](0007-google-sso.md)，用户级 Linux x86_64 服务。下面假定该邮箱已有会话管理员权限。如未启用，检查命令去掉 `--session-admin`，本流程不会添加管理员权限。按顺序确认成功再继续。

~~~bash
python3 checks/google_sso.py --session-admin
bash scripts/install-portal.sh
python3 scripts/prepare-portal.py
systemctl --user start agenthub-authelia.service agenthub-caddy.service
systemctl --user is-active agenthub-authelia.service agenthub-caddy.service
~~~

安装脚本校验固定版本的官方归档，不需要 sudo。准备脚本遇到已存在的目录会停止。首次登录时，在可信主机上查看 `~/.config/agenthub-portal/password`，使用验证器扫描 `~/.config/agenthub-portal/enroll.png`，选择 Authelia 并输入用户名、密码、六位动态码。二维码包含可重复使用的密钥，必须保密。绑定成功后，妥善分开保存密码和验证器恢复资料。不要在聊天里粘贴或上传这些文件。通知使用本地私有文件，不依赖邮件服务。密码重置入口关闭。

## 切换与验证

先验证本机首页和两个身份提供方，随后只更新网关身份白名单。切换前等在途任务结束，浏览器会短暂断线。独立的 Google 验证服务继续运行，旧 Google 发布服务释放公网 443。

~~~bash
dir="$HOME/.config/agenthub-portal"
openclaw --profile agenthub config set --batch-file "$dir/enable.json"
openclaw --profile agenthub config validate
systemctl --user stop agenthub-google-funnel.service
systemctl --user start agenthub-portal-funnel.service
python3 checks/google_sso.py --portal --session-admin
python3 checks/web_gateway.py
systemctl --user disable agenthub-google-funnel.service
systemctl --user enable agenthub-authelia.service agenthub-caddy.service agenthub-portal-funnel.service
~~~

公开检查验证首页、两个跳转、Google 回调地址、匿名访问限制和本地配置。完整登录验收需要分别打开两个入口，确认聊天已连接。更新首页时只将 `templates/portal/index.html` 安装到私有目录下的 `www/index.html`，权限 600。Caddy 不需重启。切勿把整个私有目录复制到 www。

## 暂停和回滚

紧急关闭公网时只执行第一段，检查已没有发布路由。

~~~bash
systemctl --user disable --now agenthub-portal-funnel.service
agenthub-ts funnel status --json
~~~

如需恢复 Google 单登录，先确认没有其他白名单变更。以下操作仅恢复原邮箱白名单，不清除数据库或撤销设备。

~~~bash
openclaw --profile agenthub config set --batch-file "$HOME/.config/agenthub-portal/rollback.json"
openclaw --profile agenthub config validate
systemctl --user disable --now agenthub-caddy.service agenthub-authelia.service
systemctl --user enable --now agenthub-google-funnel.service
python3 checks/google_sso.py --session-admin
~~~

参考 [Authelia 与 Caddy 集成](https://www.authelia.com/integration/proxies/caddy/)、[Authelia 会话](https://www.authelia.com/configuration/session/introduction/) 和 [OpenClaw 代理身份](https://docs.openclaw.ai/gateway/trusted-proxy-auth)。
