# 笺台 Studio Kit

Windows 运行 START-STUDIO.cmd；Linux 或 macOS 运行 sh start-studio.sh。需要 Python 3.11+。启动器安装虚拟环境、依赖和 Chromium。最小 Linux 系统可用虚拟环境中的 python -m playwright install --with-deps chromium 安装系统依赖。

复制 studio.example.toml 为 studio.toml，或用 XIUMI_CONFIG 指向配置文件。相对路径从配置文件所在目录解析。默认空白稿、data 工作区，可配置起始 HTML、存储位置、浏览器登录目录和渠道、Agent 命令及 Web 终端地址。MCP 和 Web 进程应使用相同的配置和运行节点。备份整份工作区，迁移前先将浏览器工作稿保存为阶段。

共享部署时设置 host、port、public_origin，并在服务环境设置 XIUMI_STUDIO_PASSWORD。使用用户名 studio 和该密码访问。HTTPS 反向代理应保留外部 Host 并从域名根路径转发；浏览器富文本复制需要安全上下文。所有登录成员共享文稿、模板、秀米会话和 Agent 执行权限，适用于受信任的编辑团队。首次秀米扫码需要运行节点有可见浏览器会话，或配置已有登录的专用 profile。共享模式的终端入口打开管理员配置的 Web 终端，任务在工作室运行节点执行。

可用 XIUMI_WORKSPACE、XIUMI_BROWSER_PROFILE、XIUMI_BROWSER_CHANNEL、XIUMI_STUDIO_HOST、XIUMI_STUDIO_PORT、XIUMI_STUDIO_ORIGIN 覆盖设置。文稿总台 /manuscripts、编辑器 /editor、预览台 /preview 均跟随当前访问域名。

## 编辑与排版

从空白稿开始，或点「导入 HTML」加载现有文章。正文可直接输入，选择文字后可调节字号、颜色、粗体和对齐。光标所在段落可调整行高。点选已有图片再选择文件即可替换。整篇默认两侧各留 18 像素，可在格式栏修改，复制和导出均保留这一层留白。

「秀米模板」支持秀米全库关键词、模板编号、最新上架排序和原版预览。关键词查询及获取需要连接本人的秀米账号。选中模板后首选「以模板新建文稿」，也可插入组件、套用选中文字或请求 Agent 套用。

## 文稿总台和版本

每篇文章使用稳定的 JT 编号，阶段使用 v1、v2 等编号。「文稿总台」可按标题或编号打开文章。编辑暂停约五秒后保存阶段；切换稿件、导出以及交给 Agent 时也会检查存档。可以手动命名阶段。恢复旧稿会产生新版本，历史仍可查阅。选择「对照」可在同一宽度和主题下同步查看两个版本。

「请求 Agent 修改」固定引用一个稿件版本及可选的秀米模板。生成的 RQ 编号可复制给连接同一工作区的 MCP Agent，也可选择工作室 Codex、Claude 或 DSH 执行。请求窗口会刷新运行状态和最近的终端输出，关闭后可从总台的请求记录再次打开。总台也提供三个独立交互终端入口。在线模板请求记录秀米商品编号；编辑器的「秀米 ↗」可打开秀米网站查找编号或标题。每次请求独立提交修改。如人工先保存了新版本，Agent 的结果会留在原起点的分支上，可在总台比较并恢复。MCP 的入口为 `list_manuscripts`、`read_manuscript`、`read_edit_request` 和 `finish_edit_request`。备份时复制整个 XIUMI_WORKSPACE 目录，其中包含版本索引、正文和模板。

## 审稿与导出

「预览」生成所选宽度的整页截图。点击「多宽度对照」可查看 360、390、430 像素下的明暗长图并同步滚动。深色采用 Chromium 自动改色模拟。微信公开的 [DarkMode 适配指南](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/darkmode.html) 面向小程序。公众号正文的最终样式可在公众号后台粘贴后发送手机预览核对。

「导出作品」提供富文本复制、HTML、浅色或深色长图和浅色分段图片包。复制需要允许浏览器写入剪贴板。公众号粘贴可能过滤样式或内嵌图片，图片原稿可用于后台重新上传。分享离线审稿结果时可分享导出的文件。

Codex 运行时的工具审批在对应请求窗口处理。关闭窗口后可从文稿总台重新打开同一请求，查看操作详情，再选择同意或拒绝。
