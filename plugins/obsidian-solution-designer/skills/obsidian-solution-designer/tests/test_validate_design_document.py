from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from validate_design_document import main, validate_document


REQUEST_AND_RESPONSE = """成功返回 200。\n\n| 位置与字段 | 类型 | 约束与语义 |
| --- | --- | --- |
| Path id | long | 必填正整数，示例记录标识 |
| 返回 id | long | 非空，命中记录的标识 |"""
DATA_FIELDS = """| 字段名 | 类型 | 约束与含义 |
| --- | --- | --- |
| id | BIGINT | 主键，非空 |"""


OVERVIEW_DIAGRAM = """```mermaid
flowchart LR
    caller["调用方按标识查询"] --> auth{"允许读取该记录？"}
    auth -->|是| result["返回示例详情"]
    auth -->|否| denied["返回权限错误"]
```"""

VALID_DOCUMENT = """---
title: 示例详细设计方案
aliases:
  - 示例设计
tags:
  - sample
  - backend
  - interface-design
  - detailed-design
status: ready
version: v1.0
created: 2026-07-20
updated: 2026-07-20
last_verified: 2026-07-20
design_mode: backend
maturity: ready-for-implementation-design
related:
  - "[[示例需求]]"
source:
  repositories:
    - name: sample-backend
---

# 示例详细设计方案

> [!summary] 文档定位
> 作为实现设计基线。

## 1. 需求背景与设计目标
提供经过鉴权的示例查询能力，不调整现有写入流程。
### 需求依据
参考 [[示例需求]]。
## 2. 业务流程设计
### 2.1 业务全流程图

""" + OVERVIEW_DIAGRAM + """

调用方读取一条示例记录，权限决定是否返回详情。


| 场景 | 触发与主体 | 调用与契约 | 处理与数据状态 | 结果与反馈 | 异常恢复与验收 |
| --- | --- | --- | --- | --- | --- |
| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |

### FLOW-01 示例查询
调用方发起查询，服务校验后返回结果，失败时返回稳定错误码。
## 3. 业务规则设计
调用方只能查询其授权范围内的记录。

### ERR-01 查询失败恢复
参数错误由调用方修正，基础设施错误停止自动重试并告警。

## 4. 后端系统设计
请求由现有示例模块处理，数据仍归属该模块。

## 5. API 接口设计
### API-01 示例查询接口
`GET /api/examples/{id}` 返回示例详情。
""" + REQUEST_AND_RESPONSE + """
## 6. 数据库设计
### DATA-01 示例实体
沿用现有示例实体，不新增或调整数据库字段。
""" + DATA_FIELDS + """
## 7. 验收标准
### AC-01 示例查询验收
查询成功和参数错误场景均具有可观察结果。
"""

INTERACTION = """## 5. 前后端交互设计
### 查看示例详情
用户在详情页发起 API-01。页面成功时展示记录，越权时提示无权访问。
"""

VALID_FULLSTACK_DOCUMENT = VALID_DOCUMENT.replace("backend", "fullstack").replace(
    "## 5. API 接口设计", INTERACTION + "\n## 6. API 接口设计"
).replace("## 6. 数据库设计", "## 7. 数据库设计").replace("## 7. 验收标准", "## 8. 验收标准")


