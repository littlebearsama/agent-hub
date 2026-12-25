---
name: agenthub-setup
description: 在 Linux x86_64 主机搭建、修改、迁移或排查 AgentHub，并在交付前自测。用于单机 OpenClaw 网关与 Codex 订阅、浏览器审批、独立个人知识库，以及按需配置 Tailscale Serve、Funnel、Google 或 Authelia 登录。
---

# AgentHub 搭建

先定位平台仓库。安装脚本创建的用户级 Skill 是软链接，对本文件取真实路径后向上两级即可找到仓库根。检查根目录包含 `install.sh`、`templates/subscription.batch.json` 和 `checks/web_gateway.py`。如果只安装了 Skill，优先找用户已有的 `agent-hub` 仓库。需要下载时，在用户选择的空闲目录执行 `git clone https://github.com/littlebearsama/agent-hub.git`，不要覆盖原目录。以下路径都相对仓库根。

## 每次改动前先查现成能力

1. 按工作台能力拆分需求。先核对本机 OpenClaw 版本、随附插件、配置和当前官方文档，再查上游或 GitHub 的现成插件与独立工程。记录版本、出处和复用缺口。不要把未启用当成不支持。
2. 引入依赖前比较操作效果、原会话定位、事件真实性、代理登录兼容性、权限、维护成本和素材许可。区分源码审查、演示和真实联测。虚拟办公室先用隔离数据试用，比较后再定。参考 `docs/decisions/0009-workbench.md`。
3. 需要原生工作看板时先运行 `python3 scripts/workboard.py`。在已授权搭建时才加 `--apply`。从独立会话板点进原对话，检查项目、会话和连接。禁止为展示开启自动派发或降低认证要求。
4. 本机虚拟办公室按 `docs/visuals.md` 单独安装和验收。先用 `bash scripts/install-visuals.sh --check` 核对已有部署。仅在明确要搭建演示并且目标为空时用 `--apply`。用临时浏览器验证两个方向的切换、三名 3D 模拟角色和回到选择页。模拟器连接成功不能证明已连接生产会话。
5. [只读工作台](../../docs/office.md)只在用户选择的单所有者双登录实例安装，先检查现有 Workboard 和显式会话绑定。用 `bash checks/adapter-probe/run.sh --browser` 验证网关重启、跨登录偏好、移动视口与原会话。出现设备令牌提示时对照网关错误码，在隔离环境分别用 `OFFICE_RETRY_TEST=baseline` 和 `OFFICE_RETRY_TEST=patched` 运行同一命令，验证同浏览器 Google → Authelia → Google 的自动恢复。保留私有回滚目录。升级前撤销固定版本的自定义 UI 并重新验证原生支持。
6. P2.1 先读 [任务关联和只读模型视图](../../docs/office.md)。同一 Agent 多个会话要按原生关联逐个核实，拒绝按标题猜测。运行 `node --test checks/adapter-probe/links.test.mjs`、`python3 checks/models_test.py` 和隔离浏览器回归。服务器只读采集走主机私有配置，不在浏览器保存 SSH 信息。新任务只建待分析卡片，不附带模型消息。升级已有工作台使用 `scripts/upgrade_office.py`，保留回滚目录。
7. P2.2 使用 [模型开发团队](../../docs/model-team.md)。核对当前版本的 agents.entries、ownership、目标发送限制和原生工具。审查私有角色表，从业务 Git 指定提交导出 Skill，逐个检查实际加载与原会话。先运行 `python3 checks/team_test.py`。确认新角色默认只读，专家需人工授权。核对训练服务器转换和 Ubuntu 连板分工，不恢复旧常驻 Worker。验证非管理员不能切换后端、管理员选择后不自动执行、刷新保留、错配拒绝。真实联测须有授权，检查双方会话和实际后端，分开说明订阅及 Cursor 用量。保留每次回滚目录。

## 本机搭建

