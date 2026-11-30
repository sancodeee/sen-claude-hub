---
name: obsidian-solution-designer
description: Use when 用户要求为待实现的软件需求或系统变更编写或更新可供人工评审、开发 agent 实施的后端或全栈详细设计，包括前后端交互、REST 接口与数据库字段契约。普通笔记、调研、复盘、现状说明或单纯指定 Obsidian 存放位置不触发。
allowed-tools: Read, Grep, Glob, Bash
---

# 需求驱动详细方案设计

交付一份 Obsidian 设计文档。让评审者顺着实际场景判断业务行为是否正确，让开发者从同一场景找到完整、唯一的实现契约。保留工程实现空间，方法体、代码片段、伪代码、算法步骤、SQL 与迁移脚本均禁止进入成品。

## 查清会影响方案的事实

1. 确认待实现的变更、资料范围、后端或全栈模式和目标笔记。更新已有方案时，先盘点有效结论、双链与证据；知识库定位和更新规则见 [Obsidian 文档规则](references/obsidian-document-rules.md)。
2. 按[调研与证据规范](references/research-and-evidence.md)核对相关需求、现有调用链和真实接口、库表及配置。分清当前行为、目标变化和本次新增的设计决定。已确定的现状与目标差异属于本次改动；互相排斥的目标、缺失的关键约束才需要裁决。
3. 无法从指定资料核实且会改变行为、权限、字段、状态或一致性的缺口，集中询问并说明影响。阻塞未消除时停止正式交付，不写入知识库，不用假设填空。能够依据目标、约束及项目惯例作出的设计选择，由作者给出理由并明确为本次决定。

## 先写业务过程，再补开发契约

在临时文件中写作。按[质量与交接审查](references/design-quality-contract.md)组织开头和场景。标题使用业务动作或读者的问题，具体顺序由需求决定。简单改动保留一条主线即可。按场景选用[后端规范](references/backend-detailed-design.md)与[后端模板](assets/backend-design-template.md)；涉及页面交互时同时采用[全栈规范](references/fullstack-detailed-design.md)，改用[全栈模板](assets/fullstack-design-template.md)。

- 开头交代谁遇到什么问题、采用什么业务规则、用户会看到什么变化。会误判的边界给一个最小实例。来源和版本放在适当的元数据或末尾。
- 沿一个真实动作写清触发、调用、处理、数据结果、反馈与恢复，把决定结果的例外就近说清。用[流程与验收](references/diagrams-and-closure.md)关联相应验收，只有图能讲清顺序、状态或分支时才画图。
- 按[接口与数据契约](references/api-and-data-contract.md)定义本需求涉及的每个接口、字段、存储及约束。在影响读者判断的位置写结论，字段集中定义一次。字段、路由、错误码和类型可以用行内标识；用业务条件和可观察后果表达规则，禁止把实现逻辑换成逐行中文。
- 对纯本地操作、既有只读模型、无前端等情况，按真实边界裁剪；在场景内说清实际读写和结果即可。不要虚构接口、表、页面或异常，也不要为无关维度保留空栏目。

## 交付前验证

先做质量规范中的**评审者阅读**与**开发交接**两项走查。对照原始需求独立核对字段、前后端行为、异常结果和验收；发现冲突时回到资料或用户确认。人工语义走查与机械校验均通过，才将正式文档一次性写入目标位置。

运行脚本前初始化插件根目录。Claude Code 使用 `PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:?CLAUDE_PLUGIN_ROOT is not set}"`；Codex 将加载的 `SKILL.md` 所在目录向上两级的绝对路径赋给 `PLUGIN_ROOT`。执行 `python3 "${PLUGIN_ROOT:?PLUGIN_ROOT must be set}/skills/obsidian-solution-designer/scripts/validate_design_document.py" <临时文档> --mode <backend|fullstack>`。修复后重跑。交付时说明文件路径、模式、已核验基线和走查结果。
