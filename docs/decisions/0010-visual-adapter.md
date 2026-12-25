# ADR-0010  首页偏好与统一数据适配层

2026-12-25。建议选 C，先验证原生插件，再接独立视图服务。已在隔离网关验证插件侧接口。经所有者确认，受保护站点已接入[单项目 2D 试点](../office.md)。独立视图服务和 3D 仍待实现。

## 用户进入工作台时

1. 首页登录成功进入受保护的工作台入口。没有有效偏好时打开 2D Office。基础 [Caddy 路由](../../templates/portal/Caddyfile) 的本机快捷入口验证当前会话，有效时直达，否则进入登录选择页。Google 回跳、Authelia 路径和 [默认回跳](../../scripts/prepare-portal.py) 均指向聊天页，安装插件时由可选脚本同步调整。保留现有 Google 和 Authelia 认证，不将模拟地址或模拟数据用作正式首页。
2. 用户主动切换且新视图成功加载后，保存 `office2d`、`office3d`、`tasks` 或 `sessions`。只存枚举，按网关和已验证个人身份隔离。以确认为准，不记录 URL、聊天正文、会话密钥。重连、浏览器刷新、自动降级或直达链接不更新偏好。打开明确的工作项或会话时，优先恢复经过校验且有权访问的原目标。
3. 同一账号跨设备恢复。多个设备同时切换时按服务端最后成功提交的版本处理，同一窗口只保存最后完成的有效操作。两种登录身份默认分别保存，不按显示名或相同设备合并。身份不可确认时不跨账号读取。只读访客不得为保存偏好而自动获得写权限。
4. 恢复前重新检查视图、项目和会话权限。3D 不可用时回退到 2D，2D 不可用则保留可访问的原生看板或聊天入口。明确显示降级原因，保留原偏好。真实数据断开时标为离线，不切入示例数据。

## 三种架构比较

| 维度 | A 全部使用原生插件 | B 独立数据服务 | C 原生插件 + 独立视图服务 |
| --- | --- | --- | --- |
| 接入 | Control UI 原生页面和网关 RPC | 自行维护身份、网关连接、授权与事件传递 | 插件负责身份、权限与数据，独立服务只负责展示所需的静态资源和适配 |
| 事件 | 复用当前连接的 onEvent | 新连接需重建订阅、去重并处理撤权 | 插件复用原生事件，只向当前视图发布过滤后的状态 |
| 权限 | 原生页面与登录操作者共享能力，直接引入整个第三方控制台会扩大可信代码范围 | 登录代理识别用户不代表新建的服务连接继承本人权限，必须另做绑定 | 已认证调用沿用本人权限。视图服务不持有 Gateway 凭据，不提供通用 RPC 代理 |
| 多项目 | 需单独执行项目授权，原生看板范围仍需检查 | 必须维护用户与项目策略，若共用后台高权限连接会丢失原始调用边界 | 授权集中于插件，视图只拿当前项目最小数据。原生旁路仍须单独处理 |
| 成本 | 服务最少，改造 3D 和全部依赖的成本高 | 可独立升级，重复实现鉴权、重连、缓存 | 初期多一层接口。按需加载一个视图，隔离 3D 依赖，可独立回滚 |

选择 C 的前提是保留可替换的 2D、3D 客户端和原生对话入口。若只做可信原生列表，A 更简单。B 仅在无法部署插件且能证明逐用户授权时重新评估。当前没有三者同负载性能数据。

## 源码与本机验证

核对 OpenClaw `2026.12.19 (52db31d)` 安装包中的 JS 实现、类型声明和原始模块标记。以下源码路径在打包后可能带版本哈希。

