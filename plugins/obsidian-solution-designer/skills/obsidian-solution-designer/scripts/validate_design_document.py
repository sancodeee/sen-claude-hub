#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


REQUIRED_FRONTMATTER = (
    "title", "aliases", "tags", "status", "version", "created", "updated",
    "last_verified", "design_mode", "maturity", "related", "source",
)
REQUIRED_SCALAR_FRONTMATTER = (
    "title", "status", "version", "created", "updated", "last_verified",
    "design_mode", "maturity",
)
PLACEHOLDER_PATTERNS = (
    re.compile(r"\b(?:TODO|TBD|FIXME)\b", re.IGNORECASE),
    re.compile(r"\{\{[^{}]+}}"),
    re.compile(r"【(?:待填写|待补充|请填写|请补充|占位)[^】]*】", re.IGNORECASE),
)
TEMPLATE_ONLY_MARKERS = ("落盘门禁", "本文件仅为骨架", "模板骨架")


def split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("缺少 YAML Frontmatter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("YAML Frontmatter 未闭合")
    return text[4:end], text[end + 5:]


def top_level_values(frontmatter: str, key: str) -> list[str]:
    return re.findall(rf"(?m)^{re.escape(key)}:[ \t]*(.*?)[ \t]*$", frontmatter)


def strip_yaml_inline_comment(value: str) -> str:
    quote: str | None = None
    escaped = False
    for index, character in enumerate(value):
        if quote:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
        elif character in {"\"", "'"}:
            quote = character
        elif character == "#" and (index == 0 or value[index - 1].isspace()):
            return value[:index].rstrip()
    return value.strip()


def is_yaml_null_scalar(value: str) -> bool:
    value = strip_yaml_inline_comment(value).strip()
    if not value:
        return True
    if value[0] in {"\"", "'"}:
        return len(value) >= 2 and value[-1] == value[0] and not value[1:-1]
    return value == "~" or value.lower() == "null"


def scalar_value(frontmatter: str, key: str) -> str | None:
    match = re.search(rf"(?m)^{re.escape(key)}:[ \t]*(.*?)[ \t]*$", frontmatter)
    if not match:
        return None
    return strip_yaml_inline_comment(match.group(1)).strip().strip("\"'")


def list_block(frontmatter: str, key: str) -> str:
    match = re.search(
        rf"(?ms)^{re.escape(key)}:\s*\n((?:^[ \t]+.*\n?)*)",
        frontmatter,
    )
    if match:
        return match.group(1)

    match = re.search(rf"(?m)^{re.escape(key)}:\s*(\[[^\n]*])\s*$", frontmatter)
    if not match:
        return ""
    return "".join(f"  - {value}\n" for value in flow_sequence_values(match.group(1)))


def flow_sequence_values(value: str) -> list[str]:
    if not value.startswith("[") or not value.endswith("]"):
        return []

    values: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    for character in value[1:-1]:
        if quote:
            current.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
        elif character in {"\"", "'"}:
            quote = character
            current.append(character)
        elif character == ",":
            values.append("".join(current).strip().strip("\"'"))
            current = []
        else:
            current.append(character)
    if quote:
        return []
    values.append("".join(current).strip().strip("\"'"))
    return [item for item in values if item]


TABLE_SEPARATOR_PATTERN = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
UNESCAPED_PIPE_PATTERN = re.compile(r"(?<!\\)\|")


def table_column_count(row: str) -> int:
    return len(UNESCAPED_PIPE_PATTERN.findall(row.strip())) - 1


def table_row_has_content(row: str) -> bool:
    cells = table_cells(row)
    return any(cell.strip() for cell in cells)


def table_cells(row: str) -> list[str]:
    return UNESCAPED_PIPE_PATTERN.split(row.strip().strip("|"))


def validate_tables(prose: str) -> list[str]:
    """校验表格列数和有效数据行；成熟文档不得保留坏表或空表。"""
    errors: list[str] = []
    lines = prose.splitlines()
    for index in range(1, len(lines)):
        line = lines[index].strip()
        if not TABLE_SEPARATOR_PATTERN.match(line):
            continue
        header = lines[index - 1].strip()
        if not header.startswith("|"):
            continue
        header_columns = table_column_count(header)
        separator_columns = table_column_count(line)
        if header_columns > 0 and header_columns != separator_columns:
            errors.append(
                f"表格分隔行与表头列数不一致（表头 {header_columns} 列 / 分隔行 {separator_columns} 列）: {header[:40]}"
            )
        row_index = index + 1
        has_data_row = False
        while row_index < len(lines) and lines[row_index].strip().startswith("|"):
            row = lines[row_index].strip()
            if not TABLE_SEPARATOR_PATTERN.match(row) and table_row_has_content(row):
                has_data_row = True
                row_columns = table_column_count(row)
                if header_columns > 0 and row_columns != header_columns:
                    errors.append(
                        f"表格数据行与表头列数不一致（表头 {header_columns} 列 / 数据行 {row_columns} 列）: {row[:40]}"
                    )
            row_index += 1
        if not has_data_row:
            errors.append(f"表格缺少有效数据行: {header[:40]}")
    return errors


FENCE_OPEN_PATTERN = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$", re.MULTILINE)


def fence_close_pattern(marker: str) -> re.Pattern[str]:
    return re.compile(rf"^[ \t]*{re.escape(marker[0])}{{{len(marker)},}}[ \t]*$")


# 只匹配明确的实现语法；自然语言描述的业务算法与约束由交接走查判断。
IMPLEMENTATION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    r"(?:CREATE|ALTER|DROP|TRUNCATE)\s+(?:TABLE|INDEX|VIEW)\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?[\w\`\"]+"
    r"|INSERT\s+INTO\s+[\w\`\"]+|UPDATE\s+[\w.\`\"]+\s+SET\s+|DELETE\s+FROM\s+[\w\`\"]+"
    r"|SELECT\s+(?:DISTINCT\s+)?[\w.*\`(),\s]+?\s+FROM\s+[\w\`\"]+"
    r"|(?:if|for|while)\s*\([^)\n]+\)\s*\{|(?:def|function)\s+\w+\s*\([^)\n]*\)\s*[:{]"
    r"|(?:public|private|protected)\s+(?:static\s+)?[\w<>\[\].]+\s+\w+\s*\([^)\n]*\)\s*\{"
    r"|(?:return|throw\s+new|const|let|var)\s+[\w.$(\x22\x27][^;\n]*;"
    r"|(?:^|[\x60>])\s*(?:return\s+[A-Za-z_]\w*(?:\([^)]*\))?|[\w.]+\([^()\n]*\);)\s*(?:\x60|$)"
    r"|(?:if|elif|while|for)\s+[A-Za-z_][^\n:]{0,100}:\s*(?:$|\x60)"
    r")", re.IGNORECASE,
)
DIAGRAM_TYPES = re.compile(
    r"^(?:flowchart|graph|sequenceDiagram|stateDiagram(?:-v2)?|erDiagram|classDiagram|journey|"
    r"timeline|gantt|mindmap|C4\w+|block-beta|architecture-beta|requirementDiagram)\b"
)


