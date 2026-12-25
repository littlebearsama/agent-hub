# AgentHub

在一台 Linux 主机上运行 OpenClaw 和 Codex，从浏览器查看同一份会话、接收审批、决定是否执行。每个使用者在自己的主机登录自己的 ChatGPT 账号。其他终端只需浏览器和对应的访问权限。

**默认安装只开放本机控制台。** 如果需要从外网打开，再选 Tailscale 私网或带身份验证的公网入口。

## 一条命令安装

在 Linux x86_64 主机的普通用户终端执行。选择一个适合长期保留项目的目录，确保其中还没有 `agent-hub`。

```bash
git clone https://github.com/littlebearsama/agent-hub.git && bash agent-hub/install.sh
```

已验证环境为 Ubuntu 22.04。需要可用的 systemd 用户会话、Git、Bash、Python 3.9+、curl、tar、xz、sha256sum 和 ss。主机需能访问 GitHub、Node.js、npm 和登录服务。安装包较大，请等待下载完成。可以先审阅[安装入口](install.sh)和[运行时脚本](scripts/install-linux-x64.sh)。

1. 安装器把 [`$agenthub-setup`](skills/agenthub-setup/SKILL.md) 注册到当前用户的 Codex，复用已有 Codex CLI，缺失时安装固定版本。Node.js 和 OpenClaw 放在用户目录，不修改系统 Node.js。
2. 首次使用时，按提示在主机完成 ChatGPT 登录。安装器创建独立的 `agenthub` 配置、一个空白的本地个人 Git 仓库，以及只监听回环地址的网关。已有同名工作区会保留。检测到已有网关配置时只做检查，不覆盖原部署。
3. 首次配对浏览器时，在主机终端执行下面的命令。不要转发配对链接。之后可以访问 本机控制台 `http://127.0.0.1:47357/`。

```bash
~/.local/bin/openclaw --profile agenthub dashboard
```

登录中断后，在同一目录运行 `bash agent-hub/install.sh`。如果网关配置已部分写入，先按[分步指南](docs/install-linux.md)检查中断位置。默认安装不会创建云端仓库、申请 Google 客户端、发布公网服务或发起模型请求。

## 只装 Skill

已有网关，或希望让 Codex 先检查环境，可在未克隆过的目录执行下面这一行。仓库已在本机时，直接进入仓库执行 `bash install.sh --skill-only`。

```bash
git clone https://github.com/littlebearsama/agent-hub.git && bash agent-hub/install.sh --skill-only
```

在 Codex 新会话中输入下面这句话。若未发现 Skill，请重启 Codex。安装使用软链接，请保留仓库目录。

> $agenthub-setup 帮我在这台主机搭建 AgentHub，先检查已有配置，只使用我的 ChatGPT 登录，验证本机网页和审批。

