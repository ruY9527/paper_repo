"""SOTA 矩阵可读性重构验收。"""

from __future__ import annotations

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord, PaperStatus
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import build_sota_matrix


def test_sota_matrix_readable(tmp_path):
    """混合类型 metrics 渲染为可读卡片，无逐字符拆分/裸 JSON。"""
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "ws")
    cfg.project.paper_repo_dir = str(tmp_path / "paper_repo")
    repo = PaperRepository(cfg.db_path)
    repo.upsert_paper(PaperRecord(
        paper_uid="arxiv_s1", title="SOTA Paper", normalized_title="sota paper",
        authors_json="[]", venue="CVPR", pub_year=2026, fetch_date="2026-11-22",
        source="arxiv", tier="S", status=PaperStatus.PUBLISHED.value,
        md_blog_path="papers/2026/CVPR/arxiv_s1.md",
    ))
    repo.upsert_metrics("arxiv_s1", {
        "task": "问题A的高效求解",
        "backbone": {"encoder": "ViT-L", "head": "MLP"},
        "datasets": ["ImageNet", "COCO"],
        "sota_summary": "acc 90.1%，比 baseline +3.2pp",
        "innovation_tags": ["tag1", "tag2"],
    })
    note = cfg.paper_repo_path / "docs/papers/2026/CVPR/arxiv_s1.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("# SOTA Paper\n", encoding="utf-8")
    out = build_sota_matrix(cfg, repo)
    assert "跨论文能力对照" in out
    assert "卡片视图" in out and "紧凑对照表" in out
    assert "研究任务" in out and "核心结论" in out
    assert "Encoder：ViT-L" in out  # 字典以安全的可读文本呈现，不再混入 Markdown。
    assert "ImageNet" in out and "COCO" in out
    assert "**encoder**" not in out
    assert "b, r, o, w" not in out      # 无逐字符拆分
    # 原生 HTML 从构建后的 matrix/sota-2026/ 目录解析链接。
    assert '../../papers/2026/CVPR/arxiv_s1/' in out
    assert 'arxiv_s1.md' not in out


def test_sota_empty(tmp_path):
    cfg = load_example_config(); cfg.project.workspace_dir = str(tmp_path / "ws")
    repo = PaperRepository(cfg.db_path)
    out = build_sota_matrix(cfg, repo)
    assert "暂无指标数据" in out
