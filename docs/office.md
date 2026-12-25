# AgentHub 工作台

用于已有双登录和原生 Workboard 的单所有者实例。默认安装仍使用 OpenClaw 原版聊天入口。工作台沿用原有身份、配对与权限，不新增公网端口，不调用模型或派发任务。

任务与模型数据只读。[模型团队](model-team.md) 可额外配置管理员可写的 Worker 选择。

## 打开和切换

公网首页始终显示[三个入口](decisions/0008-login-portal.md)。Ubuntu 本机快捷入口 `http://127.0.0.1:47444/` 复用当前浏览器的有效登录，未登录或已过期时返回选择页。登录成功后恢复视图偏好。已登录的浏览器可直达 `/plugin?plugin=hub-office&id=office`。切换登录方式用 `/login`。本机网关端口只供代理和管理工具使用。

- 首次登录打开 2D 办公室。切换到任务看板或协作会话，看到“已保存为首页”后，同一登录身份再次打开工作台会恢复选择。Google 和 Authelia 分开保存。只读身份只能暂时切换。原生聊天、原生看板和两套演示的导航不改变偏好。
- 一张工位卡对应一个获准的可见会话。同一个 Agent 可以有多个工位。打开会话前再次确认绑定及会话 ID。会话已归档、已替换或超出范围时不跳转。在办公室和任务看板点“进入任务会话”，工作台会复核原生卡片的关联。未绑定、冲突或无权查看的目标统一显示“暂无可打开的会话”。
- 2D 画面基于 [OpenClaw Office](https://github.com/WW-AI-Lab/openclaw-office/tree/def631a4533df2b0c8bb6aa19ef3e07c81f4fbc6/src/components/office-2d) 的角色和家具，保留 [MIT 许可](../templates/hub-office/LICENSE-office)。工位图是静态素材，标签和任务来自 Workboard。依赖已安装的本机演示时可用 `bash scripts/office-art.sh` 在隔离环境重新生成。3D 仍使用[演示数据](visuals.md)。
- 插件只向页面提供限定字段，按 Workboard 事件合并刷新，断线清空画面。点击进入会话后由原生聊天负责交流和审批。权限边界和后续独立视图服务见 [ADR-0010](decisions/0010-visual-adapter.md)。不同项目的用户尚不能在这里互相隔离。

## 从任务进入原对话

P2.1 复用 [Workboard](https://docs.openclaw.ai/plugins/workboard) 的 `sessionKey`，缺失时使用 `execution.sessionKey`。两者必须一致。插件取当前项目内可见且已明确允许的会话，检查 Agent、会话 ID 和归档状态。用户点任务入口后会用原身份重读卡片和会话。卡片改绑、会话重建或权限失效会阻止旧入口跳转。只关联已存在的会话，绝不根据标题、时间或同名 Agent 推测。直接从工位进入仍按会话本身检查。

## 模型开发视图

在单所有者网关内，可把一份只读模型工程快照绑定到指定任务和会话。会话和任务使用同一 Agent，任务放在待分析列。新建会话不附带消息。工作台没有发起训练、部署、远程命令或新增授权的接口。当前只支持一个活跃模型快照。视图不自动把数据注入聊天上下文。

采集端扫描五类工程下的 `my_*` 名称、阶段目录和 ZipDepth 901–912 的测试摘要。对照清单、协议及样本数，缺少某次测试或条件不一致时保留旧快照。不会下载图像、模型权重、训练日志或源代码。原始 AbsRel、RMSE 和仿射 AbsRel 单独排名。工程目录存在不代表已通过验收。

已有工作台升级时，先确认原生任务已绑定获准的会话，且会话在当前项目会话板可见。把主机私有的 `~/.config/agenthub-office/models.json` 设为 `0600`，字段为 `host`（SSH 用户名和主机）、`root`（绝对项目路径）、`taskId`、`sessionKey` 和 `sessionId`。仅使用已核验的 SSH 主机和本机已有认证。绑定和私有数据不能进入 Git。用下面的命令增量加入会话并保留原有登录配置。

```bash
python3 scripts/sync_models.py
python3 scripts/upgrade_office.py --session "$SESSION_KEY"
python3 scripts/upgrade_office.py --session "$SESSION_KEY" --apply
```

再次采集只需在主机执行 `python3 scripts/sync_models.py`，然后刷新工作台。采集时间显示在模型页顶部。网页刷新只读取主机已保存的快照。若绑定失效，插件隐藏模型页并回退至办公室。原生会话看板有标题与活跃时间筛选，长期无活动的会话可能移出范围。升级会重启网关，撤回升级用 `python3 scripts/upgrade_office.py --rollback "$UPGRADE_BACKUP"`，按脚本输出设置目录。升级回滚只恢复插件和配置，保留已有任务、会话与快照。需要恢复更早的 UI 或安装前配置时，先按相反顺序撤销升级。

使用 `node --test checks/adapter-probe/links.test.mjs` 和 `python3 checks/models_test.py` 做离线校验。下方隔离浏览器测试已覆盖并行同名会话、任务改绑、无权限目标、模型视图偏好恢复和原生会话导航。默认只用合成数据，单所有者主机显式设置 `OFFICE_MODEL_PREVIEW=1` 时会将本机工程与指标摘要临时用于预览，浏览器仍使用隔离会话。不要发布预览图片。

## 安装和验证

先按 [ADR-0008](decisions/0008-login-portal.md) 和 [ADR-0009](decisions/0009-workbench.md) 配置双登录与原生看板。仅对单所有者、默认聊天回跳、原版门户模板执行。当前验证版本为 OpenClaw 2026.12.19。脚本核验现有配置并保留原始备份。在仓库根目录执行以下命令，替换示例会话键。允许多个会话时重复指定 `--session`。

```bash
python3 scripts/workboard.py
python3 scripts/office.py --session agent:main:agenthub-check
python3 scripts/office.py --session agent:main:agenthub-check --apply
```

记录脚本打印的私有备份目录。安装期间会重启网关、Authelia 和 Caddy。偏好只存入当前 OpenClaw profile 的 `hub-office.sqlite`。首次安装后无需再次运行初始化脚本。

### 切换身份后出现 Gateway 令牌提示

在同一浏览器从 Google 改用 Authelia 时，已验证的代理身份可能与之前的设备令牌不符。网关报告 `AUTH_DEVICE_TOKEN_MISMATCH`，原版界面清除失效缓存后会停在密钥页。此情形下可以刷新一次。不要输入网关密钥。可选的[重连修复](../scripts/office_ui.py)使用 [Control UI 的 root 配置](https://docs.openclaw.ai/control-ui)，保留原安装目录，生成版本固定的前端副本。只有同源、缓存的操作者设备令牌不匹配且未显式输入密钥时，才让原生客户端自动重连一次。代理身份、设备校验、限速和网关授权保持原样。

```bash
# BACKUP 替换为本机安装时记录的绝对路径
python3 scripts/office.py --enable-retry "$BACKUP"
bash install.sh --check
python3 checks/google_sso.py --portal --session-admin
```

只有已配置 Google 会话管理员权限时才使用 `--session-admin`。自动检查覆盖匿名访问、登录回跳地址和服务状态。真实登录需本人补验。用同一浏览器先选 Google 并切换到任务看板，再通过 `/login` 选择 Authelia 完成双因素验证，检查能自动进入该身份的首页。切回 Google 确认偏好恢复。在另一台设备用同一身份检查偏好。点选原会话并刷新，确认会话键保持不变。

隔离测试使用虚构身份和会话。第一条命令验证 RPC、权限、跨账号和重启。浏览器模式还需本机演示中的 Playwright、Chrome、socat 与 Caddy，临时使用回环端口 47991。第二条命令在原版复现令牌提示，第三条检查一次重连、身份隔离、手机视口和原会话。

```bash
bash checks/adapter-probe/run.sh
OFFICE_RETRY_TEST=baseline bash checks/adapter-probe/run.sh --browser
OFFICE_RETRY_TEST=patched bash checks/adapter-probe/run.sh --browser
```

## 回滚和升级

单独撤销重连修复用 `python3 scripts/office.py --disable-retry "$BACKUP"`。恢复安装前的聊天首页、登录路由和网关用 `python3 scripts/office.py --rollback "$BACKUP"`。两者可独立选择。运行后复查站点。备份涉及认证配置，只能保留在私有目录。配置有后续变动时脚本会停止，需核对差异，避免覆盖新设置。

升级 OpenClaw 前先撤销重连修复，避免旧版 UI 覆盖新版资源。重测新版原生行为后再决定是否需要适配。构建脚本会拒绝未经核验的客户端文件。
