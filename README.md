# sen-claude-hub

> 一个同时面向 **Claude Code** 与 **Codex** 的个人插件市场（Plugin Marketplace）。

Claude Code 和 Codex 通过各自的市场清单分发同一组插件。两端共享每个插件的技能文件。

## ✨ 特性

- 市场收录 **9 个可按需安装的插件**，覆盖代码规范、自动化测试、数据爬取、运维、旅行规划、详细方案设计和简历写作等场景。
- Claude Code 提供插件斜杠命令。Codex 可以根据任务描述选择技能，也可以用技能名显式调用，例如 `$trip-forge`。
- 部分插件需要额外的运行环境。例如，Jenkins CLI 需要 Java 和目标服务的 CLI JAR。参见 [Jenkins CLI 安装说明](./plugins/jenkins-cli/README.md)。

## 📦 插件清单

| 插件 | 版本 | 分类 | 作用 |
|------|------|------|------|
| `global-java-code-style` | 1.0.0 | Developer Tools | 通用 Java 编码、架构、异常处理、测试与安全规范 |
| `fintorq-code-style` | 1.1.4 | Developer Tools | Fintorq 项目代码规范，不含业务规则或业务内容验收 |
| `agent-browser-integration-testing` | 1.0.0 | Productivity | 基于 agent-browser CLI 的浏览器自动化与端到端集成测试 |
| `byd-vehicle-scrape` | 1.0.0 | Data | 爬取比亚迪车型配置与价格数据并生成 MySQL SQL |
| `jenkins-cli` | 1.0.2 | Productivity | 本机 Jenkins CLI 使用指南与高风险操作边界控制 |
| `git-worktree-helper` | 2.1.5 | Productivity | 创建 / 清理 Git worktree 并同步本地代理与项目配置 |
| `trip-forge` | 1.8.2 | Productivity | 调研并生成自包含、移动端优先的 HTML 旅行攻略报告，支持按天横滑与全程展开 |
| `obsidian-solution-designer` | 3.0.0 | Productivity | 以全流程图说明业务，分章定义 API、数据库字段与可观察的验收结果 |
| `resume-forge` | 1.0.1 | Productivity | 基于真实材料撰写、优化或审阅中文 Markdown 简历，并可按 JD 定制 |

## 🚀 快速开始

以安装 `trip-forge` 为例，在 **Claude Code 会话**中运行以下命令。

```text
/plugin marketplace add sancodeee/sen-claude-hub
/plugin install trip-forge@sen-claude-hub
```

使用 **Codex CLI** 时，在终端依次克隆仓库、注册本地市场并安装插件。

```bash
git clone https://github.com/sancodeee/sen-claude-hub.git
codex plugin marketplace add ./sen-claude-hub
codex plugin add trip-forge@sen-claude-hub
```

完整步骤、逐插件调用示例与故障排查，请阅读使用指南。

## 📖 使用指南

- 🇬🇧 English: [USAGE.en.md](./USAGE.en.md)
- 🇨🇳 中文: [USAGE.zh.md](./USAGE.zh.md)

## 🗂️ 目录结构

```text
sen-claude-hub/
├── .claude-plugin/
│   └── marketplace.json        # Claude Code 市场清单
├── .agents/
│   └── plugins/
│       └── marketplace.json    # Codex 市场清单
└── plugins/                    # 所有插件源码
    └── <plugin-name>/
        ├── .claude-plugin/plugin.json   # Claude Code 插件清单
        ├── .codex-plugin/plugin.json    # Codex 插件清单（含 interface 元数据）
        ├── commands/                    # Claude Code 斜杠命令
        └── skills/                      # 两端共享的技能与配套资源
```

- `.claude-plugin/marketplace.json`：供 Claude Code 解析的市场与插件索引。
- `.agents/plugins/marketplace.json`：供 Codex 解析的市场与插件索引。
- `plugins/*`：每个插件的清单、命令和技能源码。

## 👤 作者与仓库

- 作者：sen（<https://github.com/sancodeee>）
- 仓库：<https://github.com/sancodeee/sen-claude-hub>
