# 管理个人知识

在平台仓库根目录运行。需要 Python 3.9+、PyYAML、Git 和已配置的本机 [OpenClaw 用户服务](web-service.md)。Ubuntu 的 PyYAML 包名为 python3-yaml。工作区应位于单独的 Git 仓库中，根目录权限为 700。生成的 USER.md 会作为本实例的共享上下文发送给模型，请先阅读 [ADR-0003](decisions/0003-workspace-context.md)。

## 初次使用

新用户按[双仓库操作](operations.md)初始化并完成首次提交。已有工作区若缺少 context.json，在私有仓库根新建内容为 `[]` 的文件，核对后提交。不要覆盖已有清单。仅在需要发布资料时显式同步。

```bash
ws=../agent-hub-workspace
python3 scripts/workspace.py --workspace "$ws" status
python3 scripts/workspace.py --workspace "$ws" sync
```

status 比对已提交版本和快照，列出来源，不显示正文。空清单同步会清除当前托管内容。手工编写清单时使用每行一个路径的 JSON 数组，缩进两个空格，文件末尾换行。例子如下，列出的文件需要已提交。

```json
[
  "profile/preferences.md",
  "knowledge/build-check.md"
]
```

允许目录见 ADR-0003。文件短名以小写英文字母开头，后接小写字母、数字、下划线或连字符，最多 63 个字符。清单限 32 项，快照正文限 12000 字节。手动修改 Git 后需重新 sync，下一次新会话可读取快照。工具不监视文件变更。

## 通过审批添加一条经验

先在主机打开已配对的控制台，保持在线。以下示例从终端读取一段已脱敏的 Markdown，按 Ctrl+D 结束输入。不要在正文或短名中使用账号、设备标识、地址和密钥。

```bash
ws=../agent-hub-workspace
python3 scripts/workspace.py --workspace "$ws" propose build-check
python3 scripts/workspace.py --workspace "$ws" review build-check
```

1. propose 只在 `local/proposals/build-check.md` 保存草稿，最多 6000 字节，不覆盖已有草稿。再次审核前可在本机编辑草稿。
2. review 要求私有仓库位于 main、没有其他待提交变更，且快照与已提交资料一致。先在发起终端阅读全文。网页进入通知中心或 agenthub-check 会话，打开详情核对目标、基线和完整 SHA256。只看到摘要且无法核对正文时拒绝。该步骤需要在主机和审批端都能核对内容。
3. 两分钟内选择“允许一次”或“拒绝”。允许后检查 `git -C "$ws" show --stat -1` 与 status。拒绝后草稿保留，原快照不变。重试需重新发起。
4. 运行 `python3 checks/workspace_test.py` 进行离线回归。它在临时目录模拟网关决定，不访问真实私有仓库或模型。

## 暂停和恢复

```bash
python3 scripts/workspace.py --workspace ../agent-hub-workspace clear
```

clear 仅移除托管的运行快照。已加载上下文的旧会话可能仍记得这些内容。需要恢复时核对 Git 版本后执行 sync。若有人工维护的 USER.md，工具会拒绝覆盖，请自行保留并确定使用哪一种来源。
