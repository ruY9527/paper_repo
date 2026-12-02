"""首页分页 + 精读页返回链接验收（Phase 16 新版）。"""

from __future__ import annotations

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord, PaperStatus
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import build_index
from paperflow.publisher.back_link import prepend_article_header


def test_pager_appears_only_when_many(tmp_path):
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "ws")
    cfg.project.paper_repo_dir = str(tmp_path / "paper_repo")
    (cfg.paper_repo_path / "docs" / "venues").mkdir(parents=True, exist_ok=True)
    repo = PaperRepository(cfg.db_path)
    # 造 11 篇已发布 S 级（2 篇进焦点卡，9 篇进列表 -> 2 页），需要创建对应的博客 MD 文件
    for i in range(11):
        uid = f"p{i}"
        repo.upsert_paper(PaperRecord(paper_uid=uid, title=f"P{i}", normalized_title=uid,
            authors_json="[]", venue="CVPR", pub_year=2026, fetch_date="2026-05-01",
            source="arxiv", tier="S", status=PaperStatus.PUBLISHED.value,
            md_blog_path=f"papers/2026/CVPR/{uid}.md",
            topic_tags_json='["test"]'))
        # 创建博客 MD 文件
        md_path = cfg.paper_repo_path / "docs" / "papers" / "2026" / "CVPR" / f"{uid}.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(f"""---
title: "P{i}"
venue: "CVPR"
year: 2026
tier: S
tldr: "Test TLDR {i}"
tags: ["test"]
---
# P{i}
""", encoding="utf-8")
    out = build_index(cfg, repo)
    # 新版分页类名（9 篇进列表，每页 8 条 -> 2 页，应出现分页）
    assert "pf-pager" in out
    assert "pf-pager__btn" in out
    assert "共 11 篇" in out  # 全部精读参与搜索，含焦点卡中的论文


def test_article_hero_injected_idempotent():
    """验证新版 .pf-article-hero 头卡注入（替代旧版悬浮按钮）。"""
    paper_meta = {
        "venue": "CVPR",
        "year": "2026",
        "tier": "S",
        "title": "Test Paper",
        "tldr": "这是 TL;DR",
        "paper_url": "https://arxiv.org/abs/xxx",
        "code_url": "https://github.com/test",
        "paper_uid": "test_123",
    }
    md = '---\ntitle: "Test Paper"\n---\n# Body\ncontent'
    out = prepend_article_header(md, paper_meta)
    # 新版头卡
    assert "pf-article-hero" in out
    assert "PF-ARTICLE-HERO" in out
    assert "CVPR" in out
    assert "S 级精读" in out
    assert "2026" in out
    assert "Test Paper" in out
    assert "一句话核心结论 (TL;DR)" in out
    assert "这是 TL;DR" in out
    assert "← 返回首页" in out
    assert "原文链接" in out
    assert "开源代码" in out
    # 无旧版悬浮按钮
    assert "pf-back-home" not in out
    assert "BACK-TO-HOME" not in out
    assert "position:fixed" not in out
    # 幂等
    out2 = prepend_article_header(out, paper_meta)
    assert out2 == out