"""Phase 18: hostile inputs, domain rules, real site links and browser workflows.

Every generated page, database, browser fixture and build lives under tmp_path.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urljoin, urlsplit

import pytest

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import build_open_source, build_sota_matrix, rebuild_all
from paperflow.publisher.homepage_assets import sync_homepage_assets
from paperflow.publisher.matrix_formatter import (
    classify_domain, clean_innovation_tags, clean_metric_field, identify_project_link,
    plain_text, truncate_text,
)


class Elements(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


@pytest.fixture
def matrix_home(tmp_path):
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "workspace")
    cfg.project.paper_repo_dir = str(tmp_path / "repo")
    cfg.paper_repo_path.mkdir()
    (cfg.paper_repo_path / "mkdocs.yml").write_text(
        "site_name: Matrix regression\nsite_url: https://paperflow.test/paper_repo/\n"
        "theme:\n  name: material\n  palette:\n    - scheme: default\n    - scheme: slate\n  features:\n    - navigation.instant\n"
        "extra_javascript: []\nextra_css:\n  - stylesheets/extra.css\n"
        "nav:\n  - Home: index.md\n  - Matrix: matrix/sota-2026.md\n"
        "  - Projects: matrix/open-source-2026.md\n", encoding="utf-8")
    repo = PaperRepository(cfg.db_path)
    titles = ["Agent Planning Alpha", "Robot Control Beta", "Hyperspectral Image Fusion Gamma",
              "KV Cache Compression Delta", "Security Audit Epsilon", "JWST Calibration Zeta"]
    urls = ["https://github.com/team/alpha", "https://github.com/team/beta",
            "https://huggingface.co/spaces/team/gamma", "https://gitlab.com/team/subgroup/delta/-/tree/main",
            "https://rogue-ai.surge.sh", ""]
    for i, (title, url) in enumerate(zip(titles, urls)):
        uid = f"matrix_p{i}"
        rel = f"papers/2026/arXiv/{uid}.md"
        paper = PaperRecord(
            paper_uid=uid, title=title, normalized_title=title.lower(), authors_json="[]",
            venue="arXiv", pub_year=2026, fetch_date="2026-11-29", source="arxiv", tier="S",
            status="PUBLISHED", code_url=url, code_stars=42 if i == 0 else (0 if i == 2 else None),
            md_blog_path=rel, paper_url=f"https://example.org/papers/{i}", topic_tags_json='["Agent与图像领域"]')
        repo.upsert_paper(paper)
        repo.upsert_metrics(uid, {
            "task": title + " task",
            "backbone": {"policy_agent": "**GPT-6** `agent`", "primary_critic": "Critic",
                         "additional_model": "CompleteBenchmarkIdentifier " * 30},
            "datasets": {"benchmark_count": 12, "benchmarks": ["RoboTwin 2.0", "Dataset extra", "Dataset final"]},
            "sota_summary": "准确率提升 12.3%，保持全部完整句子。" * 15,
            "innovation_tags": ["intent-grounded-action-level-critique", "planning", "consistency",
                                "memory", "latent-control", "planning", "complete-audit-trail"],
        })
        path = cfg.paper_repo_path / "docs" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('---\ntitle: ' + json.dumps(title) + '\ntldr: "中文简介优先：解决真实问题。"\n---\n# Note\n', encoding="utf-8")
    return cfg, repo


def test_nested_metrics_preserve_full_content_and_clean_labels():
    value = {"policy_agent": "**GPT-6** `code` [标题](../papers/a.md)",
             "zero_shot_success": {"RoboTwin": 91}, "extra_field": ["first", "last unabridged detail"]}
    clean = clean_metric_field(json.dumps(value, ensure_ascii=False), max_items=2, max_chars=70)
    assert "策略模型" in clean["full_text"] and "零样本成功率" in clean["full_text"]
    assert "Extra field" in clean["full_text"]
    assert "last unabridged detail" in clean["full_text"]
    assert len(clean["items"]) == 2
    assert not re.search(r"\*\*|`|\[[^\]]+\]\([^)]*\)", clean["full_text"])
    assert "policy_agent" not in str(clean) and "zero_shot_success" not in str(clean)


@pytest.mark.parametrize("source,limit,expected", [
    ("alpha betagamma delta", 12, "alpha…"),
    ("alpha 12.345678 beta", 12, "alpha…"),
    ("一句完整的话。下一句很长很长", 11, "一句完整的话。…"),
    ("UnbreakableBenchmarkIdentifier", 12, "…"),
    ("short", 10, "short"),
])
def test_truncation_never_slices_tokens(source, limit, expected):
    assert truncate_text(source, limit) == expected


def test_empty_metrics_and_scalar_types():
    assert clean_metric_field(None)["full_text"] == "未提供"
    assert clean_metric_field({"success_rate": 91.25, "enabled": True})["full_text"] == "成功率：91.25\nEnabled：是"
    assert "astronomy instrument" in plain_text("astronomy_instrument_calibration_and_spectral_atlas")
    assert plain_text("Galaxies at $z=0-4$") == "Galaxies at z=0-4"
    fields = clean_metric_field({"**policy_agent**": None, "[benchmark_count](../a.md)": 12})
    assert fields["full_text"] == "策略模型：未提供\n基准数：12"


def test_innovation_capsules_are_short_unique_and_count_hidden_items():
    tags, more = clean_innovation_tags('["cross-episode-memory-and-planning-controller", "short", "SHORT", "third", "fourth", "fifth"]')
    assert len(tags) == 4 and more == 1
    assert all(len(t) <= 28 and "_" not in t and "**" not in t for t in tags)
    assert tags[0].rstrip("…").endswith(("memory", "and", "planning", "episode", "cross"))


@pytest.mark.parametrize("topics", ['["Agent与图像领域"]', '["Agent"]'])
@pytest.mark.parametrize("title,task,expected", [
    ("Agent planning", "multi-agent reasoning", "agent"),
    ("HSI-MSI image fusion", "hyperspectral reconstruction", "fusion_vision"),
    ("Aggron KV Cache Compression", "serving; migrated analysis to image fusion", "systems"),
    ("Security Audit", "agent security; no image-fusion task", "security"),
    ("Direct Robot Control", "no image-fusion task in the paper", "embodied"),
    ("JARVIS Circuit Boards", "autonomous hardware design", "embodied"),
    ("JWST spectroscopy calibration", "astronomy instrument calibration", "general"),
])
def test_classification_uses_the_actual_task(title, task, expected, topics):
    paper = SimpleNamespace(title=title, topic_tags_json=topics)
    assert classify_domain(paper, {"task": task})[0] == expected


def test_generic_agent_innovation_does_not_reclassify_an_astronomy_task():
    paper = SimpleNamespace(title="JWST Spectroscopy Calibration", topic_tags_json='["Agent"]')
    assert classify_domain(paper, {"task": "astronomy instrument calibration",
                                   "innovation_tags": ["AI_assisted_measurement_agent_layer"]})[0] == "general"


@pytest.mark.parametrize("url,kind,clone", [
    ("https://github.com/owner/repo/tree/main", "github", "git clone https://github.com/owner/repo.git"),
    ("https://gitlab.com/group/subgroup/repo/-/tree/main", "gitlab", "git clone https://gitlab.com/group/subgroup/repo.git"),
    ("https://huggingface.co/spaces/team/demo", "huggingface", ""),
    ("https://rogue-ai.surge.sh", "project", ""),
    ("https://owner.github.io/project", "project", ""),
    ("https://github.com.evil.example/team/repo", "project", ""),
    ("https://github.com/topics/agents", "project", ""),
    ("javascript:alert(1)", "project", ""),
    ("https://github.com:invalid/owner/repo", "project", ""),
])
def test_project_type_and_clone_commands(url, kind, clone):
    result = identify_project_link(url)
    assert result["kind"] == kind and result["clone"] == clone
    if url.startswith("javascript:"):
        assert result["url"] == ""


def test_sota_html_has_safe_fields_views_and_working_article_urls(matrix_home):
    cfg, repo = matrix_home
    out = build_sota_matrix(cfg, repo)
    parser = Elements(out)
    visible = " ".join(parser.text)
    assert out.startswith("---\nhide: [navigation, toc]\n---")
    assert 'class="pf-matrix-card pf-sota-card"' in out
    assert 'class="pf-matrix-table"' in out and 'data-matrix-view="table"' in out
    assert 'id="pf-matrix-search"' in out and 'data-compare-key=' in out
    assert "展开完整指标" in out and "CompleteBenchmarkIdentifier" in out
    assert not re.search(r"\*\*|`|\[[^\]]+\]\([^)]*\.md", visible)
    assert "policy_agent" not in visible and "benchmark_count" not in visible
    assert not any(tag == "script" for tag, _ in parser.tags)
    for tag, attrs in parser.tags:
        if tag == "a":
            href = attrs["href"]
            assert not urlsplit(href).path.endswith(".md")
            if not urlsplit(href).scheme:
                path = unquote(urlsplit(urljoin("https://paperflow.test/paper_repo/matrix/sota-2026/", href)).path)
                if path.startswith("/paper_repo/papers/"):
                    assert (cfg.paper_repo_path / "docs" / path.removeprefix("/paper_repo/").rstrip("/")).with_suffix(".md").is_file()
                else:
                    assert path == "/paper_repo/matrix/open-source-2026/"


def test_untrusted_titles_metrics_and_urls_cannot_inject_html(matrix_home):
    cfg, repo = matrix_home
    repo.update_fields("matrix_p0", title='<img src=x onerror="alert(1)"> **Title**', code_url="javascript:alert(1)")
    repo.upsert_metrics("matrix_p0", {"backbone": {"policy_agent": '<script>alert("x")</script>'},
                                        "sota_summary": '" onclick="evil()'})
    out = build_sota_matrix(cfg, repo)
    assert "&lt;img" in out and "&lt;script&gt;" in out
    parser = Elements(out)
    assert not any(tag in ("img", "script") for tag, _ in parser.tags)
    assert not any(any(k.startswith("on") for k in attrs) for _, attrs in parser.tags)
    assert not any(attrs.get("href", "").startswith("javascript:") for _, attrs in parser.tags)


def test_open_source_links_stars_chinese_tldr_and_clone(matrix_home):
    cfg, repo = matrix_home
    out = build_open_source(cfg, repo)
    assert out.startswith("---\nhide: [navigation, toc]\n---")
    assert 'class="pf-repo-grid"' in out and "中文简介优先" in out
    assert "HuggingFace" in out and "GitHub" in out and "GitLab" in out
    assert "★ 42" in out and "—" not in out
    demo = re.search(r'<article class="pf-repo-card" data-project-kind="project".*?</article>', out, re.S)[0]
    assert "rogue-ai.surge.sh" in demo
    assert "data-clone" not in demo and "直达仓库" not in demo
    assert "访问项目 / Demo" in demo
    assert "git clone https://github.com/team/alpha.git" in out
    assert "git clone https://gitlab.com/team/subgroup/delta.git" in out
    assert not re.search(r'href="[^"]*\.md(?:[?#][^"]*)?"', out)


def test_missing_note_falls_back_to_paper_and_does_not_claim_internal_note(matrix_home):
    cfg, repo = matrix_home
    (cfg.paper_repo_path / "docs/papers/2026/arXiv/matrix_p0.md").unlink()
    out = build_open_source(cfg, repo)
    first = re.search(r'<article class="pf-repo-card".*?</article>', out, re.S)[0]
    assert 'data-has-note="false"' in first
    assert 'href="https://example.org/papers/0"' in first
    assert "精读笔记" not in first


def test_assets_and_empty_pages_are_idempotent_and_strictly_buildable(matrix_home, tmp_path):
    cfg, repo = matrix_home
    rebuild_all(cfg, repo)
    config = (cfg.paper_repo_path / "mkdocs.yml").read_text(encoding="utf-8")
    assert config.count("javascripts/matrix_ui.js") == 1
    assert (cfg.paper_repo_path / "docs/javascripts/matrix_ui.js").is_file()
    sync_homepage_assets(cfg)
    assert (cfg.paper_repo_path / "mkdocs.yml").read_text(encoding="utf-8") == config
    from paperflow.publisher.mkdocs_service import MkDocsService
    result = MkDocsService(cfg.paper_repo_path, cfg.workspace_path).build_strict()
    assert result.ok and result.error_count == result.warning_count == 0, result.raw_output
    empty = PaperRepository(tmp_path / "empty.sqlite")
    assert 'data-matrix-empty' in build_sota_matrix(cfg, empty)
    assert 'data-matrix-empty' in build_open_source(cfg, empty)


def test_matrix_browser_workflows(matrix_home, tmp_path):
    """Real Material navigation, filters, table, comparison, keyboard and copy."""
    import importlib.util
    import shutil
    import subprocess
    import sys
    spec = importlib.util.find_spec("playwright")
    node = shutil.which("node")
    if not spec or not node:
        pytest.skip("Browser regression requires optional Playwright and Node.js")
    cfg, repo = matrix_home
    rebuild_all(cfg, repo)
    site = tmp_path / "site"
    build = subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(site)],
                           cwd=cfg.paper_repo_path, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert build.returncode == 0, build.stdout + build.stderr
    browser = next((str(p) for p in [Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                                    Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")] if p.is_file()), None)
    settings = tmp_path / "browser.json"
    settings.write_text(json.dumps({"site": str(site), "playwright": str(Path(spec.origin).parent / "driver/package"),
                                    "browser": browser, "output": str(tmp_path)}), encoding="utf-8")
    result = subprocess.run([node, str(Path(__file__).with_name("knowledge_matrix_browser.cjs")), str(settings)],
                            cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