def review_code_blocks(body: str) -> tuple[str, list[str]]:
    """从结构检查中剔除图块，并单独检查实现片段与围栏完整性。"""
    lines: list[str] = []
    errors: list[str] = []
    marker = ""
    is_diagram = False
    diagram_started = False
    in_list = False
    for number, line in enumerate(body.splitlines(), 1):
        content = re.sub(r"^(?:[ \t]*>[ \t]?)+", "", line)
        if marker:
            if fence_close_pattern(marker).match(content):
                if is_diagram and not diagram_started:
                    errors.append(f"空 Mermaid 图（正文第 {number} 行）")
                marker = ""
            elif is_diagram and content.strip() and not content.lstrip().startswith("%%"):
                if not diagram_started and not DIAGRAM_TYPES.match(content.strip()):
                    errors.append(f"Mermaid 块缺少设计图声明（正文第 {number} 行）")
                diagram_started = True
                if IMPLEMENTATION_PATTERN.search(content):
                    errors.append(f"设计图包含实现片段（正文第 {number} 行）")
            lines.append("")
            continue
        opening = FENCE_OPEN_PATTERN.match(re.sub(r"^[ \t]*(?:[-+*]|\d+[.)])\s+", "", content))
        if opening:
            marker = opening.group(2)
            is_diagram = opening.group(3).strip().lower() == "mermaid"
            diagram_started = False
            if not is_diagram:
                errors.append(f"设计文档禁止实现代码块，请用字段表或业务规则表达（正文第 {number} 行）")
            lines.append("")
            continue
        if content.strip():
            if re.match(r"^[ \t]*(?:[-+*]|\d+[.)])\s+", content):
                in_list = True
            elif not content.startswith((" ", "\t")):
                in_list = False
            elif not in_list and re.match(r"^(?: {4}|\t)\S*", content):
                errors.append(f"设计文档包含缩进实现代码块（正文第 {number} 行）")
        if IMPLEMENTATION_PATTERN.search(content) or re.search(r"<(?:pre|script)(?:\s|>)", content, re.I):
            errors.append(f"设计文档包含实现片段（正文第 {number} 行）")
        lines.append(line)
    if marker:
        errors.append("Markdown 代码块未闭合")
    return "\n".join(lines), errors


