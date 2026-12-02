"""裸公式修复验收：AI 输出的裸方程/行内表达式变为可渲染的 LaTeX。"""

from __future__ import annotations

from paperflow.pipeline.math_fix import fix_bare_math


def test_block_equation():
    out = fix_bare_math("(a_t, g_t) ~ \\pi(\\cdot | G, O_pre_t, h_t)")
    assert out.startswith("$$\n") and out.endswith("\n$$")
    assert "\\pi" in out


def test_inline_tuple():
    s = "输出不是自由文本，而是结构化契约：g_t = (R_t, p_t, q_t, e_t, threshold_t)。"
    out = fix_bare_math(s)
    assert "$g_t = (R_t, p_t, q_t, e_t, threshold_t)$" in out


def test_does_not_touch_prose_or_existing_math():
    prose = "critic 用 GPT-6，输入 g_t 和 O_t。判断动作是否推进 G。"
    assert fix_bare_math(prose) == prose
    existing = "$g_t = (R_t)$"
    assert fix_bare_math(existing) == existing
    fence = "```python\nx = (a_t, g_t)\n```"
    assert fix_bare_math(fence) == fence


def test_idempotent():
    once = fix_bare_math("τ = {(a_t, g_t)}_{t=1}^T")
    assert fix_bare_math(once) == once


def test_bracket_display_never_gets_nested_dollar_blocks():
    source = "Before\n\n\\[\nK = \\sum_{m \\in M} t(m)\n\\]\n\nAfter"
    out = fix_bare_math(source)
    assert out == "Before\n\n$$\nK = \\sum_{m \\in M} t(m)\n$$\n\nAfter"
    assert fix_bare_math(out) == out


def test_repair_previously_nested_multiline_display():
    source = "\\[\n\\left\\lceil C/b \\right\\rceil -\n$$\n\\left\\lceil (C-K+S)/b \\right\\rceil = 1\n$$\n\\]"
    out = fix_bare_math(source)
    assert out.count("$$") == 2
    assert "C/b" in out and "(C-K+S)/b" in out
    assert "\\[" not in out and "\\]" not in out


def test_frontmatter_code_and_explanations_stay_unchanged():
    source = '---\ntitle: "x = y"\n---\n\n~~~tex\n\\[\nx = y\n\\]\n~~~\n\n`x = y`\n\n**真实走一遍：一个 z~1 星系。**'
    assert fix_bare_math(source) == source


def test_inline_math_and_proper_display_blocks_are_preserved():
    source = "设 \\(z_e\\) 为表现，$e$ 为局数。\n\n$$\n\\bar z = \\frac{1}{3} \\sum_{e=1}^{3} z_e\n$$"
    assert fix_bare_math(source) == source


def test_embedded_metrics_json_remains_valid():
    import json
    source = '<!-- PAPERFLOW_METRICS_JSON\n{"datasets": [\n"pipeline-cost trimming, tau=0",\n"control"\n]}\n-->'
    assert fix_bare_math(source) == source
    assert json.loads(source.split("\n", 1)[1].rsplit("\n", 1)[0])["datasets"][0].endswith("tau=0")


def test_existing_tuple_delimiters_and_align_environment_are_not_nested():
    inline = r"输出为 \(g_t = (R_t, p_t, q_t)\)。"
    aligned = "\\begin{align}\nx &= a+b \\\\\ny &= c+d\n\\end{align}"
    assert fix_bare_math(inline) == inline
    assert fix_bare_math(aligned) == aligned


def test_mathjax_navigation_lifecycle(tmp_path):
    from pathlib import Path
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("MathJax lifecycle regression requires Node.js")
    source = Path(__file__).resolve().parents[1] / "src/paperflow/publisher/assets/mathjax.js"
    result = subprocess.run(
        [node, str(Path(__file__).with_name("mathjax_lifecycle.cjs")), str(source)],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
