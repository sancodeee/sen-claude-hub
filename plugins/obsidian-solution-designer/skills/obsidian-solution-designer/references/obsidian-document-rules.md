# Obsidian 文档与更新

按用户指定的位置交付；仅提及工作知识库时使用 `/Users/sen/Documents/workfile/汽车金融/obsidian-work-knowledgebase`。先抽读目标目录内相关笔记，复用命名、标签和双链。多个合理目的地无法区分时询问。更新已指定的原文件。

YAML 包含 title、aliases、tags、status、version、created、updated、last_verified、design_mode、maturity、related、source。成熟状态为 ready，maturity 为 ready-for-implementation-design，模式为 backend 或 fullstack。标签含实际业务域、模式和 detailed-design。source 只登记实际核验的仓库/分支/提交、真实库名与环境、需求版本或其他依据。没有实际关联笔记时 related 用空列表。正文的笔记双链与 related 一致，页内跳转不登记。代码路径和字段用行内标识。

正文以与 title 相同的唯一 H1 开头，其后以 summary callout 说明业务问题和设计结论。引用笔记时就近说明用途，资料多时可在末尾集中索引。版本和日期只在 YAML 维护，默认不在正文增加校正流水。原先标为缺口且已解决的事实，按知识库惯例移至已校正小节。

更新旧结构的方案时，将原有场景、接口、数据库和验收内容分别归入对应的正式章节。在临时文件对照原结论、来源、仍有效的双链、字段、验收和必要图，逐项找到保留或迁移位置。有效实现约束如原以代码、伪代码或 SQL 承载，提取其业务行为和字段约束后移除片段；无需保留失效行为或实现写法。保留 created，更新版本与核验日期。走查及校验通过后一次性落盘。
