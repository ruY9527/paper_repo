"""Phase 6 验收：知识矩阵聚合（首页/Venue 总表/SOTA/开源库/周报）。

注：首页已在 Phase 16 重构为 Editorial + Bento 极简风格，
test_build_index 已更新为验证新版组件。
"""

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import (
    build_index,
    build_open_source,
    build_sota_matrix,
    build_venue_tables,
    build_weeklies,
    rebuild_all,
)


def _setup(tmp_path):
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "workspace")
    cfg.project.paper_repo_dir = str(tmp_path / "paper_repo")
    repo = PaperRepository(tmp_path / "state.db")
    p = PaperRecord(
        paper_uid="arxiv_2603.12345", title="Video Action Recognition with ViT",
        normalized_title="video action recognition with vit",
        authors_json='["Alice"]', venue="CVPR", pub_year=2026,
        pub_date="2026-03-16", fetch_date="2026-03-16", source="arxiv",
        tier="S", abstract="We propose a novel video understanding approach.",
        code_url="https://github.com/foo/bar", code_stars=42,
        matched_tags_json='["action recognition", "multimodal"]',
        topic_tags_json='["action recognition", "multimodal"]',
    )
    repo.upsert_paper(p)
    repo.upsert_metrics("arxiv_2603.12345", {
        "task": "Video Action Recognition", "backbone": "ViT-L",
        "datasets": ["Kinetics-400"], "sota_summary": "mAP 75.0%",
        "innovation_tags": ["Zero-Shot"],
    })
    return cfg, repo


def test_build_index(tmp_path):
    cfg, repo = _setup(tmp_path)
    # 未发布时：论文不应出现在列表中（避免 strict build 断链）
    idx = build_index(cfg, repo)
    # 新版首页使用 Editorial + Bento 结构，验证核心组件存在
    assert "hide:" in idx
    assert "navigation" in idx
    assert "toc" in idx
    assert "pf-editorial-header" in idx
    assert "pf-featured-grid" in idx
    assert "pf-paper-list" in idx
    assert "pf-sphere-stage" in idx
    # 未发布时焦点卡为空、列表行为空
    import re
    featured_matches = re.findall(r'<article class="pf-featured-card"', idx)
    assert len(featured_matches) == 0
    row_matches = re.findall(r'<div class="pf-paper-row"', idx)
    assert len(row_matches) == 0
    # 标记为已发布后：出现在焦点卡或列表中
    repo.update_status("arxiv_2603.12345", "PUBLISHED",
                       md_blog_path="papers/2026/CVPR/arxiv_2603.12345.md")
    # 创建对应的博客 MD 文件（含 frontmatter tldr）
    md_path = cfg.paper_repo_path / "docs" / "papers" / "2026" / "CVPR" / "arxiv_2603.12345.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("""---
title: "Video Action Recognition with ViT"
venue: "CVPR"
year: 2026
tier: S
tldr: "ViT 视频动作识别的新方法"
tags: ["action recognition"]
---
# Video Action Recognition with ViT
""", encoding="utf-8")
    idx2 = build_index(cfg, repo)
    featured_matches2 = re.findall(r'<article class="pf-featured-card"', idx2)
    assert len(featured_matches2) >= 1
    row_matches2 = re.findall(r'<div class="pf-paper-row"', idx2)
    assert len(row_matches2) >= 1
    assert "Video Action Recognition" in idx2
    assert "ViT 视频动作识别的新方法" in idx2
    # 链接应为目录式 URL（无 .md 后缀）
    assert "papers/2026/CVPR/arxiv_2603.12345/" in idx2
    assert "papers/2026/CVPR/arxiv_2603.12345.md" not in idx2


def test_venue_tables(tmp_path):
    cfg, repo = _setup(tmp_path)
    tables = build_venue_tables(cfg, repo)
    assert len(tables) == 10  # 9 个 venue 都有总表
    assert "Video Action Recognition" in tables["CVPR"]
    assert "收录 **1** 篇" in tables["CVPR"]


def test_sota_and_open_source(tmp_path):
    cfg, repo = _setup(tmp_path)
    sota = build_sota_matrix(cfg, repo)
    assert "Video Action Recognition" in sota
    assert "ViT-L" in sota
    assert "mAP 75.0%" in sota
    oss = build_open_source(cfg, repo)
    assert "github.com/foo/bar" in oss
    assert 'class="pf-repo-stars"' in oss and "★ 42" in oss


def test_weeklies(tmp_path):
    cfg, repo = _setup(tmp_path)
    weeks = build_weeklies(cfg, repo)
    assert len(weeks) >= 1
    content = list(weeks.values())[0]
    assert "趋势周报" in content
    assert "action recognition" in content


def test_rebuild_all_writes_files(tmp_path):
    cfg, repo = _setup(tmp_path)
    stats = rebuild_all(cfg, repo)
    assert stats["pages"] >= 9
    docs = cfg.paper_repo_path / "docs"
    assert (docs / "index.md").exists()
    assert (docs / "venues" / "CVPR-2026.md").exists()
    assert (docs / "matrix" / "sota-2026.md").exists()
    assert (docs / "matrix" / "open-source-2026.md").exists()
