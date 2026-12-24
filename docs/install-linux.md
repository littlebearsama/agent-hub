# 在 Linux x86_64 上安装 OpenClaw

已验证的系统为 Ubuntu 22.04 x86_64。需要普通用户、Bash、curl、tar、xz、sha256sum、Python 3.9+ 和已安装的 Codex CLI。运行时版本基线为 Node.js 24.24.0、OpenClaw 2026.12.19 和 Codex CLI 0.180.0。本文只覆盖单机软件安装。

## 1　安装与验证 CLI

从仓库根运行。可先阅读[安装脚本](../scripts/install-linux-x64.sh)与[启动器](../scripts/agenthub-openclaw)。

```bash
bash scripts/install-linux-x64.sh
export PATH="$HOME/.local/bin:$PATH"
openclaw --version
python3 checks/preflight.py --host
python3 checks/gateway_smoke.py
```

安装脚本校验 [Node 官方发行包摘要](https://nodejs.org/dist/v24.24.0/SHASUMS256.txt)，使用独立 npm 前缀和[上游推荐的安装脚本许可范围](https://docs.openclaw.ai/install)。只为 OpenClaw 进程切换 Node.js。已有同名用户入口不属于本安装时，脚本会停止。相同版本再次运行时复查版本并使用已有目录。脚本固定顶层版本，传递依赖由 npm 解析，未做到逐包锁定。

- 用户入口为 `~/.local/bin/openclaw`，独立目录为 `~/.local/opt/agenthub/openclaw-2026.12.19-node-24.24.0`。
- [网关测试](../checks/gateway_smoke.py) 使用空白临时主目录和随机令牌，关闭局域网发现，只在回环地址启动。两个端点都应返回 200。退出后检查端口关闭。测试不使用日常配置或模型。
- 若 npm 提示其他依赖的安装脚本没有获准，不要批量授权。该版本在本次验证中跳过了 @google/genai、esbuild 和 protobufjs 的安装脚本。基础测试通过，未覆盖依赖它们的每个功能。

## 2　建立独立配置并安装 Codex 插件

以下写入仅针对新建的 `agenthub` 配置。已有配置先检查再合并，`--expect-current-absent` 会阻止覆盖现有设置。未指定配置名时，OpenClaw 使用另一套默认状态。

```bash
openclaw --profile agenthub plugins install --no-enable --pin npm:@openclaw/codex@2026.12.19
openclaw --profile agenthub config set tools.exec.mode ask --expect-current-absent
openclaw --profile agenthub config set gateway.bind loopback --expect-current-absent
openclaw --profile agenthub config validate
openclaw --profile agenthub plugins inspect codex
openclaw --profile agenthub config get tools.exec.mode
openclaw --profile agenthub config get gateway.bind
```

在该版本中，`--no-enable` 保留默认激活策略。官方插件安装后检查结果为 enabled，随插件安装的 Codex CLI 版本为 0.180.0。插件安装器报告了依赖的运行时兼容提示，插件推理尚未验证。期望两项配置读回 `ask` 和 `loopback`。设置 ask 不能单独证明具体命令已触发人工审核。

上述操作不会接管原生 Codex 会话。启用实际工作流前应在[试点步骤](operations.md)中核实订阅路由、访问范围和人工审批。暂不启用开机服务或开放远程访问。

## 3　回滚

本阶段未创建常驻服务。如果已自行启动网关，应先停止对应实例。检查 `readlink "$HOME/.local/bin/openclaw"`，只处理指向上述专用目录的软链接。可以先将该软链接改名停用。确认无需继续使用后，再单独归档版本目录和 `~/.openclaw-agenthub`，保留恢复时所需的原始路径和权限。后者可能包含私有数据，不要提交到 Git 或随项目分发。系统 Node.js、其他配置和原生 Codex 目录均不需要修改。