HEADING_PATTERN = re.compile(r"(?m)^(#{1,6})[ \t]+(.+?)[ \t]*$")
HTML_COMMENT_PATTERN = re.compile(r"(?s)<!--.*?-->")


def strip_html_comments(text: str) -> str:
    return HTML_COMMENT_PATTERN.sub("", text)


def markdown_sections(prose: str) -> list[tuple[str, str]]:
    matches = list(HEADING_PATTERN.finditer(prose))
    sections: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        level = len(match.group(1))
        end = len(prose)
        for next_match in matches[index + 1:]:
            if len(next_match.group(1)) <= level:
                end = next_match.start()
                break
        sections.append((match.group(2).strip(), prose[match.end():end]))
    return sections


def has_meaningful_content(section_body: str) -> bool:
    section_body = strip_html_comments(section_body)
    lines = section_body.splitlines()
    for index, line in enumerate(lines):
        if not TABLE_SEPARATOR_PATTERN.match(line.strip()):
            continue
        row_index = index + 1
        while row_index < len(lines) and lines[row_index].strip().startswith("|"):
            if table_row_has_content(lines[row_index]):
                return True
            row_index += 1

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("|"):
            continue
        if re.fullmatch(r">?\s*\[![^]]+](?:[+-])?(?:\s+.*)?", stripped):
            continue
        if re.fullmatch(r"(?:>|[-+*]|\d+[.)]|[-+*]\s+\[[ xX]])", stripped):
            continue
        return True
    return False


CLOSURE_HEADER_GROUPS = (
    ("场景", "链路"),
    ("触发", "入口"),
    ("主体", "操作"),
    ("接口", "契约", "事件", "任务", "回调"),
    ("处理",),
    ("数据", "状态"),
    ("返回", "反馈"),
    ("恢复",),
    ("验收",),
)
CLOSURE_ID_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:FLOW|API|DATA|ERR|AC)-\d{2,}(?![A-Za-z0-9_])"
)
OBSIDIAN_LINK_PATTERN = re.compile(r"\[\[([^\]]+)]]")


def markdown_tables(prose: str) -> list[tuple[str, list[str]]]:
    lines = prose.splitlines()
    tables: list[tuple[str, list[str]]] = []
    for index in range(1, len(lines)):
        if not TABLE_SEPARATOR_PATTERN.match(lines[index].strip()):
            continue
        header = lines[index - 1].strip()
        if not header.startswith("|"):
            continue
        rows: list[str] = []
        row_index = index + 1
        while row_index < len(lines) and lines[row_index].strip().startswith("|"):
            rows.append(lines[row_index].strip())
            row_index += 1
        tables.append((header, rows))
    return tables


def is_closure_navigation_header(header: str) -> bool:
    return all(any(term in header for term in group) for group in CLOSURE_HEADER_GROUPS)


