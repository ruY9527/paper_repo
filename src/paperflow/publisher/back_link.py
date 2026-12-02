"""博客精读页的头部元信息卡片注入（替代旧版悬浮返回按钮）。

新版：.pf-article-hero 头卡，包含 Venue/Year/Tier 徽章、标题、高亮 TL;DR、操作按钮组。
旧版：悬浮紫色 .pf-back-home 按钮（已废弃，会被清理）。
"""

from __future__ import annotations

import re

# 旧版标记（用于清理）
_BACK_MARKER = "<!-- BACK-TO-HOME -->"
# 新版标记
_HERO_MARKER = "<!-- PF-ARTICLE-HERO -->"

# 旧版悬浮按钮 HTML（用于识别和清理）
_OLD_BACK_LINK_PATTERN = re.compile(
    r"<!-- BACK-TO-HOME -->\s*<style>.*?\.pf-back-home\{.*?</style>\s*<a class=\"pf-back-home\".*?</a>",
    re.DOTALL
)


def _clean_old_back_link(content: str) -> str:
    """移除旧版悬浮返回按钮及其样式。"""
    # 移除标记块
    content = content.replace(_BACK_MARKER, "")
    # 移除内联样式 + 链接的完整块
    content = _OLD_BACK_LINK_PATTERN.sub("", content)
    # 清理可能残留的多余空行
    content = re.sub(r"\n{3,}", "\n\n", content)
    return content


def _build_article_hero(paper_meta: dict) -> str:
    """构建 .pf-article-hero 头卡 HTML。"""
    venue = paper_meta.get("venue", "—")
    year = paper_meta.get("year", "—")
    tier = paper_meta.get("tier", "A")
    title = paper_meta.get("title", "Untitled")
    tldr = paper_meta.get("tldr", "")
    paper_url = paper_meta.get("paper_url", "")
    code_url = paper_meta.get("code_url", "")
    paper_uid = paper_meta.get("paper_uid", "")

    # 规范化 tier
    tier_label = "S 级精读" if tier == "S" else "A 级速览"
    tier_class = "pf-badge-tier-s" if tier == "S" else "pf-badge-tier-a"

    # Venue 显示名映射
    venue_display = {
        "CVPR": "CVPR", "ECCV": "ECCV", "ICCV": "ICCV",
        "NEURIPS": "NeurIPS", "ICLR": "ICLR", "AAAI": "AAAI",
        "TPAMI": "TPAMI", "TIP": "TIP", "IJCV": "IJCV",
        "ARXIV": "arXiv", "ARXIV (CORNELL UNIVERSITY)": "arXiv",
    }.get(venue.upper(), venue)

    parts = [
        f"{_HERO_MARKER}",
        f'<div class="pf-article-hero">',
        f'  <div class="pf-article-badges">',
        f'    <span class="pf-badge pf-badge-venue">{venue_display}</span>',
        f'    <span class="pf-badge {tier_class}">{tier_label}</span>',
        f'    <span class="pf-badge pf-badge-year">{year}</span>',
        f'  </div>',
        f'  <h1>{title}</h1>',
    ]

    if tldr:
        parts += [
            f'  <div class="pf-tldr-box">',
            f'    <span class="pf-tldr-label">一句话核心结论 (TL;DR)</span>',
            f'    <p class="pf-tldr-text">{tldr}</p>',
            f'  </div>',
        ]

    parts.append(f'  <div class="pf-article-actions">')
    parts.append(f'    <a class="pf-btn pf-btn-ghost" href="../../../index.md">← 返回首页</a>')

    if paper_url:
        parts.append(f'    <a class="pf-btn pf-btn-secondary" href="{paper_url}" target="_blank" rel="noopener">📄 原文链接</a>')

    if code_url:
        parts.append(f'    <a class="pf-btn pf-btn-primary" href="{code_url}" target="_blank" rel="noopener">💻 开源代码</a>')

    parts += [
        f'  </div>',
        f'</div>',
        "",
    ]

    return "\n".join(parts)


def prepend_article_header(content: str, paper_meta: dict) -> str:
    """在精读页 frontmatter 之后注入 .pf-article-hero 头卡；已注入则原样返回。

    同时清理旧版悬浮按钮。
    """
    if not content:
        return content

    # 先清理旧版
    content = _clean_old_back_link(content)

    # 已有新版标记则跳过
    if _HERO_MARKER in content:
        return content

    lines = content.split("\n")

    # 找 frontmatter 结束的第二个 ---
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                head = "\n".join(lines[: i + 1])
                body = "\n".join(lines[i + 1:])
                hero_html = _build_article_hero(paper_meta)
                return head + "\n" + hero_html + body.lstrip("\n")

    # 无 frontmatter：开头注入
    hero_html = _build_article_hero(paper_meta)
    return hero_html + "\n\n" + content


def append_back_link(content: str) -> str:
    """兼容旧接口：现在直接委托给 prepend_article_header（需要 paper_meta）。"""
    # 旧版调用无 paper_meta，仅做清理
    return _clean_old_back_link(content)