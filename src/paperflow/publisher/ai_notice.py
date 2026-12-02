"""博客页面统一的 AI 生成内容声明（所有公开页面底部注入）。

新版：低调克制的 .pf-ai-footer 灰条（替代原来的蓝色 !!! note 大块）。
旧版：蓝色 !!! note "内容由 AI 生成，请审慎甄别"（已废弃，会被清理）。
"""

from __future__ import annotations

import re

# 旧版标记
_AI_NOTICE_MARKER = "<!-- AI-GENERATED-NOTICE -->"
# 新版标记
_AI_FOOTER_MARKER = "<!-- PF-AI-FOOTER -->"

# 旧版 AI 声明块模式（用于清理）
_OLD_AI_NOTICE_PATTERN = re.compile(
    r"<!-- AI-GENERATED-NOTICE -->\s*\n?\s*---\s*\n?\s*!!! note \"内容由 AI 生成，请审慎甄别\".*?(?=\n\n|\Z)",
    re.DOTALL
)

# 新版页脚 HTML
_AI_FOOTER_HTML = f"""
{_AI_FOOTER_MARKER}
<div class="pf-ai-footer">
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
    <rect x="2" y="3" width="20" height="14" rx="2"></rect>
    <path d="M8 21h8"></path>
    <path d="M12 17v4"></path>
  </svg>
  <span>🤖 本页内容由 AI 辅助整理生成，仅供学习与快速检索，关键数据与结论请以论文原文为准。</span>
</div>
""".strip()


def _clean_old_ai_notice(content: str) -> str:
    """移除旧版蓝色 !!! note AI 声明块。"""
    content = content.replace(_AI_NOTICE_MARKER, "")
    content = _OLD_AI_NOTICE_PATTERN.sub("", content)
    content = re.sub(r"\n{3,}", "\n\n", content)
    return content


def append_ai_notice(content: str) -> str:
    """在页面内容末尾追加新版 AI 页脚；若已存在则原样返回（幂等）。

    同时清理旧版声明。
    """
    if not content:
        return content

    # 先清理旧版
    content = _clean_old_ai_notice(content)

    # 已有新版标记则跳过
    if _AI_FOOTER_MARKER in content:
        return content

    return (content or "").rstrip() + "\n\n" + _AI_FOOTER_HTML + "\n"