def navigation_links(prose: str, references: dict[str, set[str]], errors: list[str]) -> set[tuple[str, str]]:
    links: set[tuple[str, str]] = set()
    closure_tables = [
        (header, rows)
        for header, rows in markdown_tables(prose)
        if is_closure_navigation_header(header)
    ]
    if len(closure_tables) > 1:
        errors.append("闭环导航表只能包含一张")
    for header, rows in closure_tables:
        acceptance_indexes = [
            index for index, cell in enumerate(table_cells(header)) if "验收" in cell
        ]
        for row in rows:
            identifiers = set(CLOSURE_ID_PATTERN.findall(row))
            flows = [key for key in identifiers if key.startswith("FLOW-")]
            checks = [key for key in identifiers if key.startswith("AC-")]
            links.update((flow, check) for flow in flows for check in checks)
            for flow in flows:
                references.setdefault(flow, set()).update(identifiers)
            cells = table_cells(row)
            if any(not cell.strip() for cell in cells):
                errors.append(f"闭环导航行单元格不能为空: {row[:60]}")
            if not cells or not re.match(
                r"[`*_~]*FLOW-\d{2,}(?![A-Za-z0-9_])", cells[0].strip()
            ):
                errors.append(f"闭环导航行首列必须以 FLOW 编号开头: {row[:60]}")
            if not any(identifier.startswith("FLOW-") for identifier in identifiers) or not any(
                identifier.startswith("AC-") for identifier in identifiers
            ):
                errors.append(f"闭环导航行必须同时引用 FLOW 和 AC: {row[:60]}")
            if acceptance_indexes and not any(
                index < len(cells)
                and any(
                    identifier.startswith("AC-")
                    for identifier in CLOSURE_ID_PATTERN.findall(cells[index])
                )
                for index in acceptance_indexes
            ):
                errors.append(f"闭环导航行必须在验收列引用 AC: {row[:60]}")

    return links


def definition_id(heading: str) -> str | None:
    prefix = CLOSURE_ID_PATTERN.match(heading)
    if prefix:
        return prefix.group()
    suffix = re.search(r"[（(]([^()（）]+)[）)]$", heading)
    if suffix and CLOSURE_ID_PATTERN.fullmatch(suffix.group(1).strip()):
        return suffix.group(1).strip()
    return None


def numbered_sections(prose: str) -> list[tuple[str, str, str]]:
    """把普通子节归入最近的编号祖先，遇到嵌套编号时切换所属定义。"""
    headings = list(HEADING_PATTERN.finditer(prose))
    sections: list[tuple[str, str, list[str]]] = []
    owners: list[tuple[int, list[str]]] = []
    for index, heading in enumerate(headings):
        level = len(heading[1])
        while owners and owners[-1][0] >= level:
            owners.pop()
        title = heading[2].strip()
        identifier = definition_id(title)
        if level > 1 and identifier:
            parts: list[str] = []
            sections.append((identifier, title, parts))
            owners.append((level, parts))
        if owners:
            end = headings[index + 1].start() if index + 1 < len(headings) else len(prose)
            start = heading.end() if identifier else heading.start()
            owners[-1][1].append(prose[start:end])
    return [(key, title, "\n".join(parts)) for key, title, parts in sections]


def validate_closure(prose: str, errors: list[str]) -> None:
    references: dict[str, set[str]] = {}
    links = navigation_links(prose, references, errors)
    definitions: set[str] = set()
    for identifier, title, body in numbered_sections(prose):
        if identifier in definitions:
            errors.append(f"闭环编号重复定义: {identifier}")
        definitions.add(identifier)
        if not has_meaningful_content(body):
            errors.append(f"闭环定义内容为空: {identifier}")
        references.setdefault(identifier, set()).update(CLOSURE_ID_PATTERN.findall(body))
        for ref in references[identifier]:
            if identifier.startswith("FLOW-") and ref.startswith("AC-"):
                links.add((identifier, ref))
            elif identifier.startswith("AC-") and ref.startswith("FLOW-"):
                links.add((ref, identifier))
        validate_contract_evidence(identifier, title, body, errors)

    for key in sorted(set(CLOSURE_ID_PATTERN.findall(prose)) - definitions):
        errors.append(f"闭环引用未定义: {key}")
    flows = {key for key in definitions if key.startswith("FLOW-")}
    checks = {key for key in definitions if key.startswith("AC-")}
    if not flows or not checks:
        errors.append("至少定义一个业务流程 FLOW 和对应验收 AC")
    valid = {(flow, check) for flow, check in links if flow in flows and check in checks}
    linked_flows = {flow for flow, _ in valid}
    linked_checks = {check for _, check in valid}
    for key in sorted((flows - linked_flows) | (checks - linked_checks)):
        errors.append(f"流程与验收未关联: {key}")

    # 接口或表可由流程引用，也可在自己的定义中反向注明所属流程。
    neighbors = {key: set() for key in definitions}
    for owner, targets in references.items():
        if owner in definitions:
            for target in targets & definitions:
                neighbors[owner].add(target)
                neighbors[target].add(owner)
    reachable = set(flows)
    pending = list(flows)
    while pending:
        for target in neighbors[pending.pop()] - reachable:
            reachable.add(target)
            pending.append(target)
    for key in sorted(definitions - reachable - checks):
        errors.append(f"契约未关联业务流程: {key}")


