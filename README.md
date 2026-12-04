# IAIR&CAI 新媒体工作室 Toolbox

工作室工具与配套 Agent 技能。首个工具为笺台 Studio Kit，支持从秀米选模板、编辑公众号稿件、保存阶段版本及生成手机明暗校样。

- [笺台部署与使用](tools/studio-kit/STUDIO.md)
- [公众号排版 Skill](skills/xiumi-wechat-studio/SKILL.md)
- [工作室经验 Wiki](https://iair-cai-media-studio.github.io/wiki/)

## 接入 MCP

在 Kit 的 Python 环境中安装 requirements.txt；在 MCP 客户端注册 stdio 服务，command 指向该环境的 Python，args 传入 server.py 的绝对路径。让 Web 进程和 MCP 进程读取同一份 XIUMI_CONFIG。将 skills/xiumi-wechat-studio 复制到 Agent 的技能目录即可使用配套工作流。
