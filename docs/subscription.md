# 单机订阅与审批验证

验证基线为 OpenClaw 2026.12.19、Codex 0.180.0 和 Linux x86_64。先完成[安装](install-linux.md)。本页仅用于单一所有者的专用配置。不要将包含个人会话的 Gateway 对外共享。

后续已安装[用户服务和 Web 控制中心](web-service.md)。使用常驻服务时无需再次启动前台网关。

## 初始单机测试

| 检查 | 结果 |
|---|---|
| 主机订阅 | Codex 原生 account/read 返回 ChatGPT 身份，account/rateLimits/read 可返回用量和重置时间 |
| 原生模型请求 | 单次测试返回 AGENTHUB_OK，agentHarnessId 为 codex，模型为 gpt-6-astra，未启用模型回退 |
| 会话接续 | 重启网关后，同一主机的 TUI 打开测试会话，能读到上一轮结果 |
| CLI 拒绝 | 独立命令行进程看到唯一模拟请求并拒绝，发起进程收到 deny，记录原因为 user，待批列表清空 |
| 推送限制 | 默认模拟请求无合格接收端时为 no-route 并拒绝。TUI 能看到会话不代表能接收审批推送 |
| 仍待验证 | 跨物理设备、真实放行、重复决策、后台通知、额度耗尽和隔离故障恢复 |

只读沙箱限制写入。工作目录仍非完整系统隔离。测试机还提示未提供 systemd 委派下的独立执行资源隔离。全程未连接业务节点。以上不代表 [A1–A10](../checks/acceptance.md) 已验收。

## 新实例配置

[配置模板](../templates/subscription.batch.json) 只适用于新建的 agenthub 配置。它会替换模型列表和部分插件选项。已有实例应先私下备份并逐项比对。原生 user 范围复用所有者自己的 Codex 登录、配置、插件和会话库，详见[共享原生状态](https://docs.openclaw.ai/plugins/codex-harness/native-features)。不在 Git 内放账号、令牌或真实配置文件。

```bash
python3 checks/codex_usage.py
openclaw --profile agenthub config set --batch-file templates/subscription.batch.json --dry-run
openclaw --profile agenthub config set --batch-file templates/subscription.batch.json
openclaw --profile agenthub config validate
openclaw --profile agenthub doctor --lint --only codex/managed-app-server --json
```

只有尚未配置固定网关认证时，首次执行 `openclaw --profile agenthub doctor --generate-gateway-token --non-interactive`。该命令会保存本地认证并可能迁移配置，完成后再次校验。不要把令牌粘贴进命令行或项目。已配置的机器直接进入下节。

## 从两个终端验证

终端 A 查询订阅用量，确认有余量后在前台启动网关。用 Ctrl+C 停止。未配置开机自启。

```bash
python3 checks/codex_usage.py
env -u OPENAI_API_KEY -u CODEX_API_KEY OPENCLAW_DISABLE_BONJOUR=1 openclaw --profile agenthub gateway run --bind loopback --auth token --tailscale off
```

终端 B 在网关就绪后执行。第一行会发起一次真实模型请求，已有测试会话时可跳过。第二行只生成一个无执行器的模拟审批记录，使用一次性标记找到自己的请求并提交拒绝。第三行在交互终端回读会话。

```bash
openclaw --profile agenthub agent --session-key agent:main:agenthub-check --message 'Do not call tools. Reply only AGENTHUB_OK.' --timeout 70 --json
python3 checks/approval_smoke.py
openclaw --profile agenthub tui --session agent:main:agenthub-check
```

模拟测试仅对该条请求设置 requireDeliveryRoute=false，允许等待命令行轮询，不修改全局策略、放行权限或执行命令。不能用这项测试证明自动推送成功。真实审批应先让受信任的 Control UI 保持在线，再测试投递、拒绝、一次性同意和断线处置。

[用量查询](../checks/codex_usage.py) 使用本机 Codex 的只读账户接口，需联网，未生成模型回复。它不拦截后续请求。OpenClaw 会话成本字段是[估计值](https://docs.openclaw.ai/providers/openai/coverage-and-cost)，不代表已扣款。用尽订阅后仍可能消耗[账号已有积分](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)。当前配置未实现硬性停派。