- **Control UI**。随附 Workboard 的 `openclaw.plugin.json` 有 `controlUi.entry`，`extensions/workboard/index.ts` 注册带 `operator.read` 的入口。前端实际使用 `host.ui.registerPage`、`registerNavigation`、`host.onEvent` 和 `host.sessions.open({sessionKey, agentId})`。`dist/plugin-sdk/control-ui.d.ts` 还定义可选的 `host.dock.openSession`。宿主页只加载审查过的小型插件，[原生模块可以使用操作者全部连接能力](https://docs.openclaw.ai/plugins/feature-plugins)。原生 Dashboard 的布局偏好针对会话或设备，不能直接当作整个门户的账号首页。
- **权限继承**。`src/gateway/server-methods/method-authorization.ts` 检查方法范围。`src/plugin-sdk/gateway-method-runtime.ts` 的 `dispatchGatewayMethod` 要求当前请求有权派发，禁止合成调用者。普通插件应在清单声明 [gatewayMethodDispatch](https://docs.openclaw.ai/plugins/manifest/capabilities)，在已认证处理器中调用固定方法，并用 [getGatewayRequestAuthorityV1](https://docs.openclaw.ai/plugins/sdk-runtime/gateway-and-nodes) 的 `personProfileId` 和 `assertCurrent()` 检查身份及生命周期。不依赖受信任插件专用的 `api.runtime.gateway.request`，不采信浏览器提交的身份。后台事件回调没有原请求的个人授权，通知后由当前连接重新读取。
- **订阅**。`extensions/workboard/src/change-events.ts` 发出作用域为 `operator.read` 的 changed 通知。已收到 `plugin.workboard.changed`，内容是 epoch 与版本字段。只将它作为重新读取的信号。按连接、身份、项目、查询范围分开合并更新，用各自的 `sinceRevision` 读卡片和会话。翻页用游标，重连、权限变化或版本失效时重新授权并重建快照。通知无法证明某个 Agent 向另一个 Agent 发送了消息。
- **项目边界**。`extensions/workboard/src/gateway.ts` 为 `workboard.cards.list` 和 `workboard.sessionsBoard.read` 注册读取范围。会话遵循调用者可见性。实测同一个具备 `operator.read` 的测试身份可分别读两块卡片板，限定一块板的结果还含其他板的元数据。禁止透传完整响应。项目成员、允许的板、Agent 和会话归属须由服务端明确绑定。不同板名、前缀与前端筛选均不构成访问控制。
- **2D**。[连接逻辑](https://github.com/WW-AI-Lab/openclaw-office/blob/def631a4533df2b0c8bb6aa19ef3e07c81f4fbc6/src/hooks/useGatewayConnection.ts#L74-L182) 区分模拟和独立 WebSocket，并有缺少 scopes 时的 UI 回退。只读版新增数据入口，禁止回退为管理员、连接真实网关、开启模拟器或从[回复中的名字](https://github.com/WW-AI-Lab/openclaw-office/blob/def631a4533df2b0c8bb6aa19ef3e07c81f4fbc6/src/store/office-store.ts#L841-L849)推断真实通信。
- **3D**。[服务端代理](https://github.com/iamlukethedev/Claw3D/blob/51337f7f250459af61a7cf92b7b0015d59faed5c/server/index.js#L89-L108) 使用 Studio 的上游设置。[初始化代码](https://github.com/iamlukethedev/Claw3D/blob/51337f7f250459af61a7cf92b7b0015d59faed5c/src/features/agents/operations/agentFleetHydration.ts#L140-L255) 会涉及配置和审批读取。只复用场景及必要的展示状态，不转发原代理的任意操作。当前两套演示都限制跨源嵌入，不能直接放入生产 iframe。

## 统一接口与安全边界

登录代理 → 原生工作台插件 → 已认证 RPC → 验证身份、项目与资源绑定 → 调用 Workboard → 字段白名单 → 当前视图。独立视图服务首版只托管界面和转换逻辑，不另建有操作权限的网关客户端。跨源隔离和消息通道尚待验证，必须限定发送方、目标和消息类型，切换或撤权时销毁旧通道。不得直接放宽演示站点的安全策略。

| 方向 | 允许的内容 |
| --- | --- |
| 插件 → 视图 | 当前项目的角色别名、状态、任务引用、当前可见会话的不透明引用、数据版本、同步状态。无权限时连数量也不返回 |
| 视图 → 插件 | 切换视图、选中任务、请求打开已授权的会话引用。宿主重新检查映射和访问权，存在多个会话时先选择。禁止任意目标网址和 RPC 名称 |
| 用户 → 原生对话 | 对话、纠偏、停止、审批。继续使用原生确认和权限，不由视图服务代发 |

**上线限制**。插件过滤只能保护自己的输出。若用户还能直接使用同一网关的宽权限 Workboard 接口，其他项目依然可能可见。首版只向同一所有者开放。引入互不信任的项目成员之前，应证明原生入口与所有直接读取也受项目策略约束，做不到则采用独立网关与数据目录分区。以上不影响同一所有者管理多个项目。

## 复测与交付顺序

[工作台安装与回滚](../office.md)列出隔离测试命令。测试在隔离网关中使用两块任务板、同一个 Agent 的绑定与未绑定会话、独立的代理身份和临时 SQLite。测试插件含专用写入与拒绝路径，禁止部署。

1. 原生插件试点完成。服务端固定项目、看板和允许的会话键。偏好按已验证个人身份保存，仅支持已接入的三个视图。Workboard 通知合并后重读完整快照，暂未启用增量缓存。生产按单所有者网关限制用户，独立项目成员授权仅在测试插件验证。
2. 隔离测试验证读写权限、账号隔离、网关重启、移动视口、原会话直达以及切换登录身份后的重连。已在真实 Authelia 会话看到任务和工位。正式双身份往返、跨物理终端与审批仍需验收。
3. 后续按[路线图](../workbench-roadmap.md)验证多会话、独立 3D、切换开销及权限隔离。未验证前不转发第三方代理和真实会话内容。
