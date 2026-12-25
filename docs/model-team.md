# P2.2 模型开发团队

适用范围为已有双登录、Workboard 和模型视图的单所有者主机。启动团队前检查主机资源、正在运行的任务和用户要求。基础安装不包含业务仓库、SSH 配置和第三方登录。

## 角色和执行位置

| 角色 | 责任 | 交接 |
| --- | --- | --- |
| main | 全局主管，协调项目优先级、预算与人工决策 | 项目主管 |
| model-manager | 选择分析、冒烟或交付路径，确认授权与验收条件 | 常设角色与获批专家 |
| model-research | 论文、网络结构和单变量假设 | 训练 |
| model-training | 训练服务器上训练、导出和转换，记录文件哈希 | 部署和评测 |
| model-deployment | Ubuntu 主机核对 RKNN，通过 ADB 识别并串行连接 RK3576 | 评测 |
| model-evaluation | 独立核对数据划分、数值、精度、时延、内存和稳定性 | 主管 |

新增任务先待分析。建议由主管在请求中写明任务、版本、允许步骤、预算、停止条件、负责人和证据路径。实时沟通走原生会话。正式证据由已获授权的执行者写回业务 Git。推送另行核对授权，不触发后台执行。网页不控制 GPU 或板子。单板串行是操作规程，当前没有硬件调度锁。

## OpenClaw 复用

在 2026.12.19 上核对了 [多 Agent](https://docs.openclaw.ai/concepts/multi-agent)、[跨会话工具](https://docs.openclaw.ai/concepts/session-tool)、[Skill](https://docs.openclaw.ai/tools/skills) 和 [ACP](https://docs.openclaw.ai/tools/acp-agents)。本机 team 预设不包含上述业务分工，使用原生 agents.entries、显式 ownership、角色工作区和 Skill 白名单。tools.agentToAgent.allow 配合各角色的 tools.agentToAgent.send 限定可发消息的目标。没有开启全量历史可见。目标限制以 Agent 为单位，Workboard 的筛选和工作区目录不提供多租户隔离。

从“协作会话”进入原对话，可直接纠正方向。仅管理员可修改指定角色的 Worker 偏好。偏好按会话引用存储，同一所有者共用。切换后刷新可核实，已替换的会话不会沿用旧选择。首页视图偏好仍按登录身份保存。

原生角色对话和 sessions_send 始终经主机 Codex。额外的 Worker 请求从主机按次确认。Codex 使用角色原会话，Cursor 使用训练服务器的命令行 ask 模式，仅传递角色说明及用户提供的简报，使用新建空目录。它不读取现有工程作为上下文，不继承 OpenClaw 的工具、会话或完整 Skill。结果返回终端，复核后再交接。Cursor 独立计量。未接入常驻服务、自动降级或自动派单。仅发送获准交给该后端的内容。

```bash
python3 scripts/team_worker.py model-training
# 以下命令将实际发起请求，只执行已授权且与网页选择相符的一条
python3 scripts/team_worker.py model-training --confirm codex < approved-brief.txt
python3 scripts/team_worker.py model-training --confirm cursor < approved-brief.txt
```

## 部署和退出

三个仓库并列放置。平台只提供加载器。私有工作区的 agents/model-team.json 是角色表。每个键为 model- 开头的 ID，值包含 name、mission、skills 数组和 send 数组，至少要有 model-manager。业务仓库 ai_develop 的 .cursor/skills 是规程源。部署从给定 Git 提交生成只读 Skill 文件，保留项目原目录。升级需重新审查提交。不要用其他人的私有目录做演示。

先核对已有主会话 agent:main:agenthub-models、网关身份与无运行中作业。首装要求空的自定义角色列表。若已有主工作区指令，先人工合并。使用二次确认的完整提交 ID。应用会重启网关，保存回滚目录。

```bash
rev=$(git -C ../ai_develop rev-parse HEAD)
python3 scripts/model_team.py --revision "$rev"
python3 scripts/model_team.py --revision "$rev" --apply
python3 scripts/model_team.py --sessions --apply
args=()
for id in model-manager model-research model-training model-deployment model-evaluation; do
  key="agent:$id:agenthub-models"
  args+=(--session "$key" --worker "$key")
done
python3 scripts/upgrade_office.py "${args[@]}" --apply
```

临时专家由模型主管申请，列出具体任务、最小 Skill、费用和退出条件。人批准后在私有角色表增加一个 model-expert- 开头的 ID，只允许向主管发送，主管列表也加入该 ID。在部署命令的预检和应用中加入 `--approve-expert <完整ID>`，再创建会话并将 ID 加入上面的循环。到期人工复核成果和归档，按相反顺序回滚本次工作台及团队变更，恢复原角色表。当前无定时撤权。任务期间若还有其他配置变更，先人工比对。

```bash
python3 scripts/upgrade_office.py --rollback "$office_backup"
python3 scripts/model_team.py --rollback "$team_backup" --apply
```

按实际变更倒序逐次恢复。每次回滚都会检查配置是否与安装结果一致。保留历史会话和业务提交。服务停用状态独立维护。

## 验收

运行 `python3 checks/team_test.py`、`python3 scripts/model_team.py --sessions`、`python3 scripts/workboard.py`，并用 `openclaw --profile agenthub skills list --agent model-training --eligible --json` 逐角色核对。用 `OFFICE_RETRY_TEST=patched bash checks/adapter-probe/run.sh --browser` 检查独立网关授权、切换、刷新、会话定位和移动布局。真实联测先确认额度与数据范围。核对发送方工具记录、接收方历史及真实后端，不能只凭最终回复判定。