如果已从其他工具单独安装该 Skill，可用 `bash install.sh --local-only` 跳过重复注册。按 [Codex Skill 发现规则](https://developers.openai.com/codex/skills/) 安装在 `~/.agents/skills/agenthub-setup`。

## 当前架构

下面展示完整的双登录部署。本机模式只需网关、Codex 和本地浏览器。公网模式下，认证代理和网关仍只监听主机回环地址。

```mermaid
flowchart TD
  R["电脑、手机或平板浏览器"] -->|"HTTPS 443"| F["Tailscale Funnel"]
  F --> C["Caddy · 登录首页 · 47444"]
  C -->|"本地账号"| A["Authelia · 密码和动态码 · 47445"]
  A -->|"验证结果"| C
  C -->|"本地身份验证通过"| G["OpenClaw Gateway · 47357"]
  C -->|"Google 登录"| O["oauth2-proxy · 47443"]
  O <-->|"OpenID Connect"| I["Google"]
  O -->|"唯一授权邮箱"| G
  L["主机浏览器和 CLI"] -->|"本地认证"| G
  G <-->|"对话、任务、审批"| D["Codex App Server · 主机账号"]
  W["私有工作区"] -->|"发布已批准的知识"| G
```

| 访问方式 | 使用场景 | 搭建步骤 |
| --- | --- | --- |
| 本机控制台 | 在主机上配对和操作，默认配置 | [本机服务](docs/web-service.md) |
| Tailscale Serve | 只允许私网授权设备访问 | [节点与访问策略](docs/decisions/0005-tailscale-serve.md) |
| Funnel + Google | 其他终端用普通浏览器登录 | 先完成私网验收，再按[公网发布](docs/decisions/0006-tailscale-funnel.md)和 [Google 登录](docs/decisions/0007-google-sso.md)迁移 |
| Funnel + Caddy 双登录 | 可选择独立本地账号或 Google | 继续按[双登录部署和回滚](docs/decisions/0008-login-portal.md)操作 |
| Cloudflare Access | 已有托管域名时的替代方案 | [Cloudflare 指南](docs/cloudflare.md) |

**权限与审批。** Authelia 使用独立身份，授予读取、写入、回答问题和可见范围内的审批权限。Google 登录仅允许配置的邮箱。需要跨设备接收主机 CLI 的审批时，可为该邮箱单独启用会话管理员权限。这也允许配置管理，默认关闭。两个登录入口共享同一网关和工作数据，适合单一所有者。任务审批仍由人决定。

**模型与费用。** 默认模板通过 Codex 的本机账号运行，关闭模型回退，服务移除常见的 OpenAI API Key 环境变量。原生 Codex 状态、插件和账户积分仍需所有者自行核对。项目没有实现订阅耗尽后的硬性停派。详见[订阅与审批验证](docs/subscription.md)。

**版本基线。** OpenClaw [2026.12.19](https://github.com/openclaw/openclaw/releases/tag/v2026.12.19)、Node.js 24.24.0、Codex CLI 0.180.0、Caddy 2.11.9、Authelia 4.39.28、oauth2-proxy 7.15.6。平台只分发脚本和模板，运行时从上游下载。顶层版本固定，npm 传递依赖由安装时解析。

## 仓库与个人数据

| 位置 | 保存内容 | 分享方式 |
| --- | --- | --- |
| `agent-hub/` | 安装器、Skill、模板、检查脚本和架构决策 | 平台 Git 仓库 |
| `../agent-hub-workspace/` | 个人偏好、知识、工作流及独立 Git 历史 | 默认没有远端，仅由本人备份 |
| `~/.openclaw-agenthub/` 和 `~/.config/agenthub-*/` | 认证、配对、会话、密钥和运行状态 | 保留在自己的主机，不能打包发布 |
| 业务项目目录 | 项目代码、构建产物和项目规则 | 各项目独立维护 |

安装只创建空白工作区。按[知识发布指南](docs/workspace.md)安装可选的 PyYAML 依赖，审核可加载的内容。个人资料与平台分离的理由见 [ADR-0002](docs/decisions/0002-dual-repository.md) 和 [ADR-0003](docs/decisions/0003-workspace-context.md)。

## 检查与维护

在仓库根目录按部署阶段选择命令。

| 命令 | 检查内容 |
| --- | --- |
| `bash install.sh --check` | 本机依赖、端口，或已安装服务的健康状态 |
| `python3 checks/preflight.py --host` | 版本与模板基线，需要将 `~/.local/bin` 加入 PATH |
| `python3 checks/web_gateway.py` | 用户服务、监听范围、网页、RPC |
| `python3 checks/web_gateway.py --request deny` | 无执行器的模拟审批，请在已连接网页核对标记并拒绝 |
| `python3 checks/google_sso.py --portal` | 双登录首页、匿名访问限制、登录回跳和权限。已启用单邮箱会话管理员时加 `--session-admin` |

临时停止本机网关可运行 `systemctl --user stop openclaw-gateway-agenthub.service`。双登录模式要撤回公网，请先停止 `agenthub-portal-funnel.service` 并核对发布状态。完整回滚见各入口的搭建指南。只卸载 Skill 时，确认 `~/.agents/skills/agenthub-setup` 是本仓库创建的软链接，再执行 `unlink ~/.agents/skills/agenthub-setup`。

## Agent 对话工作台

已部署网关后，可选运行 `python3 scripts/workboard.py --apply` 启用内置 Workboard。运行 `python3 scripts/workboard.py` 只读检查。登录后从 `/workboard/agenthub-tasks` 管理任务，从 `/workboard/agenthub-team` 进入可见原会话。会话板按标题和时间筛选，无法代替项目权限控制。

[工作台依赖选型与虚拟办公室预览](docs/decisions/0009-workbench.md) 列出任务、人工干预、工作流和办公室候选。默认安装不接入第三方办公室。

[2D 工作台](docs/office.md) 可接入已有双登录站点。首次登录看办公室，切换后按登录身份恢复任务看板或协作会话。工位和已关联的任务卡都可进入原生对话。可选的“模型开发”视图展示工程目录、已有测试结果和专属任务。当前面向单所有者项目。

[P2.2 模型开发团队](docs/model-team.md) 包括全局主管、项目主管、研究、训练转换、连板部署、独立评测和按需申请的临时专家。协作会话支持管理员选择 Codex 或 Cursor 任务 Worker。执行需要主机确认，板测由 Ubuntu 主机负责，转换在训练服务器完成。角色分工和 Skill 内容由私有仓库提供。

[双视图演示与自测](docs/visuals.md) 提供独立的 OpenClaw Office 和 Claw3D 模拟环境。可选安装后在主机打开 `http://127.0.0.1:47500/` 切换视图。两个演示均未接入真实会话。

## 协作边界与后续工作

[下一阶段规划](docs/workbench-roadmap.md) 继续验证跨终端会话与增量刷新，再接入协作记录与 3D 视图。

已在同一主机验证对话回读、两种登录、网页审批和拒绝文件变更。多台物理节点的隔离执行、离线推送和并发审批仍待[验收](checks/acceptance.md)。[角色工作流](templates/WORKFLOW.md)描述实现、验证和只读审查的分工，尚未实现自动调度。

进一步阅读 [开源选型](docs/research.md)、[运行时决策](docs/decisions/0001-runtime.md)、[迁移与迭代](docs/operations.md)、[远端 Codex](docs/remote-codex.md)。
