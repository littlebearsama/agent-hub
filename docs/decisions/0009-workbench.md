# ADR-0009  Agent 对话工作台的能力与依赖选型

2026-12-25。管理和会话入口已验证。[OpenClaw Office 和 Claw3D](../visuals.md) 已作为独立本机演示验证，生产集成待定。依据为本机 OpenClaw 2026.12.19、上游文档和源码。预览由各项目发布，尚未实测实体移动端帧率或公网代理兼容性。

## 按能力选组件

| 工作台能力 | 现成方案 | 选择依据与边界 |
| --- | --- | --- |
| 任务管理 | [原生 Workboard](https://docs.openclaw.ai/plugins/workboard) 与 [Mission Control](https://github.com/builderz-labs/mission-control) | 采用原生卡片和会话看板，共用已有网关和登录。新需求默认待分析，未经授权不派发。单独的看板和标题过滤只做分类。 |
| 人工干预 | [原生会话](https://docs.openclaw.ai/tools/subagents)、[Steer](https://docs.openclaw.ai/tools/steer)、[Autensa](https://github.com/crshdn/mission-control/blob/main/src/app/api/tasks/%5Bid%5D/chat/route.ts#L73-L127) | 由可见会话进入原对话。运行中按需纠偏、排队或停止，须核对实际处理结果。Autensa 的超时回退可能触发派发，不能等同于进入原会话。隐藏子任务不保证可直接干预。 |
| 工作流管理 | Workboard 状态与前置条件、[官方可选 Lobster](https://docs.openclaw.ai/tools/lobster) 与 [n8n](https://github.com/n8n-io/n8n) | 新类型先人工定义步骤和验收条件。已批准的固定流程优先试 Lobster 检查点和恢复，需额外安装。需要跨系统图形编辑时再比较 n8n。未启用任何自动执行。 |
| 协作过程 | [会话工具](https://docs.openclaw.ai/concepts/session-tool) 与虚拟办公室 | 区分工位状态、任务依赖、发给另一个会话的消息及其回执。只有可核验的来源、目标和事件才能标为实际通信。 |
| 网页与登录 | [原生 Dashboard](https://docs.openclaw.ai/web/dashboards) 与独立服务 | 保留现有 Google / Authelia 登录。独立服务必须连同资源、API、WebSocket 或 Socket.IO 一起保护。禁止向前端分发主机管理凭据。 |

## 虚拟办公室候选

下表为初筛建议。首轮按使用者选择对比 2D 和 3D 展示，Pixel Agents 保留为干预功能的备选。

先看 [Pixel Agents 办公室](https://github.com/SweetSophia/openclaw-pixel-agents/blob/main/docs/pixel-agents-1.png)、[任务详情](https://github.com/SweetSophia/openclaw-pixel-agents/blob/main/docs/pixel-agents-2.png)、[OpenClaw Office 工位和会议区](https://github.com/WW-AI-Lab/openclaw-office/blob/main/assets/office.png) 和 [Claw3D 演示](https://www.claw3d.ai/)。同名 Office 来自不同作者，不要混装。

| 工程 | 形态和效果 | 接入约束与结论 |
| --- | --- | --- |
| [SweetSophia / Pixel Agents](https://github.com/SweetSophia/openclaw-pixel-agents) | 独立像素办公室，可选 Agent、会话、运行记录。[Live 控制](https://github.com/SweetSophia/openclaw-pixel-agents/blob/main/docs/task-access-setup.md#live-follow-ups-steering-and-stop)区分跟进、纠偏、指定运行停止。 | **优先试用交互**。先用隔离的 ingest 快照，只读显示。原生控制需要额外设备授权，当前 trusted-proxy 能否配对仍需验证。[本地 CLI 模式的动态栏](https://github.com/SweetSophia/openclaw-pixel-agents/blob/main/docs/configuration.md)可能向未解锁面板的客户端发送对话片段。素材有独立条款。 |
| [WW-AI-Lab / OpenClaw Office](https://github.com/WW-AI-Lab/openclaw-office) | 独立 2D 等距办公室，工位、会议区、连线、事件轴，提供 mock 模式。 | **优先试用协作展示**。默认连接流程要求 Gateway Token。[部分连线由回复文字推断](https://github.com/WW-AI-Lab/openclaw-office/blob/main/src/store/office-store.ts#L837-L849)，须与真实通信分开显示。 |
| [Agent Monitor](https://github.com/ruiqili2/agent-monitor) | 有 [OpenClaw 插件入口](https://github.com/ruiqili2/agent-monitor/blob/main/plugin.ts)，启动独立 Next.js 页面。迷你办公室、会话和消息。 | 插件型首选备选。仍需单独服务，支持群发和自动工作，需校验权限和默认行为。项目自述的安装名不能证明官方发行。 |
| [wickedapp / Office](https://github.com/wickedapp/openclaw-office) + [Notify 插件](https://github.com/wickedapp/openclaw-office-notify-plugin/blob/main/index.ts) | 插件监听收发消息、工具和子 Agent 事件，配套看板显示派工动画。 | 收到特定消息会启动流程，回复可能标记完成。与人工验收规则冲突，不直接启用。 |
| [Claw3D](https://github.com/iamlukethedev/Claw3D) | 独立 3D 办公室，支持演示网关、聊天和审批。 | 适合空间展示。[部分发送路径](https://github.com/iamlukethedev/Claw3D/blob/main/src/lib/runtime/agentMessaging.ts)根据 Agent 找主会话，需验证同一 Agent 有多个会话时的目标。 |
| [Pixel Claw](https://github.com/monkeystar0/pixel-claw) | [像素多房间与会话面板](https://github.com/monkeystar0/pixel-claw/blob/master/screenshots/interaction-panel.png)，支持提示、停止和重置。 | 备选。需要检查会话存储、网关凭据和重置权限。 |
| [Star Office UI](https://github.com/ringhyacinth/Star-Office-UI) | 可自定义像素场景、状态和访客。 | 场景参考。代码 MIT，原项目美术有非商用限制，不打入通用安装包。 |

## 同场验收再决定

1. 在独立环境中用两个项目、同一 Agent 的两个会话、一个并行子任务进行对照。第一轮使用合成数据，清晰标示演示状态。禁止连接生产凭据或复制真实对话。
2. 观察待命、工作、等待审批、失败和离线。仅在文本提及同事时不应产生真实通信连线。发出一条有回执的跨会话消息时，能区分已发送、排队、处理中和已回复。
3. 点击工位选择原会话，核对项目、Agent 和 sessionKey。历史运行只读，停止前核对 runId。断线不补发、不另开任务。纠偏可能排队，运行结束后可能启动下一轮。
4. 分别检查窄屏和桌面、首次加载和持续流量、断线重连、未登录访问、Socket 认证、退出登录及跨项目权限。仅默认授权只读显示，写操作走原生入口。项目经理只能提出新增角色申请。
5. 达标后再决定是否接入生产。缺少真实事件时显示未知，不能用动画宣称已协作。

## 已部署入口和回退

在已运行 agenthub profile 的主机执行 `python3 scripts/workboard.py --apply`，只启用随附 Workboard、补齐两个看板和主仪表盘任务组件。单独运行 `python3 scripts/workboard.py` 做只读核对。脚本不会创建验收卡、授权组件、创建 Agent 或启动派发。

- `/workboard/agenthub-tasks` 管理任务，`/dashboard/main` 显示原生任务组件。
- `/workboard/agenthub-team` 展示近 30 天标题含 AgentHub 的可见会话，含符合条件的子会话，排除归档。原生卡片组件嵌入会话板时显示零卡，故保留独立入口。
- [离线任务视图](../../templates/workboard/activity.html) 用浏览器直接打开文件即可比较示例事件和任务关系。自定义 HTML 在当前 Funnel 上依赖未发布的独立沙箱源，浏览器提示断开。已撤下试验组件，未新增公网端口。参见 [OpenClaw 隔离机制](https://docs.openclaw.ai/web/dashboard-architecture)。
- 回退时从主仪表盘移除任务组件。若无其他使用者，可运行 `openclaw --profile agenthub plugins disable workboard`，保留原有数据。不要删除会话或清空看板。
