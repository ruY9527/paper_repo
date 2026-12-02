"""首页 Venue 年份统计验收（Phase 16 新版：pf-venue-radar 雷达网格 + 杂项折叠块）。"""

from __future__ import annotations

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord, PaperStatus
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import build_index, build_venue_tables


def _paper(uid, venue, year, status=PaperStatus.PUBLISHED.value):
    return PaperRecord(paper_uid=uid, title=uid, normalized_title=uid,
        authors_json="[]", venue=venue, pub_year=year,
        pub_date=f"{year}-05-01", fetch_date=f"{year}-05-01",
        source="arxiv", tier="S", status=status,
        md_blog_path=f"papers/{year}/{venue}/{uid}.md",
        topic_tags_json='["test"]')


def test_venue_radar_grid_and_collapsible(tmp_path):
    cfg = load_example_config(); cfg.project.workspace_dir = str(tmp_path / "ws")
    cfg.project.paper_repo_dir = str(tmp_path / "r")
    repo = PaperRepository(cfg.db_path)
    # 添加核心 venue（仅 CVPR、ARXIV 有论文，其余 8 个为 0 收录）+ 一个杂牌期刊
    for uid, venue, year in [("p1","CVPR",2026),("p2","CVPR",2026),
                             ("p3","CVPR",2025),("p4","TPAMI",2024),
                             ("p5","ARXIV",2026),
                             ("p6","SCIENTIFIC REPORTS",2026)]:  # 杂牌期刊
        repo.upsert_paper(_paper(uid, venue, year))
    out = build_index(cfg, repo)

    # 9 大顶会/顶刊 + arXiv 以 pf-venue-radar 网格展示（Bento 探索区右栏）
    assert "pf-sphere-stage" in out
    # 验证所有核心 venue 都有雷达项
    for v in ["CVPR", "ECCV", "ICCV", "NeurIPS", "ICLR", "AAAI", "TPAMI", "TIP", "IJCV", "arXiv"]:
        assert v in out

    # CVPR 2026 收录 2 篇（只统计当年）
    import re
    import json
    payload = re.search(r'id="pf-sphere-data">(.*?)</script>', out, re.DOTALL)[1]
    venues = json.loads(payload)["venues"]
    venue_counts = {item["label"]: item["count"] for item in venues}

    # CVPR 应该有 2 篇（2026 年的 2 篇）
    assert venue_counts.get("CVPR", 0) == 2

    # 0 收录的顶会应带 .is-empty 弱化类
    assert any(item["empty"] for item in venues)
    # 至少 ECCV、ICCV、NeurIPS、ICLR、AAAI、TPAMI、TIP、IJCV 中有 0 收录的
    empty_count = sum(item["empty"] for item in venues)
    assert empty_count >= 6, f"期望至少 6 个空收录项，实际 {empty_count}"

    # 其它来源期刊折叠块（因为有 SCIENTIFIC REPORTS）
    assert "??? abstract" in out
    assert "以列表查看全部来源明细" in out


def test_venue_tables_include_other_sources(tmp_path):
    cfg = load_example_config(); cfg.project.workspace_dir = str(tmp_path / "ws")
    cfg.project.paper_repo_dir = str(tmp_path / "r")
    repo = PaperRepository(cfg.db_path)
    repo.upsert_paper(_paper("p5","ARXIV",2026))
    tables = build_venue_tables(cfg, repo)
    assert "ARXIV" in tables
    assert "p5" in tables["ARXIV"]
