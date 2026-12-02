"""把 AI 生成的「裸公式」修复为可渲染的 LaTeX 定界符形式。

问题：AI 常输出 `(a_t, g_t) ~ \\pi(...)` 这类类 LaTeX 文本但不带 `$...$`，
MathJax 不渲染，博客上显示为原样下划线文本。这里在写入 staging/blog 前
做保守兜底：把「独占一行、明确是方程、无定界符」的行包成 `$$...$$`，
并把完整的 `\\[...\\]` 块规范为同一种块定界符，清理历史嵌套 `$$`。

行内下标（如 `c_tool 成本`）不处理，避免误伤普通文本。

修复：不再误把中文加粗行（如 `**真实走一遍：... z~1 ...**`）包进 `$$` 公式块。
"""

from __future__ import annotations

import re

# 明确方程特征：赋值/分布/求和/常见希腊字母命令
_EQ_MARKERS = re.compile(r"(=|~|\\pi|\\tau|\\sum|\\frac|\\in|\\cup|\\leq|\\geq|\\cdot)")
# 行内「变量 = (...元组...)」表达式：如 g_t = (R_t, p_t, q_t, e_t, threshold_t)
_INLINE_TUPLE = re.compile(
    r"(?<![\w$])([a-zA-Z]_\{?[a-zA-Z0-9]+\}?)\s*=\s*\(([^()]{3,120})\)"
)
# 已有数学定界符或代码围栏时，不再自动包裹。
_HAS_MATH = re.compile(r"(\$|\\\(|\\\[|```)")
# 明显是普通句子的前缀（含中文冒号/句号结尾的说明）
_PROSE = re.compile(r"[：:。；;]$")
# Markdown 加粗行：以 ** 开头且以 ** 结尾
_BOLD_LINE = re.compile(r"^\s*\*\*.*\*\*\s*$")
# 列表项
_LIST_ITEM = re.compile(r"^\s*[-*+]\s+|^\s*\d+\.\s+")
# 标题行
_HEADING = re.compile(r"^\s*#{1,6}\s+")
# 中文字符占比检测
_CHINESE_RATIO = re.compile(r"[\u4e00-\u9fff]")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_BRACKET_BLOCK = re.compile(r"(?m)^([ \t]*)\\\[[ \t]*\n?(.*?)\\\][ \t]*(?=\n|$)", re.S)
_CODE_SPAN = re.compile(r"(`+)(.*?)\1", re.S)


def _chinese_ratio(text: str) -> float:
    """计算文本中中文字符占比。"""
    if not text:
        return 0.0
    total = len(text)
    chinese = len(_CHINESE_RATIO.findall(text))
    return chinese / total


def _fix_prose(markdown: str) -> str:
    # Normalize complete display blocks BEFORE looking for bare equations. Older
    # versions wrapped lines inside \[...\], leaving nested/incomplete delimiters.
    def display(match: re.Match) -> str:
        indent, body = match.groups()
        body = re.sub(r"(?m)^[ \t]*\$\$[ \t]*$", "", body).strip()
        body = "\n".join(line for line in body.splitlines() if line.strip())
        return f"{indent}$$\n{body}\n{indent}$$"

    markdown = _BRACKET_BLOCK.sub(display, markdown)
    out: list[str] = []
    in_math_block = False
    environment: str | None = None
    for line in markdown.split("\n"):
        stripped = line.strip()
        if environment:
            out.append(line)
            if f"\\end{{{environment}}}" in line:
                environment = None
            continue
        begin = re.match(r"\\begin\{(equation\*?|align\*?|alignat\*?|gather\*?|multline\*?|displaymath|eqnarray\*?)\}", stripped)
        if not in_math_block and begin:
            out.append(line)
            if f"\\end{{{begin[1]}}}" not in line:
                environment = begin[1]
            continue
        if stripped == "$$":
            in_math_block = not in_math_block
            out.append(line)
            continue
        if in_math_block:
            out.append(line)
            continue
        is_protected = (
            _BOLD_LINE.match(stripped) is not None or
            _LIST_ITEM.match(stripped) is not None or
            _HEADING.match(stripped) is not None or
            _PROSE.search(stripped) is not None or
            stripped.startswith(("`", "<", ">", "|")) or
            _chinese_ratio(stripped) > 0.3
        )
        if (stripped and not _HAS_MATH.search(stripped) and not is_protected
                and len(stripped) <= 160 and _EQ_MARKERS.search(stripped)
                and re.search(r"[a-zA-Z\\].*[=_~]", stripped)):
            out.append(f"$$\n{stripped}\n$$")
        elif not _HAS_MATH.search(line):
            # Keep inline code examples intact even beside an ordinary tuple.
            last = 0
            pieces = []
            for match in _CODE_SPAN.finditer(line):
                pieces.append(_INLINE_TUPLE.sub(lambda m: f"${m.group(1)} = ({m.group(2)})$", line[last:match.start()]))
                pieces.append(match.group())
                last = match.end()
            pieces.append(_INLINE_TUPLE.sub(lambda m: f"${m.group(1)} = ({m.group(2)})$", line[last:]))
            out.append("".join(pieces))
        else:
            out.append(line)
    return "\n".join(out)


def fix_bare_math(markdown: str) -> str:
    """规范显示定界符、补全裸方程；保护已有数学、代码、元数据与 HTML 注释。

    规则：
    - 绝不能包裹以 ** 开头/结尾的 Markdown 加粗行
    - 绝不能包裹列表项（- / 1.）
    - 绝不能包裹标题（#）
    - 绝不能包裹中文字符占比 > 30% 的普通叙述段落
    - 仅针对真正的独立数学方程行（含 = 且主要为 LaTeX/ASCII 数学符号与变量）做补全
    """
    if not markdown:
        return markdown
    out: list[str] = []
    prose: list[str] = []
    fence: str | None = None
    in_comment = False
    frontmatter = markdown.startswith("---\n") or markdown.startswith("---\r\n")
    for index, line in enumerate(markdown.splitlines(keepends=True)):
        if frontmatter:
            out.append(line)
            if index and line.strip() in ("---", "..."):
                frontmatter = False
            continue
        marker = _FENCE.match(line)
        if in_comment:
            out.append(line)
            if "-->" in line:
                in_comment = False
        elif fence:
            out.append(line)
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            out.append(_fix_prose("".join(prose)))
            prose = []
            fence = marker[1]
            out.append(line)
        elif "<!--" in line:
            out.append(_fix_prose("".join(prose)))
            prose = []
            out.append(line)
            in_comment = "-->" not in line.split("<!--", 1)[1]
        else:
            prose.append(line)
    out.append(_fix_prose("".join(prose)))
    return "".join(out)
