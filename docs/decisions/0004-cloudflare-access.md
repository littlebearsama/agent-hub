# ADR-0004　通过 Cloudflare Access 接入个人控制台

选择 Cloudflare Tunnel + Access。此决策独立于具体账户的上线状态。适用范围为单一所有者的浏览器远程访问。

浏览器经 HTTPS 和 WebSocket 进入 Cloudflare Access。私有主机上的 cloudflared 主动连接 Cloudflare，并在转发到本机回环地址前校验 Access JWT 的签名、团队和应用 AUD。使用单独的命名隧道和一个完整主机名，其他主机名返回 404。禁止 Quick Tunnel、通配来源或匿名绕行。Cloudflare 终止对外 TLS，使用者应评估经该服务传输会话内容的影响。

保留 OpenClaw 本机令牌认证与设备配对。Access 是外层身份验证，首次登录仍可能要求网关授权。不自动信任代理传入的用户身份，不启用设备自动批准。这样可以保留现有本机工具和审批通道。OpenClaw 原生 trusted-proxy 单点登录需要另行迁移及验收。

账号、邮箱、域名、应用 AUD、隧道凭据、管理证书和真实配置均留在 Git 之外。角色和订阅配置保持原样。隧道随用户服务运行，主机休眠或用户服务停止会中断远程访问。Access 会话过期后可能需要重新登录。外部终端、iOS 推送和插件审批分别验收。

见[部署和撤回](../cloudflare.md)、[Cloudflare 源站验证](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)及 [OpenClaw 接入说明](https://docs.openclaw.ai/gateway/cloudflare-access)。
