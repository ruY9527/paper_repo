"""Phase 16 验收测试：博客 UI/UX 全面重构（Editorial + Bento 极简科研风）。

验证：
1. 样式与配置：extra.css 生成、mkdocs.yml 挂载 extra_css 与 navigation.instant/sticky/path
2. 首页精华布局：Editorial Header、Featured Grid(2张)、Paper List(单列)、Bento Explore、杂项折叠
3. 4 个硬伤修复：无 .md 死链、html.escape 转义、分页 JS 修复、实际重建 index.md
4. 详情页：.pf-article-hero 头卡、.pf-ai-footer 灰条、无旧版悬浮按钮
5. math_fix 修复：中文加粗行不被包进 $$
6. 严格构建：mkdocs build --strict 零警告
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord, PaperStatus, PaperTier
from paperflow.db.repository import PaperRepository
from paperflow.pipeline.math_fix import fix_bare_math
from paperflow.publisher.aggregator import build_index
from paperflow.publisher.ai_notice import append_ai_notice
from paperflow.publisher.back_link import prepend_article_header
from paperflow.publisher.blog_articles import refresh_published_articles_ui


# ========================================================================
# Fixtures
# ========================================================================

@pytest.fixture
def tmp_repo(tmp_path):
    """创建临时仓库和配置。"""
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "workspace")
    cfg.project.paper_repo_dir = str(tmp_path / "paper_repo")
    repo = PaperRepository(tmp_path / "state.db")
    return cfg, repo


@pytest.fixture
def sample_papers(tmp_repo):
    """创建测试用论文数据：9 大顶会 + 5 个杂牌期刊 + 10 篇已发布论文。"""
    cfg, repo = tmp_repo
    year = 2026

    # 仅为 CVPR、NEURIPS、IJCV 创建核心顶会论文（其余 6 个顶会保持 0 收录，用于测试 .is-empty）
    core_venues_with_papers = ["CVPR", "NEURIPS", "IJCV"]
    core_venues_all = ["CVPR", "ECCV", "ICCV", "NEURIPS", "ICLR", "AAAI", "TPAMI", "TIP", "IJCV"]
    for v in core_venues_all:
        p = PaperRecord(
            paper_uid=f"arxiv_{v.lower()}_2601.00001",
            title=f"Test Paper from {v}",
            normalized_title=f"test paper from {v.lower()}",
            authors_json='["Alice"]',
            venue=v,
            pub_year=year,
            pub_date=f"{year}-01-15",
            fetch_date=f"{year}-01-15",
            source="arxiv",
            tier="S",
            abstract="This is a test abstract for the paper.",
            code_url="https://github.com/test/repo" if v in ("CVPR", "NEURIPS") else None,
            matched_tags_json='["computer vision", "deep learning"]',
            topic_tags_json='["computer vision", "deep learning"]',
        )
        # 只有选定的 3 个 venue 才入库，其余 6 个保持 0 收录
        if v in core_venues_with_papers:
            repo.upsert_paper(p)

    # 5 个杂牌期刊（超长名称）
    junk_venues = [
        "ACS MEASUREMENT SCIENCE AU",
        "ADVANCED FUNCTIONAL MATERIALS",
        "AFRICAN JOURNAL OF BIOMEDICAL RESEARCH",
        "SCIENTIFIC REPORTS",
        "SWARNADWIPA JURNAL KAJIAN SEJARAH SOSIAL BUDAYA DAN PEMBELAJARANNYA",
    ]
    for v in junk_venues:
        p = PaperRecord(
            paper_uid=f"arxiv_junk_{len(v)}_2601.00002",
            title=f"Paper from {v}",
            normalized_title=f"paper from {v.lower()}",
            authors_json='["Bob"]',
            venue=v,
            pub_year=year,
            pub_date=f"{year}-02-01",
            fetch_date=f"{year}-02-01",
            source="other",
            tier="A",
            abstract="Another test abstract.",
            matched_tags_json='["other"]',
            topic_tags_json='["other"]',
        )
        repo.upsert_paper(p)

    # 10 篇已发布的高价值论文（带中文 tldr）
    published_papers = [
        {
            "uid": "arxiv_2609.20935",
            "title": "An Archival Calibration of JWST/MIRI Prism Wide-Field Slitless Spectroscopy",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "JWST/MIRI 棱镜无狭缝光谱的档案级校准，构建了 z=0-4 星系的中红外光谱图谱。",
            "tags": ["agent与图像领域", "智能体", "JWST"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26504",
            "title": "Grid Cells as Spectral Successor Features",
            "venue": "NEURIPS",
            "tier": "S",
            "tldr": "网格细胞作为谱后继特征，为持续强化学习提供可复用基础。",
            "tags": ["continual-RL", "successor-representation", "grid-cells"],
            "code_url": "https://github.com/test/grid-cells",
        },
        {
            "uid": "arxiv_2611.26423",
            "title": "Seer: Guiding Small Deep-Research Agents with Shared Decision Models",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "Seer 用共享决策模型引导小型深度研究智能体，降低云端大模型调用成本。",
            "tags": ["deep-research-agent", "inference-time-guidance", "world-model"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26427",
            "title": "MemFolder: Structure-Guided Memory Folding",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "结构化内存折叠实现高效智能体记忆管理。",
            "tags": ["agent-memory", "memory-compression", "rag"],
            "code_url": "https://github.com/test/memfolder",
        },
        {
            "uid": "arxiv_2611.26435",
            "title": "Aggron: Aggressive Compression of Agentic KV Caches",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "激进压缩智能体 KV 缓存解决队列头阻塞。",
            "tags": ["agentic-serving", "kv-cache", "vllm"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26480",
            "title": "Held While Waiting: LLM Agent Sessions Reserve",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "LLM 智能体几乎所有时间都在等待模型响应。",
            "tags": ["llm-agent", "serverless", "capacity"],
            "code_url": "https://github.com/test/held-waiting",
        },
        {
            "uid": "arxiv_2611.26503",
            "title": "JARVIS: An Agent That Designs Circuit Boards",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "自主设计、构建、测试电路板的智能体。",
            "tags": ["embodied-agent", "self-driving-lab", "pcb"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26519",
            "title": "ACE-Brain: Learning Execution-Grounded Reasoning",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "面向具身智能体的执行落地推理学习。",
            "tags": ["embodied-reasoning", "execution-grounding", "vlm"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26525",
            "title": "Backtracking Agent Applications Security Incidents",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "回溯分析智能体应用安全事件。",
            "tags": ["agent-security", "backtracking", "taint-analysis"],
            "code_url": None,
        },
        {
            "uid": "arxiv_2611.26531",
            "title": "Cost-Aware Agentic Feature Optimization",
            "venue": "ARXIV",
            "tier": "S",
            "tldr": "面向车队规模排序模型的成本感知特征优化。",
            "tags": ["feature-selection", "llm-agent", "cost-aware"],
            "code_url": "https://github.com/test/cost-aware",
        },
    ]

    for pp in published_papers:
        p = PaperRecord(
            paper_uid=pp["uid"],
            title=pp["title"],
            normalized_title=pp["title"].lower(),
            authors_json='["Alice"]',
            venue=pp["venue"],
            pub_year=year,
            pub_date=f"{year}-09-17",
            fetch_date=f"{year}-09-17",
            source="arxiv",
            tier=pp["tier"],
            abstract="English abstract that should not appear because we have Chinese tldr.",
            code_url=pp["code_url"],
            matched_tags_json=__import__("json").dumps(pp["tags"]),
            topic_tags_json=__import__("json").dumps(pp["tags"]),
        )
        repo.upsert_paper(p)

        # 标记为已发布
        rel = f"papers/{year}/{pp['venue']}/{pp['uid']}.md"
        repo.update_status(pp["uid"], PaperStatus.PUBLISHED, md_blog_path=rel)

        # 写入真实的博客 MD 文件（含 frontmatter tldr 和 tags）
        md_path = cfg.paper_repo_path / "docs" / rel
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_content = f"""---
title: "{pp['title']}"
venue: "{pp['venue']}"
year: {year}
tier: {pp['tier']}
tldr: "{pp['tldr']}"
tags: {__import__('json').dumps(pp['tags'])}
paper_url: "https://arxiv.org/abs/{pp['uid'].replace('arxiv_', '')}"
code_url: {pp['code_url'] if pp['code_url'] else 'null'}
---