1. 先执行 `bash install.sh --check`。如果已有服务，确认正在使用的 profile、回环端口和认证模式。已通过检查的现有实例不需要再次初始化。遇到缺失依赖、残留配置或端口冲突，依据 `docs/install-linux.md` 和 `docs/web-service.md` 定位失败步骤，保留用户配置。
2. 对新主机，在普通用户的 systemd 会话下执行 `bash install.sh`。如果当前 Skill 是独立副本，改用 `bash install.sh --local-only`，保留原副本。先检查实际安装脚本和拟修改范围。登录由主机所有者在自己的终端或浏览器完成。不要将登录链接、令牌、二维码、密钥或原始会话贴到聊天里。
3. 用 `python3 checks/web_gateway.py` 验证已启用的服务、回环监听、网页与 RPC。首次配对指引用户在自己的终端运行 `~/.local/bin/openclaw --profile agenthub dashboard`。所有 OpenClaw 操作使用 `--profile agenthub`。只有需要验证模型时才按 `docs/subscription.md` 发起真实请求并说明会使用订阅额度。
4. 需要审批验收时，保持授权网页在线并执行 `python3 checks/web_gateway.py --request deny`。比对唯一标记，等待本人操作。区分 `user / deny` 与 `no-route / deny`。不替用户批准真实操作。报告能证实的结果，区分浏览器审批与独立物理节点执行。

## 需要远程访问时

按用户指定范围选择，不默认打开公网或授予管理员权限。

- 私网按 `docs/decisions/0005-tailscale-serve.md` 检查独立节点、证书、网络授权和回环网关。
- 公网先确认发布范围，按 `docs/decisions/0006-tailscale-funnel.md` 和 `0007-google-sso.md` 配置所有者自己的 Funnel 和 Google Web 客户端。仅在明确指定时开启单邮箱会话管理员。不要在新设备的永久权限列表中加入管理员权限。
- 双登录按 `docs/decisions/0008-login-portal.md` 切换到 Caddy。只允许一个服务占用公网 443。运行 `python3 checks/google_sso.py --portal`，仅在已授权该邮箱的会话管理员权限时追加 `--session-admin`。分别验证登录回跳、聊天和身份。遇到设备令牌提示先重新从对应入口登录并检查网关原因，保留配对和认证检查。
- 调整登录导航后运行 `python3 checks/office_routes_test.py` 和 `python3 checks/portal_browser_test.py`。公网首页和 `/login` 始终保留登录选择。点击 Ubuntu 本机快捷入口时，有效会话直接进入工作台，匿名、过期和未完成双因素时回选择页。须测试真实点击和跨站跳转。Authelia 密码及动态码页必须能返回选择页，Google 新标签页保留原入口。本机地址仅作快捷入口。升级 Authelia 先核对入口模块版本。参见 [升级与回滚](../../docs/decisions/0008-login-portal.md)。
- 任何迁移都遵循 `docs/decisions/0002-dual-repository.md`。个人知识只在独立工作区维护，按 `docs/workspace.md` 加载经批准的内容。不要上传父目录或复制另一位所有者的主目录。

## 每次改动后自测

交付前主动验证本次改动，无需用户提醒。按用户实际操作确定成功条件，运行相关检查并复测原问题。发现失败就在授权范围内修复，再用相同路径复测，同时检查受影响的已有功能。

- 修改网页或登录流程时，从交付给用户的实际地址打开浏览器，点击相关入口。涉及本机和远程入口时分别验证。检查未登录时的跳转和访问限制。验证聊天可用时，需确认登录回跳、当前身份和聊天页的网关连接状态。HTTP 200、页面可见或 CLI RPC 正常都不能证明浏览器已连接。
- 修改安装脚本、文档或 Skill 时，按改动核对命令、路径、引用和实际加载的版本，运行相关校验或隔离测试。不要为自测覆盖现有部署。
- 需要本人登录、动态码、审批或另一台设备时，先完成其余可执行的检查。保留认证与权限限制，明确说明验证停在哪一步，未验证的功能不得报告为通过。

交付时简要列出实际自测结果、未验证项及原因。涉及部署时附上可用入口、仍需本人完成的授权和对应回滚文档。
