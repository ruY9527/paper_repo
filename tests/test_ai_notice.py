"""博客底部 AI 生成声明验收（Phase 16 新版：pf-ai-footer 灰条）。"""

from __future__ import annotations

from paperflow.publisher.ai_notice import append_ai_notice


def test_append_notice():
    content = "# Title\n\n正文内容\n"
    out = append_ai_notice(content)
    assert "PF-AI-FOOTER" in out
    assert "本页内容由 AI 辅助整理生成" in out
    assert out.startswith("# Title")


def test_notice_idempotent():
    once = append_ai_notice("# A\ntext")
    twice = append_ai_notice(once)
    assert twice.count("PF-AI-FOOTER") == 1
    assert twice == once


def test_notice_mentions_discrimination():
    # 旧版常量 AI_NOTICE 已移除，改为验证新版页脚内容
    out = append_ai_notice("# Test")
    assert "关键数据与结论请以论文原文为准" in out