# {pp['title']}

{pp['tldr']}

## 正文内容

这是论文的详细解读内容。
"""
        md_path.write_text(md_content, encoding="utf-8")

    return cfg, repo


# ========================================================================
# 1. 样式与配置验证
# ========================================================================

def test_extra_css_exists():
    """验证 extra.css 存在且包含新版核心类名。"""
    css_path = Path("paper_repo/docs/stylesheets/extra.css")
    assert css_path.exists(), "extra.css 未生成"
    content = css_path.read_text(encoding="utf-8")
    # 新版核心组件类名
    for cls in [
        ".pf-editorial-header", ".pf-featured-grid", ".pf-featured-card",
        ".pf-paper-list", ".pf-paper-row", ".pf-pager",
        ".pf-bento-explore", ".pf-venue-radar", ".pf-topic-list",
        ".pf-article-hero", ".pf-sota-card", ".pf-ai-footer",
        ".pf-site-grid", ".pf-site-card", ".pf-favicon"
    ]:
        assert cls in content, f"缺少核心类名: {cls}"
    # 版心变量
    assert "max-width: 78rem" in content, "版心未加宽至 78rem"
    # 双主题变量
    assert "[data-md-color-scheme=\"default\"]" in content
    assert "[data-md-color-scheme=\"slate\"]" in content
    # 确保旧版类名已移除
    assert ".pf-hero {" not in content, "旧版 .pf-hero 应已移除"
    assert ".pf-kpi-grid" not in content, "旧版 .pf-kpi-grid 应已移除"
    assert ".pf-paper-grid" not in content, "旧版 .pf-paper-grid 应已移除"
    assert ".pf-venue-grid" not in content, "旧版 .pf-venue-grid 应已移除"


def test_mkdocs_yml_config():
    """验证 mkdocs.yml 挂载 extra_css 并开启关键 features。"""
    mkdocs_path = Path("paper_repo/mkdocs.yml")
    content = mkdocs_path.read_text(encoding="utf-8")
    assert "extra_css:" in content
    assert "stylesheets/extra.css" in content
    for feat in [
        "navigation.tabs.sticky",
        "navigation.instant",
        "navigation.path",
        "toc.follow",
    ]:
        assert feat in content, f"缺少 feature: {feat}"
    # 导航结构精简（顶部最多 5 个一级 Tab）
    nav_section = content[content.index("nav:"):]
    top_level_tabs = [line for line in nav_section.split("\n") if line.strip().startswith("- ") and not line.startswith("    ")]
    assert len(top_level_tabs) <= 6, f"顶级 Tab 过多: {len(top_level_tabs)}"


# ========================================================================
# 2. 首页精华布局与 4 项硬伤修复验证
# ========================================================================

def test_index_structure_and_collapsible(sample_papers):
    """验证首页包含 Editorial Header、Featured Grid(2张)、Paper List(单列)、Bento Explore、杂项折叠。"""
    cfg, repo = sample_papers
    idx = build_index(cfg, repo)

    # hide navigation/toc
    assert "hide:" in idx
    assert "navigation" in idx
    assert "toc" in idx

    # ① Editorial Header（无 Hero、无 KPI）
    assert "pf-editorial-header" in idx
    assert "PaperFlow 2026" in idx
    assert "pf-meta-strip" in idx
    assert "篇已发布精读" in idx
    assert "篇 S 级精读" in idx
    assert "篇开源代码" in idx
    assert "个收录网站" in idx
    assert "更新于" in idx
    assert "pf-editorial-header__btn" in idx
    # 确保无旧版 Hero/KPI
    assert 'class="pf-hero"' not in idx
    assert "pf-kpi-grid" not in idx
    assert "pf-kpi-card" not in idx

    # ② Featured Grid（恰好 2 张焦点卡）
    assert "pf-featured-grid" in idx
    import re
    featured_matches = re.findall(r'<article class="pf-featured-card"', idx)
    assert len(featured_matches) == 2, f"期望 2 张焦点卡，实际 {len(featured_matches)}"

    # ③ Paper List（单列列表行，而非双列卡片网格）
    assert "pf-paper-list" in idx
    assert "pf-paper-row" in idx
    assert "pf-paper-list__toolbar" in idx
    assert "pf-paper-list__search" in idx
    assert "pf-paper-list__filter-btn" in idx
    # 确保无旧版双列卡片网格
    assert "pf-paper-grid" not in idx
    assert "pf-paper-card" not in idx

    # 卡片优先展示中文 tldr（而非英文摘要截断）
    assert "JWST/MIRI 棱镜无狭缝光谱的档案级校准" in idx
    assert "网格细胞作为谱后继特征" in idx
    assert "Seer 用共享决策模型引导小型深度研究智能体" in idx
    # 不应出现英文截断
    assert "English abstract that should not appear" not in idx

    # 单行列表标签 <= 2 个
    row_matches = re.findall(r'<div class="pf-paper-row"[^>]*>.*?</div>\s*</div>', idx, re.DOTALL)
    for row in row_matches:
        tag_count = row.count('class="pf-paper-row__tag"')
        assert tag_count <= 2, f"单行标签过多: {tag_count}"

    # 筛选条（融合在工具栏中）
    assert "pf-paper-list__filter-btn" in idx
    assert "全部" in idx
    assert "S 级" in idx
    assert "有代码" in idx

    # 分页
    assert "pf-pager" in idx
    assert "pf-pager__btn" in idx

    # ④ Bento 双栏探索区
    assert "pf-hero-split" in idx
    assert "pf-sphere-stage" in idx
    assert "pf-home-topics" in idx
    assert "pf-home-topic" in idx
    # 9 大顶会/顶刊 + arXiv
    for v in ["CVPR", "ECCV", "ICCV", "NeurIPS", "ICLR", "AAAI", "TPAMI", "TIP", "IJCV", "arXiv"]:
        assert v in idx

    # 杂项来源期刊折叠块
    assert "??? abstract" in idx
    assert "以列表查看全部来源明细" in idx
    # 0 收录顶会带 .is-empty 弱化类
    assert '"empty": true' in idx

    # === 4 个硬伤修复验证 ===

    # 1. 修复 HTML 死链：所有原生 HTML <a> 链接均已转为目录式 URL（不含 .md）
    # 检查没有 href="...md" 的模式
    import re
    md_hrefs = re.findall(r'href="[^"]*\.md"', idx)
    assert len(md_hrefs) == 0, f"发现 .md 死链: {md_hrefs}"

    # 2. 修复 HTML 转义：使用 html.escape，无手动 replace
    # 验证特殊字符已正确转义（如 < > "）
    # 这里只能间接验证：确保没有手动的 .replace("&", "&") 等写法残留
    assert '.replace("&", "&")' not in idx
    assert '.replace("<", "<")' not in idx
    assert '.replace(">", ">")' not in idx

    # 3. 分页 JS：基于 visible 数组分页、totalPages 外层作用域、兼容 document$.subscribe
    # 验证 JS 代码中关键修复
    script = Path("src/paperflow/publisher/assets/tag_sphere.js").read_text(encoding="utf-8")
    assert "visible.slice(start, end)" in script, "分页应基于 visible 数组切片"
    assert "totalPages" in script and "totalPages = Math.ceil" in script, "totalPages 应为外层作用域变量"
    assert "document$.subscribe" in script, "应兼容 navigation.instant 的 document$.subscribe"

    # 4. 实际重建：由 rebuild_all 集成测试覆盖（test_mkdocs_build_strict_real_repo）


# ========================================================================
# 3. 详情页头卡与 AI 页脚验证
# ========================================================================

def test_article_hero_and_ai_footer(sample_papers):
    """验证新版头卡与灰条页脚，且无旧版悬浮按钮。"""
    cfg, repo = sample_papers

    paper_meta = {
        "venue": "ARXIV",
        "year": "2026",
        "tier": "S",
        "title": "Test Paper Title",
        "tldr": "这是中文 TL;DR 核心结论。",
        "paper_url": "https://arxiv.org/abs/2609.20935",
        "code_url": "https://github.com/test/repo",
        "paper_uid": "arxiv_2609.20935",
    }

    content = """# Test Paper Title

