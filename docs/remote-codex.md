# 远程 Codex 的代理与登录

## 先决定在哪台机器运行 Codex

| 运行方式 | 模型账号放在哪里 | 节点需要做什么 |
|---|---|---|
| [AgentHub 目标架构](decisions/0001-runtime.md) | 仅主控机登录 ChatGPT | 接受配对和执行授权，负责构建或测试。无需模型账号，也无需为模型调用开通代理 |
| 临时在远程机器独立运行 Codex CLI | 远程机器单独登录 | 先验证网络出口，再由账号本人完成登录。此模式会在远端保存登录状态 |

优先采用第一种。远程配对执行仍需独立验收。远程 CLI 的网络测试不能替代[双机验收 A1](../checks/acceptance.md)。

## 远程 CLI 如何使用笔记本代理

远程程序访问服务器的回环端口，SSH 将流量转发到笔记本的 HTTP 代理，再由该代理连接目标服务。两台机器的 `127.0.0.1` 分别指向各自的系统，端口号可以不同。

在笔记本设置三个变量后执行下列命令。`SSH_HOST` 是已核验主机身份的 SSH 目标，`REMOTE_PORT` 是远程空闲端口，`LAPTOP_PORT` 是本机 HTTP 代理端口。已有托管隧道时不要重复启动。

```bash
ssh -NT -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes \
  -o ServerAliveInterval=20 -o ServerAliveCountMax=3 \
  -R "127.0.0.1:${REMOTE_PORT:?}:127.0.0.1:${LAPTOP_PORT:?}" "${SSH_HOST:?}"
```

在远程终端将 `REMOTE_PORT` 设为同一个远程端口，再检查监听地址和请求路径。

```bash
ss -lnt "sport = :${REMOTE_PORT:?}"
export HTTPS_PROXY="http://127.0.0.1:$REMOTE_PORT"
export HTTP_PROXY="$HTTPS_PROXY" http_proxy="$HTTPS_PROXY" https_proxy="$HTTPS_PROXY"
export NO_PROXY="localhost,127.0.0.1,::1"
export no_proxy="$NO_PROXY"
for url in https://auth.openai.com/ https://chatgpt.com/; do
  curl -q -sS --connect-timeout 6 --max-time 12 -o /dev/null \
    -w "$url CONNECT=%{http_connect} HTTP=%{http_code} peer=%{remote_ip}:%{remote_port} TLS=%{ssl_verify_result}\n" "$url"
done
```

确认监听地址仅为回环地址，且 `peer` 与配置一致。`CONNECT=200` 表示代理建立了隧道，`TLS=0` 表示证书校验通过。目标站点的 HTTP 响应不能证明订阅有效或模型调用成功。回环端口仍可能被同机其他用户访问。无法接受这一风险时应停用转发，只在主控机调用模型。

环境变量只影响继承并遵守它们的程序。桌面客户端、后台服务和旧会话要单独验证。若要求所有流量强制经过代理，需要另行实施系统级出站限制。验证时请勿清空代理或设置全局绕过。

## 登录和排错

仅在需要独立运行 CLI 时，在远端确认 `~/.codex/config.toml` 顶层采用 `forced_login_method = "chatgpt"`，没有选用第三方提供商。运行 `codex login --device-auth`，本人在浏览器完成授权，再运行 `codex login status`。设备码只在官方授权页输入，不写入文档或日志。参考 [Codex 官方认证说明](https://developers.openai.com/codex/auth/)。

| 现象 | 优先处理 |
|---|---|
| 连接远程回环端口被拒绝 | 检查远端监听、笔记本隧道服务和 SSH 连通性 |
| 有监听但 CONNECT 失败 | 确认笔记本代理仍在运行，核对 HTTP 端口，检查隧道日志 |
| 第三方接口返回 `403 INSUFFICIENT_BALANCE` | 核对实际请求域名和提供商。恢复代理不会补充第三方余额 |
| 显示未登录 | 纯执行节点可以保持该状态。独立 CLI 需要本人授权 |

迁移时只复用步骤。新环境重新确定主机、端口、服务名和登录方式。按 [ADR-0002](decisions/0002-dual-repository.md) 将本机维护记录保存在私有工作区的 `local/`，凭据和原始运行记录留在运行环境。
