# IAIR&CAI 新媒体工作室 Toolbox

工作室工具与配套 Agent 技能。首个工具为笺台 Studio Kit，支持从秀米选模板、编辑公众号稿件、保存阶段版本及生成手机明暗校样。

- [笺台部署与使用](tools/studio-kit/STUDIO.md)
- [公众号排版 Skill](skills/xiumi-wechat-studio/SKILL.md)
- [工作室经验 Wiki](https://iair-cai-media-studio.github.io/wiki/)

## 从原稿到公众号草稿

1. **建稿。** 编辑在笺台导入 HTML，或新建文稿并放入正文、封面和配图。总台给每篇稿件分配一个 `JT-` 编号。已有稿件可直接选一个版本，写下修改要求，生成绑定该版本的 `RQ-` 请求。
2. **选模板、套正文。** 把请求号交给 Agent。它读取对应原稿，按主题到秀米找免费模板，也可以直接用编辑给的模板编号。它会把原稿的标题、段落和图片填入目标模板的标题、卡片和日程等组件。首次连接秀米时，由运营人员在登录窗口完成扫码。
3. **看手机校样。** Agent 渲染明暗长图，检查长段落、标题换行、图片和页边距；需要修改就重排复查，再提交新版本。编辑在预览台切换手机宽度，可将新旧版本同步滚动对照。深色预览使用浏览器模拟，微信最终效果可在真机核对。
4. **审核与交付。** 编辑审定后，可复制富文本到公众号，或导出 HTML、长图和分段图。需要直送公众号草稿箱时，再配置公众号接口凭据并明确要求 Agent 保存草稿；发布由运营人员决定。

装好后，可以这样派工：**“请读取修改请求 RQ-〈实际编号〉，为这篇智能车赛事通知选一个免费的科技类模板，保留原文和封面，做完明暗校样后提交新版本给我审核。”**

## 把这段话发给 Agent，让它自己安装

适用于能在目标电脑执行命令、安装依赖并管理 MCP 配置的 Agent。下面以 **Codex CLI** 为例。已有团队工作台时，在同一运行节点安装，并把该工作台使用的配置路径一并告诉 Agent。

```text
请为当前 Codex 安装 IAIR&CAI 新媒体工作室的 xiumi-wechat MCP 和配套 skill。请实际执行安装并验证连接。

1. 从 https://github.com/IAIR-CAI-Media-Studio/toolbox 克隆到当前用户可长期保留的工具目录。已有检出就复用，保留本地修改。进入 tools/studio-kit，阅读 STUDIO.md。
2. 检查 Python 3.11+。在 Kit 目录创建或复用 .venv，用这个虚拟环境的 Python 执行：
   -m pip install -r requirements.txt
   -m playwright install chromium
   如果 Linux 缺浏览器系统依赖，报告具体依赖，并在获得系统安装权限后处理。
3. 复用已有 studio.toml；首次安装可从 studio.example.toml 复制。使用团队工作台时，复用它的 XIUMI_CONFIG 和工作区设置，以便双方能看到同一批 JT 文稿。
4. 先用 codex mcp get xiumi-wechat 检查现有注册。配置相同就复用；若指向另一间工作室，请先告诉我差异。新注册时按下方命令使用实际绝对路径。
5. 将仓库的 skills/xiumi-wechat-studio 目录复制到当前用户的 Codex 技能目录（默认 ~/.codex/skills/），保留 SKILL.md。已有自定义版本先比较差异。
6. 用 codex mcp get xiumi-wechat 核对命令与配置。然后通过 MCP 调用 list_templates 或 list_manuscripts，报告是否成功；新工作区返回空列表也算成功。如果当前会话还没加载新工具，请说明需新开会话并给我验证口令。不要为了测试而创建文稿、获取模板或发稿。
```

### 注册与验证

注册命令中的三个路径都换成实际绝对路径。Windows 虚拟环境的解释器通常是 `.venv/Scripts/python.exe`，macOS 和 Linux 通常是 `.venv/bin/python`。

```text
codex mcp add xiumi-wechat --env "XIUMI_CONFIG=<studio.toml 的绝对路径>" -- "<虚拟环境 Python 的绝对路径>" "<Kit 目录的绝对路径>/server.py"
codex mcp get xiumi-wechat
```

工作台网页由 `studio.py` 提供；MCP 客户端通过标准输入输出（stdio）启动 `server.py`。单独使用 MCP 时无需启动网页服务。其他支持 stdio 的 Agent 客户端可使用相同的 `command`（Python）、`args`（server.py 路径）和 `env`（XIUMI_CONFIG）注册。

**新会话验证口令：** “请使用 xiumi-wechat 的 list_templates 列出模板，并告诉我调用是否成功。” 如果能调用但找不到团队文稿，优先核对 Web 与 MCP 的配置文件和工作区路径。
