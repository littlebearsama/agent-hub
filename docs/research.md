# 2026-12-24 开源方案调研

判断依据是模型登录位置、文件执行位置、人工审批、跨端会话与可移植性。文档与发布文件核对不等同于安装实测。

| 项目 | 可复用能力 | 对本场景的限制或验证点 |
|---|---|---|
| [OpenClaw v2026.12.19](https://github.com/openclaw/openclaw/tree/v2026.12.19) · MIT | [配对执行](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/plugins/codex-harness/placement.md) 把模型连接、认证和记录留在 Gateway。节点运行 exec-server，支持会话级远程执行。 | 首选验证。要求两端启用 Codex 插件且节点具备能力。启动授权、文件权限和命令审批需要分别验证。 |
| [HAPI](https://github.com/tiann/hapi) · AGPL-3.0 | [共享 Codex 会话](https://github.com/tiann/hapi/blob/main/docs/guide/codex-shared-sessions.md) 可以在 CLI 和网页之间交接，并查看审批。 | 适合作为终端体验备选。共享同一个 app-server 的会话只解决接管问题，仍要验证远程文件执行。 |
| [Codex Gateway](https://github.com/yunhaoli24/codex-gateway) · MIT | 浏览器经 SSH 连接各主机的 Codex daemon，展示对话、文件变化和审批。 | 适合已有多个 Codex 运行环境的场景，不能据此推断每台机器都能省去模型认证。 |
| [OpenAI Symphony](https://github.com/openai/symphony/blob/main/SPEC.md) · Apache-2.0 | 仓库中的 WORKFLOW.md 关联任务、工作区、提示和调度规则。 | 参考实现是工程预览。借用任务隔离和工作流版本化思路，不引入任务跟踪服务依赖。 |
| [Paperclip](https://github.com/paperclipai/paperclip) · MIT | 角色、工作流审批、配置版本、组织模板导入导出和敏感信息清理。 | 借用模板与回滚思路。管理任务的审批无法替代具体设备上执行命令前的授权。 |

## 关键证据与约束

- [OpenClaw 原生 Codex 状态](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/plugins/codex-harness/native-features.md) 说明原生账号复用需显式选择 user 范围。默认 agent 范围隔离。user 范围也会接入该用户的配置、插件和原生会话，建议专用系统账号。原生历史接续可能通过 fork 建立新线程，验收需区分原线程和分支。
- [App Server 策略](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/plugins/codex-harness/app-server.md) 记录该版本本地 stdio 的宽松默认值。选择人工审批并检查实际生效的沙箱。原生弹窗只覆盖触发审批的操作。
- [OpenClaw 多 Agent](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/concepts/multi-agent.md) 描述独立工作区与会话状态。不同角色不要复用同一个 agentDir。工作目录本身无法提供系统级隔离。
- [单条节点命令](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/nodes/node-exec.md) 与将整个会话放到节点的执行模式不同。先验证单条受限任务，再验证远端工作区。前者通过不能证明后者可用。
- [OpenAI 认证](https://learn.chatgpt.com/docs/auth) 与 [用量规则](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) 区分订阅、已有额外积分与 API 计费。关闭自动购买仍可能消耗已有额外积分。预留余量和停派只能降低越界风险。
- [Codex App Server](https://learn.chatgpt.com/docs/app-server) 提供订阅用量查询、会话与审批事件。若上游无法满足需求，优先在已有接口上做小型适配。
- [发布版运行条件](https://github.com/openclaw/openclaw/blob/v2026.12.19/package.json) 与 [Codex 插件说明](https://github.com/openclaw/openclaw/blob/v2026.12.19/docs/plugins/codex-harness.md) 是预检基线。候选项目默认分支会变化，正式采用前再锁定提交和发行包校验值。