def validate_contract_evidence(identifier: str, heading: str, body: str, errors: list[str]) -> None:
    """检查可客观识别的字段契约。授权、字段完备性与业务一致性另行语义核验。"""
    if not identifier.startswith(("API-", "DATA-")):
        return
    field_names: set[str] = set()
    has_input = False
    has_output = False
    for header, rows in markdown_tables(body):
        columns = table_cells(header)
        names = [i for i, value in enumerate(columns) if re.search(r"字段|参数|属性|名称|name|field", value, re.I)]
        types = [i for i, value in enumerate(columns) if re.search(r"类型|格式|type", value, re.I)]
        if not names or not types:
            continue
        for row in rows:
            cells = table_cells(row)
            if max(names[0], types[0]) >= len(cells):
                continue  # 表格列数已有独立错误
            field_name = cells[names[0]].strip()
            if not field_name or not cells[types[0]].strip():
                errors.append(f"{identifier} 的字段名或类型为空: {row[:60]}")
            else:
                field_names.add(field_name)
                # 支持请求与返回分表，也支持用方向列或字段前缀合并成一张表。
                positions = " ".join(cells[i] for i, column in enumerate(columns)
                                     if i < len(cells) and re.search(r"位置|方向|出入|location|direction", column, re.I))
                labels = " ".join((header, field_name, positions))
                has_input |= bool(re.search(r"请求|入参|路径参数|\b(?:Path|Query|Body|Header|Cookie|Request)\b", labels, re.I))
                has_output |= bool(re.search(r"返回|响应|出参|\b(?:Response|Output)\b", labels, re.I))
    if identifier.startswith("DATA-"):
        if field_names:
            return
        if "复用" in body and re.search(r"\[\[|\]\(|\S+\.(?:sql|java|xml|ya?ml|prisma|md)\b", body):
            return
        errors.append(f"{identifier} 缺少字段及类型表，纯复用模型可引用已核验的结构与相关字段")
        return

    contract = heading + "\n" + body
    method = re.search(r"(?<![A-Za-z])(?:GET|POST|PATCH|PUT|DELETE|HEAD|OPTIONS)(?![A-Za-z])", contract)
    if not method and not re.search(r"\bREST(?:ful)?\b|HTTP\s*(?:接口|端点|方法)", contract, re.I):
        return  # RPC、事件和定时任务按实际传输语义走查
    if not method:
        errors.append(f"{identifier} 缺少 HTTP 方法")
    routes = re.findall(r"(?:^|[\s\x60|（(：:])(/[\w/{}.:%?&=~-]*)", contract, re.M)
    if not routes:
        errors.append(f"{identifier} 缺少资源路径")
    path_fields = {name for route in routes for name in re.findall(r"\{([A-Za-z_]\w*)\}", route)}
    for name in sorted(path_fields):
        if not any(re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", field) for field in field_names):
            errors.append(f"{identifier} 的路径参数 {name} 缺少字段及类型定义")
    if not re.search(r"(?<![A-Za-z0-9_])2\d\d(?![A-Za-z0-9_])", contract):
        errors.append(f"{identifier} 缺少成功 HTTP 状态码")
    response_defined_elsewhere = re.search(
        r"无响应体|无返回体|无正文|204\b|(?:共用|共享|复用|引用|沿用|见).{0,24}(?:响应|返回|字段)", body
    )
    if not field_names and not response_defined_elsewhere:
        errors.append(f"{identifier} 的 REST 契约缺少字段及类型表")
    elif has_input and not has_output and not response_defined_elsewhere:
        if not re.search(r"(?m)^#{2,6}[^\n]*(?:响应|返回|出参|response|output)", body, re.I):
            errors.append(f"{identifier} 已定义请求字段，仍缺少响应字段定义")



def obsidian_link_targets(markdown: str) -> set[str]:
    targets: set[str] = set()
    for link in OBSIDIAN_LINK_PATTERN.findall(markdown):
        target = link.split("|", 1)[0].split("#", 1)[0].split("^", 1)[0].strip()
        if target:
            targets.add(target)
    return targets


def validate_document(path: Path, expected_mode: str | None = None) -> list[str]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8").removeprefix("\ufeff")
    try:
        frontmatter, body = split_frontmatter(text)
    except ValueError as error:
        return [str(error)]

    for pattern in PLACEHOLDER_PATTERNS:
        if pattern.search(frontmatter):
            errors.append("Frontmatter 存在未替换占位符")
            break

    for key in REQUIRED_FRONTMATTER:
        values = top_level_values(frontmatter, key)
        if not values:
            errors.append(f"缺少 Frontmatter 字段: {key}")
        elif len(values) > 1:
            errors.append(f"Frontmatter 顶层字段重复: {key}")

    for key in REQUIRED_SCALAR_FRONTMATTER:
        values = top_level_values(frontmatter, key)
        if values and is_yaml_null_scalar(values[0]):
            errors.append(f"Frontmatter 字段不能为空: {key}")

    mode = scalar_value(frontmatter, "design_mode")
    if mode not in {"backend", "fullstack"}:
        errors.append("design_mode 必须为 backend 或 fullstack")
    if expected_mode and mode != expected_mode:
        errors.append(f"design_mode={mode} 与期望模式 {expected_mode} 不一致")
    if scalar_value(frontmatter, "maturity") != "ready-for-implementation-design":
        errors.append("maturity 必须为 ready-for-implementation-design")
    if scalar_value(frontmatter, "status") != "ready":
        errors.append("status 必须为 ready")

    tags = {
        value.strip().strip("\"'")
        for value in re.findall(r"(?m)^\s+-\s+([^\n]+)$", list_block(frontmatter, "tags"))
    }
    if "detailed-design" not in tags:
        errors.append("tags 必须包含 detailed-design")
    if mode and mode not in tags:
        errors.append(f"tags 必须包含设计模式 {mode}")

    body_without_comments = strip_html_comments(body)
    prose, code_errors = review_code_blocks(body_without_comments)
    errors.extend(code_errors)
    for pattern in PLACEHOLDER_PATTERNS:
        if pattern.search(prose):
            errors.append("正文存在未替换占位符")
            break
    if any(marker in prose for marker in TEMPLATE_ONLY_MARKERS):
        errors.append("成熟文档仍包含模板编写说明")
    structural_prose = prose
    frontmatter_title = scalar_value(frontmatter, "title")
    body_titles = re.findall(r"(?m)^#(?!#)\s+(.+?)\s*$", structural_prose)
    if len(body_titles) != 1:
        errors.append("正文一级标题必须存在且只能包含一个")
    elif body_titles[0].strip() != frontmatter_title:
        errors.append("正文一级标题必须存在并与 Frontmatter title 一致")
    errors.extend(validate_tables(structural_prose))

    sections = markdown_sections(structural_prose)
    for heading, content in sections:
        if not has_meaningful_content(content):
            errors.append(f"章节内容为空: {heading}")
    validate_closure(structural_prose, errors)
    if mode == "fullstack" and not re.search(r"页面|前端|界面|按钮|表单|弹窗|浏览器|用户界面|客户端|交互入口|\b(?:UI|page|form|screen|button|client-side)\b", structural_prose, re.I):
        errors.append("全栈方案缺少用户入口、操作或可见反馈，请在对应业务场景写明")
    if any(
        any(term in heading for term in ("待确认", "当前缺口"))
        and not heading.startswith(("已校正", "已确认", "校正记录"))
        for heading, _ in sections
    ):
        errors.append("成熟文档仍包含待确认或当前缺口章节")

    related_block = list_block(frontmatter, "related")
    related_links = obsidian_link_targets(related_block)
    body_links = obsidian_link_targets(structural_prose)
    for link in sorted(body_links - related_links):
        errors.append(f"正文双链未登记到 related: {link}")
    for link in sorted(related_links - body_links):
        errors.append(f"related 双链在正文未使用: {link}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验成熟 Obsidian 详细设计文档")
    parser.add_argument("document", type=Path)
    parser.add_argument("--mode", choices=("backend", "fullstack"))
    args = parser.parse_args(argv)
    try:
        errors = validate_document(args.document, args.mode)
    except (OSError, UnicodeError) as error:
        print(f"ERROR: 无法读取文档: {error}", file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("OK: 文档通过机械校验")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