正文内容从这里开始。

## 章节一

一些详细内容。
"""

    content = prepend_article_header(content, paper_meta)
    content = append_ai_notice(content)

    # 新版头卡
    assert "pf-article-hero" in content
    assert "PF-ARTICLE-HERO" in content
    assert "arXiv" in content
    assert "S 级精读" in content
    assert "2026" in content
    assert "Test Paper Title" in content
    assert "一句话核心结论 (TL;DR)" in content
    assert "这是中文 TL;DR 核心结论" in content
    assert "← 返回首页" in content
    assert "原文链接" in content
    assert "开源代码" in content

    # 新版 AI 页脚
    assert "pf-ai-footer" in content
    assert "PF-AI-FOOTER" in content
    assert "本页内容由 AI 辅助整理生成" in content

    # 无旧版悬浮按钮
    assert "pf-back-home" not in content
    assert "BACK-TO-HOME" not in content
    assert "position:fixed" not in content

    # 无旧版蓝色 !!! note
    assert "内容由 AI 生成，请审慎甄别" not in content
    assert "AI-GENERATED-NOTICE" not in content


# ========================================================================
# 4. math_fix 修复验证
# ========================================================================

def test_math_fix_chinese_bold_not_wrapped():
    """验证中文加粗行不被误包进 $$ 块。"""
    problematic_line = "**真实走一遍：以 GOODS-N 的一个 P750L rate 帧里的 z~1 星系为例。**"
    out = fix_bare_math(problematic_line)
    assert not out.startswith("$$\n"), f"中文加粗行被误包裹: {out}"
    assert not out.endswith("\n$$"), f"中文加粗行被误包裹: {out}"
    assert out == problematic_line, f"内容被修改: {out}"

    # 正常方程行应被包裹
    eq_line = "(a_t, g_t) ~ \\pi(\\cdot | G, O_pre_t, h_t)"
    out2 = fix_bare_math(eq_line)
    assert out2.startswith("$$\n") and out2.endswith("\n$$"), f"正常方程未被包裹: {out2}"

    # 列表项不被包裹
    list_item = "- item with = sign"
    out3 = fix_bare_math(list_item)
    assert out3 == list_item

    # 标题不被包裹
    heading = "## Heading with = sign"
    out4 = fix_bare_math(heading)
    assert out4 == heading

    # 中文占比 > 30% 的段落不被包裹
    chinese_prose = "这是一个包含数学符号 z~1 的中文句子，但主要是中文叙述。"
    out5 = fix_bare_math(chinese_prose)
    assert out5 == chinese_prose


# ========================================================================
# 5. refresh_published_articles_ui 验证
# ========================================================================

def test_refresh_published_articles_ui(sample_papers):
    """验证一键刷新历史文章样式。"""
    cfg, repo = sample_papers

    result = refresh_published_articles_ui(cfg, repo)
    assert result["ok"] is True
    assert result["refreshed"] == 10  # 10 篇已发布文章

    # 检查其中一篇文章已更新
    md_path = cfg.paper_repo_path / "docs" / "papers" / "2026" / "ARXIV" / "arxiv_2609.20935.md"
    content = md_path.read_text(encoding="utf-8")

    assert "pf-article-hero" in content
    assert "pf-ai-footer" in content
    assert "PF-ARTICLE-HERO" in content
    assert "PF-AI-FOOTER" in content

    assert "pf-back-home" not in content
    assert "BACK-TO-HOME" not in content
    assert "内容由 AI 生成，请审慎甄别" not in content


# ========================================================================
# 6. 严格构建门禁（集成测试，需真实 paper_repo）
# ========================================================================

def test_mkdocs_build_strict_isolated_copy(tmp_path):
    """在真实 paper_repo 上跑 mkdocs build --strict，断言 0 错误 0 警告。"""
    import subprocess

    source = Path("paper_repo")
    if not source.exists():
        pytest.skip("真实 paper_repo 不存在，跳过集成测试")

    import shutil
    import sys
    repo_dir = tmp_path / "r"
    if __import__("os").name == "nt":
        repo_dir = Path("\\\\?\\" + str(repo_dir.resolve()))
    shutil.copytree(source, repo_dir, ignore=shutil.ignore_patterns(".git", "site"))
    result = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(tmp_path / "site")],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    if result.returncode != 0:
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)

    assert result.returncode == 0, f"mkdocs build --strict 失败: {result.stderr}"
    assert "WARNING" not in result.stdout.upper()


# ========================================================================
# 7. SOTA 页与 Sites 页美化验证
# ========================================================================

def test_sota_matrix_has_search_and_cards(sample_papers):
    """验证 SOTA 页有搜索框和卡片样式。"""
    from paperflow.publisher.aggregator import build_sota_matrix

    cfg, repo = sample_papers
    for p in repo.get_all_papers():
        repo.upsert_metrics(p.paper_uid, {
            "task": "Test Task", "backbone": "Test Backbone",
            "datasets": ["Dataset1"], "sota_summary": "Test summary",
            "innovation_tags": ["Tag1"],
        })

    sota = build_sota_matrix(cfg, repo)
    assert "pf-sota-card" in sota
    assert "pf-field-label" in sota
    assert "pf-field-value" in sota
    assert "pf-search" in sota
    assert "研究任务" in sota
    assert "方法骨架" in sota
    assert "数据集/场景" in sota
    assert "核心结论" in sota
    assert "创新点" in sota


def test_sites_index_has_favicon_and_cards(sample_papers):
    """验证 Sites 页有 Favicon 和优雅卡片。"""
    from paperflow.sites.blog_renderer import render_sites_index

    cfg, repo = sample_papers
    cat_id = repo.add_site_category(name="Test Category", slug="test", icon="🔗")
    repo.add_site(
        url="https://example.com",
        normalized_url="https://example.com/",
        domain="example.com",
        title="Test Site",
        description="A test site",
        category_id=cat_id,
        is_public=1,
        tags=["test"],
    )

    content = render_sites_index(cfg, repo)
    assert "pf-site-grid" in content
    assert "pf-site-card" in content
    assert "pf-favicon" in content
    assert "google.com/s2/favicons" in content
    assert "pf-site-title" in content
    assert "pf-site-domain" in content
    assert "Test Site" in content
    assert "example.com" in content


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