class ValidateDesignDocumentTest(unittest.TestCase):
    def validate_text(self, text: str, mode: str = "backend") -> list[str]:
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "design.md"
            path.write_text(text, encoding="utf-8")
            return validate_document(path, mode)

    def test_valid_backend_document_passes(self):
        self.assertEqual([], self.validate_text(VALID_DOCUMENT))

    def test_valid_fullstack_document_passes(self):
        self.assertEqual([], self.validate_text(VALID_FULLSTACK_DOCUMENT, "fullstack"))

    def test_overview_is_required_in_both_modes_even_if_local_section_has_a_diagram(self):
        for mode, document in (("backend", VALID_DOCUMENT), ("fullstack", VALID_FULLSTACK_DOCUMENT)):
            with self.subTest(mode=mode):
                moved = document.replace(OVERVIEW_DIAGRAM, "").replace(
                    "### FLOW-01 示例查询", "### FLOW-01 示例查询\n" + OVERVIEW_DIAGRAM
                )
                self.assertTrue(any("缺少有业务连线" in e for e in self.validate_text(moved, mode)))

    def test_only_a_connected_flowchart_counts_as_overview(self):
        for diagram in (
            "<!--\n" + OVERVIEW_DIAGRAM + "\n-->",
            "flowchart LR\n A --> B",
            "```mermaid\nsequenceDiagram\n A->>B: 查询\n```",
            "```mermaid\nflowchart TD\n A[只有一个节点]\n %% A --> B\n```",
            '```mermaid\nflowchart LR\n A["标签内 A --> B"]\n```',
            "```mermaid\nflowchart LR\n A[标签内 A --> B]\n```",
        ):
            with self.subTest(diagram=diagram):
                errors = self.validate_text(VALID_DOCUMENT.replace(OVERVIEW_DIAGRAM, diagram))
                self.assertTrue(any("缺少有业务连线" in e for e in errors))

    def test_graph_syntax_hexagonal_nodes_and_local_sequence_are_allowed(self):
        document = VALID_DOCUMENT.replace(
            OVERVIEW_DIAGRAM, "~~~mermaid\ngraph TB\n A{{校验权限}} -.->|通过| B[展示详情]\n~~~"
        ).replace("## 5. API 接口设计", "```mermaid\nsequenceDiagram\n 客户端->>服务: 查询详情\n```\n\n## 5. API 接口设计")
        self.assertEqual([], self.validate_text(document))

    def test_placeholder_inside_flowchart_is_reported(self):
        errors = self.validate_text(VALID_DOCUMENT.replace("调用方按标识查询", "{{实际入口}}"))
        self.assertTrue(any("图存在未替换占位符" in e for e in errors))

    def test_obsidian_comment_cannot_supply_the_overview(self):
        document = VALID_DOCUMENT.replace(OVERVIEW_DIAGRAM, "前文 %%\n" + OVERVIEW_DIAGRAM + "\n%% 后文。")
        self.assertTrue(any("缺少有业务连线" in e for e in self.validate_text(document)))

    def test_literal_percent_pairs_and_mermaid_comments_preserve_visible_content(self):
        document = VALID_DOCUMENT.replace("flowchart LR", "flowchart LR\n    %% 业务入口").replace(
            "### 2.1 业务全流程图", "### 2.1 业务全流程图\n文中的 `%%` 是字面量。%% 编写备注 %%"
        )
        self.assertEqual([], self.validate_text(document))

    def test_overview_must_be_first_and_unique(self):
        for preceding in ("### 入口详情\n说明入口。\n", "### 2.1 业务全流程图\n重复标题。\n"):
            document = VALID_DOCUMENT.replace("### 2.1 业务全流程图", preceding + "### 2.1 业务全流程图")
            self.assertTrue(any("首个三级标题" in e for e in self.validate_text(document)))

    def test_field_definitions_must_be_in_their_chapter(self):
        detail = "### DATA-01 示例实体\n沿用现有示例实体，不新增或调整数据库字段。\n" + DATA_FIELDS
        document = VALID_DOCUMENT.replace(detail, "见接口章节。").replace("## 6. 数据库设计", detail + "\n## 6. 数据库设计")
        self.assertIn("DATA-01 应定义在“数据库设计”章节", self.validate_text(document))

    def test_contract_field_tables_without_any_object_definition_are_reported(self):
        document = VALID_DOCUMENT.replace("### DATA-01 示例实体", "### 示例实体").replace("读取 DATA-01", "读取示例表")
        self.assertTrue(any("定义 DATA- 编号" in e for e in self.validate_text(document)))

    def test_pure_reuse_still_documents_consumed_fields(self):
        document = VALID_DOCUMENT.replace(DATA_FIELDS, "复用已核验的 examples.sql。")
        self.assertTrue(any("DATA-01" in e and "字段" in e for e in self.validate_text(document)))

    def test_non_http_contract_can_describe_its_transport(self):
        document = VALID_DOCUMENT.replace("`GET /api/examples/{id}` 返回示例详情。", "内部消息 topic 为 example.loaded，不开放公网 REST 接口。").replace(
            REQUEST_AND_RESPONSE, "| 事件字段 | 类型 | 含义 |\n| --- | --- | --- |\n| id | long | 命中记录的标识 |"
        )
        self.assertEqual([], self.validate_text(document))

    def test_response_field_cannot_supply_missing_path_input(self):
        document = VALID_DOCUMENT.replace("| Path id | long | 必填正整数，示例记录标识 |\n", "")
        self.assertTrue(any("路径参数 id" in e for e in self.validate_text(document)))

    def test_path_parameter_must_use_the_declared_location(self):
        for location in ("Query", "Body", "Header", "Cookie"):
            with self.subTest(location=location):
                document = VALID_DOCUMENT.replace("Path id", location + " id")
                self.assertTrue(any("路径参数 id" in e for e in self.validate_text(document)))
        document = VALID_DOCUMENT.replace(REQUEST_AND_RESPONSE, """成功返回 200。

| 参数位置 | 参数名 | 类型 |
| --- | --- | --- |
| 路径 | id | long |
| 返回 | id | long |""")
        self.assertEqual([], self.validate_text(document))

    def test_shared_cookie_or_error_contract_cannot_replace_success_response(self):
        document = VALID_DOCUMENT.replace("GET /api/examples/{id}", "GET /api/examples/mine")
        for fields in (
            "沿用 ERR-01 的会话字段。",
            "错误响应字段见 ERR-01。",
            "#### 错误响应\n| 字段名 | 类型 |\n| --- | --- |\n| message | string |",
        ):
            with self.subTest(fields=fields):
                errors = self.validate_text(document.replace(REQUEST_AND_RESPONSE, "成功返回 200。\n" + fields))
                self.assertTrue(any("API-01" in e and "字段" in e for e in errors))

    def test_shared_success_response_or_no_content_is_allowed(self):
        document = VALID_DOCUMENT.replace("GET /api/examples/{id}", "GET /api/examples/mine")
        for fields in ("成功返回 200，响应字段复用本章的示例详情响应结构。", "成功时返回 204，无响应体。"):
            with self.subTest(fields=fields):
                result = document.replace(REQUEST_AND_RESPONSE, fields)
                if "200" in fields:
                    result = result.replace("## 6. 数据库设计", "### 示例详情响应结构\n" + REQUEST_AND_RESPONSE + "\n## 6. 数据库设计")
                self.assertEqual([], self.validate_text(result))

    def test_missing_summary_is_reported(self):
        document = VALID_DOCUMENT.replace("> [!summary] 文档定位\n> 作为实现设计基线。", "")
        self.assertTrue(any("摘要" in e for e in self.validate_text(document)))

    def test_empty_summary_cannot_borrow_the_first_chapter(self):
        empty = VALID_DOCUMENT.replace("> 作为实现设计基线。", ">")
        self.assertTrue(any("摘要" in e for e in self.validate_text(empty)))
        filled = VALID_DOCUMENT.replace("> 作为实现设计基线。", ">\n> 调用方按授权范围查询。")
        self.assertEqual([], self.validate_text(filled))

    def test_database_chapter_can_explain_external_source_without_a_table(self):
        start = VALID_DOCUMENT.index("### DATA-01")
        end = VALID_DOCUMENT.index("## 7. 验收标准")
        document = VALID_DOCUMENT[:start] + "数据只来自 GET /examples，无持久化依赖。\n" + VALID_DOCUMENT[end:]
        self.assertEqual([], self.validate_text(document.replace("读取 DATA-01", "读取外部查询结果")))

    def test_fullstack_interaction_cannot_be_folded_into_another_chapter(self):
        document = VALID_FULLSTACK_DOCUMENT.replace("## 5. 前后端交互设计", "### 操作反馈")
        self.assertTrue(any("二级标题" in e for e in self.validate_text(document, "fullstack")))

    def test_database_and_api_are_separately_discoverable_and_ordered(self):
        for changed in (
            VALID_DOCUMENT.replace("## 6. 数据库设计", "### 数据归属与存储"),
            VALID_DOCUMENT.replace("## 6. 数据库设计", "## 6. 开发契约"),
            VALID_DOCUMENT.replace("## 6. 数据库设计", "## 7. 数据库设计"),
            VALID_DOCUMENT.replace("## 5. API 接口设计", "## 6. 数据库设计\n说明。\n## 5. API 接口设计"),
        ):
            with self.subTest(changed=changed):
                self.assertTrue(any("二级标题" in e for e in self.validate_text(changed)))

    def test_body_title_must_match_frontmatter_title(self):
        for document in (
            VALID_DOCUMENT.replace("# 示例详细设计方案\n\n", ""),
            VALID_DOCUMENT.replace("# 示例详细设计方案", "# 另一个详细设计方案"),
        ):
            with self.subTest(document=document):
                errors = self.validate_text(document)
                self.assertTrue(any("正文一级标题" in error for error in errors))

    def test_utf8_bom_before_frontmatter_is_allowed(self):
        self.assertEqual([], self.validate_text("\ufeff" + VALID_DOCUMENT))

    def test_body_must_have_exactly_one_level_one_title(self):
        errors = self.validate_text(VALID_DOCUMENT + "\n# 重复一级标题\n重复内容。\n")
        self.assertTrue(any("只能包含一个" in error for error in errors))

    def test_heading_inside_html_comment_does_not_count(self):
        document = VALID_DOCUMENT.replace(
            "# 示例详细设计方案\n\n",
            "<!--\n# 示例详细设计方案\n-->\n\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("正文一级标题" in error for error in errors))

    def test_required_semantic_section_must_have_content(self):
        document = VALID_DOCUMENT.replace(
            "## 4. 后端系统设计\n请求由现有示例模块处理，数据仍归属该模块。\n",
            "## 4. 后端系统设计\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("后端系统设计" in error and "内容为空" in error for error in errors))

    def test_html_comment_does_not_count_as_section_content(self):
        document = VALID_DOCUMENT.replace(
            "## 4. 后端系统设计\n请求由现有示例模块处理，数据仍归属该模块。\n",
            "## 4. 后端系统设计\n<!-- 仅供模板作者阅读 -->\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("后端系统设计" in error and "内容为空" in error for error in errors))

    def test_titled_bare_callout_does_not_count_as_section_content(self):
        document = VALID_DOCUMENT.replace(
            "## 4. 后端系统设计\n请求由现有示例模块处理，数据仍归属该模块。\n",
            "## 4. 后端系统设计\n> [!note] 架构说明\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("后端系统设计" in error and "内容为空" in error for error in errors))

    def test_empty_table_row_does_not_count_as_section_content(self):
        document = VALID_DOCUMENT.replace(
            "## 4. 后端系统设计\n请求由现有示例模块处理，数据仍归属该模块。\n",
            "## 4. 后端系统设计\n| 模块 | 职责 |\n| --- | --- |\n|  |  |\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("后端系统设计" in error and "内容为空" in error for error in errors))

    def test_empty_markdown_structure_does_not_count_as_section_content(self):
        document = VALID_DOCUMENT.replace(
            "## 4. 后端系统设计\n请求由现有示例模块处理，数据仍归属该模块。\n",
            "## 4. 后端系统设计\n> [!note] 架构说明\n>\n-\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("后端系统设计" in error and "内容为空" in error for error in errors))

    def test_flow_and_acceptance_link_without_navigation(self):
        table = """| 场景 | 触发与主体 | 调用与契约 | 处理与数据状态 | 结果与反馈 | 异常恢复与验收 |
| --- | --- | --- | --- | --- | --- |
| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |

"""
        direct = VALID_DOCUMENT.replace(table, "").replace(
            "### FLOW-01 示例查询\n", "### 示例查询（FLOW-01）\n通过 API-01 读取 DATA-01；失败见 ERR-01。\n"
        ).replace("### AC-01 示例查询验收\n", "### 示例查询验收（AC-01）\n核对 FLOW-01。\n")
        self.assertEqual([], self.validate_text(direct))
        self.assertTrue(any("未关联" in e for e in self.validate_text(direct.replace("核对 FLOW-01。", ""))))

    def test_closure_references_must_resolve_to_defined_sections(self):
        document = VALID_DOCUMENT.replace(
            "### API-01 示例查询接口",
            "### API-02 示例查询接口",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("API-01" in error and "未定义" in error for error in errors))

    def test_chinese_adjacent_closure_reference_must_resolve(self):
        errors = self.validate_text(VALID_DOCUMENT + "\n该步骤关联API-99接口。\n")
        self.assertTrue(any("API-99" in error and "未定义" in error for error in errors))

    def test_optional_api_data_and_error_identifiers_may_be_omitted(self):
        document = VALID_DOCUMENT.replace(
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | 模块内本地动作 | 读取内存快照，不持久化且不改变业务状态 | 返回查询结果 | 失败直接返回调用方；AC-01 |",
        ).replace(
            "## 5. API 接口设计\n### API-01 示例查询接口\n`GET /api/examples/{id}` 返回示例详情。\n" + REQUEST_AND_RESPONSE,
            "## 5. API 接口设计\n本场景为模块内本地动作，不新增或调整接口。",
        ).replace(
            "## 6. 数据库设计\n### DATA-01 示例实体\n沿用现有示例实体，不新增或调整数据库字段。\n" + DATA_FIELDS,
            "## 6. 数据库设计\n本场景只读取内存快照，不访问或调整持久化数据。",
        ).replace(
            "### ERR-01 查询失败恢复\n参数错误由调用方修正，基础设施错误停止自动重试并告警。",
            "失败直接返回调用方，不建立跨流程统一错误策略。",
        )
        self.assertEqual([], self.validate_text(document))

    def test_closure_navigation_row_must_link_flow_and_acceptance(self):
        document = VALID_DOCUMENT.replace(
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
            "| 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01 |",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("FLOW" in error and "AC" in error for error in errors))

    def test_closure_navigation_flow_must_be_in_first_cell(self):
        document = VALID_DOCUMENT.replace(
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
            "| 示例查询 | 已授权 FLOW-01 调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("FLOW" in error and "首列" in error for error in errors))

    def test_closure_navigation_cells_must_be_populated(self):
        document = VALID_DOCUMENT.replace(
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
            "| FLOW-01 示例查询 | 已授权调用方发起查询 |  | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("闭环导航行单元格不能为空" in error for error in errors))

    def test_closure_acceptance_must_be_in_acceptance_cell(self):
        document = VALID_DOCUMENT.replace(
            "| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |",
            "| FLOW-01 示例查询；AC-01 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；失败后停止重试 |",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("AC" in error and "验收列" in error for error in errors))

    def test_document_must_have_exactly_one_closure_navigation_table(self):
        duplicate_table = """
| 场景 | 触发与主体 | 调用与契约 | 处理与数据状态 | 结果与反馈 | 异常恢复与验收 |
| --- | --- | --- | --- | --- | --- |
| FLOW-01 示例查询 | 已授权调用方发起查询 | API-01 | 示例模块读取 DATA-01，不改变业务状态 | 返回查询结果 | ERR-01；AC-01 |
"""
        errors = self.validate_text(VALID_DOCUMENT + duplicate_table)
        self.assertTrue(any("闭环导航表只能包含一张" in error for error in errors))

    def test_ready_document_rejects_template_only_instructions(self):
        for marker in ("落盘门禁", "本文件仅为骨架", "模板骨架"):
            with self.subTest(marker=marker):
                document = VALID_DOCUMENT.replace(
                    "> 作为实现设计基线。",
                    f"> 作为实现设计基线。\n\n> [!important] {marker}",
                )
                errors = self.validate_text(document)
                self.assertTrue(any("模板编写说明" in error for error in errors))

    def test_closure_definition_allows_chinese_colon_after_identifier(self):
        document = VALID_DOCUMENT
        for identifier, title in (
            ("FLOW-01", "示例查询"),
            ("API-01", "示例查询接口"),
            ("DATA-01", "示例实体"),
            ("ERR-01", "查询失败恢复"),
            ("AC-01", "示例查询验收"),
        ):
            document = document.replace(
                f"### {identifier} {title}",
                f"### {identifier}：{title}",
            )
        self.assertEqual([], self.validate_text(document))

    def test_closure_identifier_must_not_be_defined_twice(self):
        document = VALID_DOCUMENT.replace(
            "### API-01 示例查询接口\n`GET /api/examples/{id}` 返回示例详情。",
            "### API-01 示例查询接口\n`GET /api/examples/{id}` 返回示例详情。\n\n"
            "### API-01 重复定义\n重复的接口定义。",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("API-01" in error and "重复定义" in error for error in errors))

    def test_closure_definition_must_have_content(self):
        document = VALID_DOCUMENT.replace(
            "### API-01 示例查询接口\n`GET /api/examples/{id}` 返回示例详情。\n" + REQUEST_AND_RESPONSE + "\n",
            "### API-01 示例查询接口\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("API-01" in error and "内容为空" in error for error in errors))

    def test_missing_frontmatter_field_fails(self):
        errors = self.validate_text(VALID_DOCUMENT.replace("version: v1.0\n", ""))
        self.assertTrue(any("version" in error for error in errors))

    def test_duplicate_top_level_frontmatter_key_fails(self):
        document = VALID_DOCUMENT.replace("status: ready\n", "status: ready\nstatus: draft\n")
        errors = self.validate_text(document)
        self.assertTrue(any("status" in error and "重复" in error for error in errors))

    def test_required_scalar_frontmatter_value_must_not_be_empty(self):
        for key, value in (
            ("version", "v1.0"),
            ("created", "2026-07-20"),
            ("updated", "2026-07-20"),
            ("last_verified", "2026-07-20"),
        ):
            with self.subTest(key=key):
                document = VALID_DOCUMENT.replace(f"{key}: {value}\n", f"{key}:\n")
                errors = self.validate_text(document)
                self.assertTrue(any(key in error and "不能为空" in error for error in errors))

    def test_yaml_null_scalar_is_treated_as_empty(self):
        for key, value, null_value in (
            ("version", "v1.0", "null"),
            ("created", "2026-07-20", "~"),
            ("updated", "2026-07-20", '""'),
        ):
            with self.subTest(key=key, null_value=null_value):
                document = VALID_DOCUMENT.replace(f"{key}: {value}\n", f"{key}: {null_value}\n")
                errors = self.validate_text(document)
                self.assertTrue(any(key in error and "不能为空" in error for error in errors))

    def test_yaml_inline_comment_on_scalar_is_allowed(self):
        document = VALID_DOCUMENT.replace("status: ready\n", "status: ready # 正式文档\n")
        self.assertEqual([], self.validate_text(document))

    def test_mode_mismatch_fails(self):
        errors = self.validate_text(VALID_DOCUMENT, "fullstack")
        self.assertTrue(any("design_mode" in error for error in errors))

    def test_placeholder_and_unclosed_fence_fail(self):
        text = VALID_DOCUMENT + "\n## 补充\n{{value}}\n```mermaid\nflowchart LR\n"
        errors = self.validate_text(text)
        self.assertTrue(any("占位符" in error for error in errors))
        self.assertTrue(any("代码块" in error for error in errors))

    def test_frontmatter_placeholders_fail(self):
        for placeholder in ("{{文档标题}}", "【待填写文档标题】", "TODO"):
            with self.subTest(placeholder=placeholder):
                document = VALID_DOCUMENT.replace("title: 示例详细设计方案", f"title: {placeholder}")
                errors = self.validate_text(document)
                self.assertTrue(any("Frontmatter" in error and "占位符" in error for error in errors))

    def test_real_chinese_bracketed_copy_is_not_a_placeholder(self):
        document = VALID_DOCUMENT.replace(
            "> 作为实现设计基线。",
            "> 页面成功后展示【操作成功】，该文案已经确认。",
        )
        self.assertEqual([], self.validate_text(document))

    def test_real_templates_fail_when_frontmatter_contains_placeholders(self):
        assets = SKILL_ROOT / "assets"
        for filename, mode in (
            ("backend-design-template.md", "backend"),
            ("fullstack-design-template.md", "fullstack"),
        ):
            with self.subTest(filename=filename):
                with TemporaryDirectory() as temp_dir:
                    path = Path(temp_dir) / filename
                    path.write_text((assets / filename).read_text(encoding="utf-8"), encoding="utf-8")
                    errors = validate_document(path, mode)
                self.assertTrue(any("Frontmatter" in error and "占位符" in error for error in errors))
                for error in errors:
                    self.assertFalse(any(fragment in error for fragment in (
                        "二级标题", "首个三级标题", "缺少有业务连线", "表格分隔行", "列数不一致", "缺少有效数据行"
                    )), error)

    def test_table_separator_column_mismatch_fails(self):
        text = VALID_DOCUMENT + "\n| 字段名 | 类型 | 业务语义 |\n| --- | --- |\n"
        errors = self.validate_text(text)
        self.assertTrue(any("表格分隔行与表头列数不一致" in error for error in errors))

    def test_table_without_data_rows_fails(self):
        text = VALID_DOCUMENT + "\n| 字段名 | 类型 |\n| --- | --- |\n"
        errors = self.validate_text(text)
        self.assertTrue(any("表格缺少有效数据行" in error for error in errors))

    def test_table_data_row_column_mismatch_fails(self):
        text = VALID_DOCUMENT + "\n| 字段名 | 类型 | 业务语义 |\n| --- | --- | --- |\n| id | long |\n"
        errors = self.validate_text(text)
        self.assertTrue(any("数据行与表头列数不一致" in error for error in errors))

    def test_consistent_table_passes(self):
        text = VALID_DOCUMENT + "\n| 字段名 | 类型 | 业务语义 |\n| --- | --- | --- |\n| id | long | 主键 |\n"
        self.assertEqual([], self.validate_text(text))

    def test_unrelated_body_link_fails(self):
        errors = self.validate_text(VALID_DOCUMENT + "\n参考 [[未登记资料]]。\n")
        self.assertTrue(any("未登记资料" in error for error in errors))

    def test_related_link_must_be_used_in_body(self):
        document = VALID_DOCUMENT.replace(
            "related:\n  - \"[[示例需求]]\"\n",
            "related:\n  - \"[[示例需求]]\"\n  - \"[[未使用资料]]\"\n",
        )
        errors = self.validate_text(document)
        self.assertTrue(any("未使用资料" in error and "正文未使用" in error for error in errors))

    def test_related_comparison_normalizes_alias_and_heading(self):
        for body_link in ("[[示例需求|需求说明]]", "[[示例需求#范围|需求范围]]"):
            with self.subTest(body_link=body_link):
                document = VALID_DOCUMENT.replace("[[示例需求]]。", f"{body_link}。")
                self.assertEqual([], self.validate_text(document))

    def test_pending_section_fails(self):
        errors = self.validate_text(VALID_DOCUMENT + "\n## 待确认问题\n- 字段语义未知\n")
        self.assertTrue(any("待确认" in error for error in errors))

    def test_corrected_history_heading_does_not_count_as_pending(self):
        document = VALID_DOCUMENT + "\n### 已校正：原待确认项\n该事项已经依据最新基线完成校正。\n"
        self.assertEqual([], self.validate_text(document))

    def test_flow_style_tags_and_related_pass(self):
        document = VALID_DOCUMENT.replace(
            "tags:\n  - sample\n  - backend\n  - interface-design\n  - detailed-design\n",
            "tags: [sample, backend, interface-design, detailed-design]\n",
        ).replace(
            "related:\n  - \"[[示例需求]]\"\n",
            "related: [\"[[示例需求]]\"]\n",
        )
        self.assertEqual([], self.validate_text(document))

    def test_quoted_block_style_tags_pass(self):
        document = VALID_DOCUMENT.replace("  - backend\n", '  - "backend"\n').replace(
            "  - detailed-design\n",
            '  - "detailed-design"\n',
        )
        self.assertEqual([], self.validate_text(document))

    def test_implementation_snippets_are_rejected(self):
        snippets = (
            "~~~java\nreturn booking;\n~~~",
            "> ~~~sql\n> SELECT id FROM bookings;\n> ~~~",
            "    ~~~\nif valid then accept\n    ~~~",
            "- ~~~python\n    print(1)\n    ~~~",
            "行内 \x60ALTER TABLE booking ADD state INT\x60",
            "    def cancel(booking):",
            "    booking.cancel()",
            "业务说明：\x60return result;\x60",
            "<pre>cancelBooking()</pre>",
            "~~~mermaid\nSELECT id FROM bookings\n~~~",
        )
        for snippet in snippets:
            with self.subTest(snippet=snippet):
                errors = self.validate_text(VALID_DOCUMENT + "\n" + snippet)
                self.assertTrue(any("实现" in e or "设计图声明" in e for e in errors))

    def test_diagram_and_declarative_identifiers_are_allowed(self):
        diagram = "\n> ~~~mermaid\n> sequenceDiagram\n>   Page->>Service: GET /bookings/{id}\n> ~~~"
        self.assertEqual([], self.validate_text(VALID_DOCUMENT + diagram))

    def test_business_titles_and_only_one_global_diagram(self):
        document = VALID_FULLSTACK_DOCUMENT.replace("### FLOW-01 示例查询", "### 读者查询详情（FLOW-01）")
        self.assertEqual(1, document.count("```mermaid"))
        self.assertEqual([], self.validate_text(document, "fullstack"))

    def test_flow_cannot_borrow_a_nested_acceptance_as_its_only_content(self):
        document = VALID_DOCUMENT + "\n## 保存（FLOW-02）\n### 保存成功（AC-02）\n核对 FLOW-02 的状态。"
        self.assertTrue(any("内容为空: FLOW-02" in e for e in self.validate_text(document)))

    def test_contracts_require_field_evidence(self):
        for block, identifier in ((REQUEST_AND_RESPONSE, "API-01"), (DATA_FIELDS, "DATA-01")):
            with self.subTest(identifier=identifier):
                errors = self.validate_text(VALID_DOCUMENT.replace(block, ""))
                self.assertTrue(any(identifier in e and "字段" in e for e in errors))

    def test_isolated_contract_fails(self):
        errors = self.validate_text(VALID_DOCUMENT + "\n### 无人消费的事件（API-09）\n定时发送事件。")
        self.assertIn("契约未关联业务流程: API-09", errors)

    def test_fullstack_requires_evidence_of_user_interaction(self):
        backend = VALID_DOCUMENT.replace("backend", "fullstack")
        self.assertTrue(any("用户入口" in e for e in self.validate_text(backend, "fullstack")))

    def test_no_content_response_still_requires_path_parameter(self):
        document = VALID_DOCUMENT.replace(REQUEST_AND_RESPONSE, "成功返回 204，无响应体。")
        self.assertTrue(any("路径参数 id" in e for e in self.validate_text(document)))

    def test_contract_field_cells_must_contain_a_name_and_type(self):
        errors = self.validate_text(VALID_DOCUMENT.replace("| id | BIGINT |", "| id |  |"))
        self.assertTrue(any("DATA-01" in e and "字段" in e for e in errors))

    def test_request_fields_alone_do_not_define_the_response(self):
        document = VALID_DOCUMENT.replace("| 返回 id | long | 非空，命中记录的标识 |\n", "")
        self.assertTrue(any("缺少响应字段" in e for e in self.validate_text(document)))

    def test_rest_transport_requires_method_route_and_success_status(self):
        document = VALID_DOCUMENT.replace("GET /api/examples/{id}", "REST 接口").replace("成功返回 200。", "")
        errors = self.validate_text(document)
        for message in ("HTTP 方法", "资源路径", "成功 HTTP 状态码"):
            self.assertTrue(any(message in e for e in errors))

    def test_route_and_http_status_also_identify_a_rest_contract(self):
        document = VALID_DOCUMENT.replace("GET /api/examples/{id}", "/api/examples/{id}")
        self.assertIn("API-01 缺少 HTTP 方法", self.validate_text(document))

    def test_cli_exit_codes_are_automated(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "design.md"
            path.write_text(VALID_DOCUMENT, encoding="utf-8")
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(0, main([str(path), "--mode", "backend"]))
            self.assertIn("OK:", stdout.getvalue())

            path.write_text(VALID_DOCUMENT + "\n## 待确认问题\n", encoding="utf-8")
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(1, main([str(path)]))
            self.assertIn("待确认", stderr.getvalue())

            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(2, main([str(Path(temp_dir) / "missing.md")]))
            self.assertIn("无法读取文档", stderr.getvalue())

            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as context:
                main([str(path), "--mode", "invalid"])
            self.assertEqual(2, context.exception.code)


if __name__ == "__main__":
    unittest.main()
