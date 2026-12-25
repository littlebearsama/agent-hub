# 本机虚拟办公室演示

在 Ubuntu 主机打开 `http://127.0.0.1:47500/` 选择风格。2D 使用 `47501/`，3D 使用 `47502/office`。3D 首次打开可关闭欢迎引导。点击「模拟」返回选择页。「测流畅度」只在前台采样 5 秒，统计浏览器回调间隔，无法代表 3D 实际帧率或模型响应时间。

| [OpenClaw Office](https://github.com/WW-AI-Lab/openclaw-office/tree/def631a4533df2b0c8bb6aa19ef3e07c81f4fbc6) | [Claw3D](https://github.com/iamlukethedev/Claw3D/tree/51337f7f250459af61a7cf92b7b0015d59faed5c) |
| --- | --- |
| ![2D 模拟工位与事件](../templates/visuals/web/office.png) | ![3D 模拟楼层与角色](../templates/visuals/web/claw.png) |
| Vite 静态构建，开启 VITE_MOCK。模拟聊天缓存接口不持久化。 | Next.js 与内置 demo-gateway 在独立网络命名空间中运行。Caddy 通过私有 Unix socket 转发。 |

两套演示共用导航，各自维护模拟角色和会话。页面里的连接状态指向模拟器。切换将离开当前文档，未保存内容可能丢失。它们不读取生产 AgentHub 任务或消耗模型订阅。仅供单用户本机体验，回环端口对本机其他进程仍可见。不要输入真实凭据或工作内容。

## 可选安装

默认安装不会启动演示。仅在 **Linux x86_64** 普通用户的 systemd 会话下使用。需要现有 AgentHub 的 Node 24 与 npm、Caddy 2.11.9（`~/.local/opt/agenthub/caddy-2.11.9`）、pnpm（验证版本 11.25.0）、Git、Python 3、curl、ss、socat、bubblewrap、DejaVu Sans 与可用的非特权用户命名空间。Caddy 的下载地址和校验值见 [安装脚本](../scripts/install-portal.sh)，无需启用公网路由。仓库本身不包含上游运行时。准备约 3 GiB 可用空间和 GitHub、npm 网络访问。

从平台仓库根目录执行以下命令。

```bash
bash scripts/install-visuals.sh --apply
bash scripts/install-visuals.sh --check
```

脚本固定上游提交，使用锁文件安装依赖，校验 [Drei 环境光资源](https://github.com/pmndrs/drei-assets/blob/456060a26bbeb8fdf79326f224b6d99b8bcce736/hdri/potsdamer_platz_1k.hdr)。[构建补丁](../templates/visuals/patch.py)生成独立覆盖文件，将字体、光照改为本地加载，并修复断线占位角色阻止读取完整演示名单的问题。上游源代码、模型、字体、缓存、日志及用户状态不随本仓库分发。预览图为两个项目的本机模拟界面。许可证见 [Office](https://github.com/WW-AI-Lab/openclaw-office/blob/main/LICENSE) 和 [Claw3D](https://github.com/iamlukethedev/Claw3D/blob/main/LICENSE)。

已有目录、启动命令或同名服务时，安装脚本会退出。安装中断时先检查失败原因，保留并移走本次未完成的目录，核实本次创建的服务和链接，避免覆盖已有实例。构建依赖变更时先复核补丁匹配位置。

## 自测和停用

- `~/.local/bin/agenthub-visuals status` 查看状态。使用 `start` 启动两套服务，`stop` 关闭，`restart` 重启，`2d` 只保留静态页面。未设置开机自启。只运行 2D 时 3D 链接和完整自测不可用。重启时 Claw3D 的演示连接配置会重置。
- `--check` 对照两个版本、静态资源、回环入口和跨来源请求。网页自测还需 Chrome，设置 `CHROME_BIN` 可指定其路径。全新安装后执行 `cd ~/.local/share/agenthub-visuals && GUI=1 ./node smoke.cjs`。程序使用临时浏览器配置，验证窄屏和桌面选择页、3D 三人名单、往返切换、采样及返回首页。无桌面环境可省略 GUI，软件渲染速度不能与显卡加速直接比较。
- 2026-12-25 已在现有部署验证上述页面、2D 的四名初始角色、3D 的三名模拟角色与服务重启。本机 Chrome 使用 Intel 核显，在 1440 × 900 短时采样下，两种视图约每秒 60 次浏览器回调。仅验证选择页在 390 像素宽下的布局。全新机器安装、实体手机、远端网络及生产多 Agent 负载尚未验收。
- 回退时先运行 `~/.local/bin/agenthub-visuals stop`。若需卸载，仅移走本次创建的 `~/.config/systemd/user/agenthub-visual-{web,claw}.service` 与启动软链接，执行 `systemctl --user daemon-reload`，按需备份并移走 `~/.local/share/agenthub-visuals`。保留主机原有的门户与网关。
