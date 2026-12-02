"""Phase 17 regression checks. All generated files and databases live in tmp_path."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

import pytest

from paperflow.config import load_example_config
from paperflow.db.models import PaperRecord
from paperflow.db.repository import PaperRepository
from paperflow.publisher.aggregator import _doc_href, build_index, rebuild_all
from paperflow.publisher.homepage_assets import sync_homepage_assets


@pytest.fixture
def home(tmp_path):
    cfg = load_example_config()
    cfg.project.workspace_dir = str(tmp_path / "w")
    cfg.project.paper_repo_dir = str(tmp_path / "r")
    cfg.paper_repo_path.mkdir()
    (cfg.paper_repo_path / "mkdocs.yml").write_text(
        'site_name: Test\nextra_javascript:\n  - math.js\nnav:\n  - Home: index.md\n', encoding="utf-8")
    repo = PaperRepository(tmp_path / "db.sqlite")
    return cfg, repo


def add_paper(home, i, *, code=False, published=True, venue="ARXIV", tags=None):
    cfg, repo = home
    tags = tags or ["智能体", "shared", f"keyword{i}"]
    rel = f"papers/p{i}.md"
    repo.upsert_paper(PaperRecord(
        paper_uid=f"p{i}", title=f'Paper {i} <vision> & "agent"', normalized_title=f"p{i}",
        authors_json="[]", venue=venue, pub_year=2026, pub_date=f"2026-11-{i % 28 + 1:02d}",
        fetch_date="2026-11-29", source="arxiv", tier="S" if i % 2 else "A",
        status="PUBLISHED" if published else "STAGED", md_blog_path=rel,
        abstract="English fallback that must not replace Chinese TLDR.",
        code_url=f'https://github.com/test/p{i}?x=1&y="2"' if code else None,
        topic_tags_json='["Agent"]',
    ))
    path = cfg.paper_repo_path / "docs" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + "tldr: " + json.dumps(f"中文结论 {i}：<可靠> & 安全", ensure_ascii=False) +
                    "\ntags: " + json.dumps(tags, ensure_ascii=False) + "\n---\n# Test\n", encoding="utf-8")


def sphere_data(text):
    return json.loads(re.search(r'<script type="application/json" id="pf-sphere-data">(.*?)</script>', text, re.S)[1])


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.hrefs = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs.extend(value for key, value in attrs if key == "href")


@pytest.mark.parametrize("source,expected", [
    ("venues/ARXIV-2026.md", "venues/ARXIV-2026/"),
    ("papers/2026/ARXIV/test.md", "papers/2026/ARXIV/test/"),
    ("sites/index.md", "sites/"), ("index.md", "./"),
    (r"papers\a.md", "papers/a/"), ("papers/a.md?q=1#result", "papers/a/?q=1#result"),
    ("venues/A B.md", "venues/A%20B/"), ("#pf-search", "#pf-search"),
    ("https://example.org/a.md", "https://example.org/a.md"), ("sites/", "sites/"), ("", ""),
])
def test_directory_urls(tmp_path, source, expected):
    assert _doc_href(source) == expected


def test_structure_safe_json_and_collapsed_sources(home, tmp_path):
    for i in range(25):
        add_paper(home, i, code=i in (2, 24))
    add_paper(home, 27, published=False)
    cfg, repo = home
    out = build_index(cfg, repo)
    assert "hide: [navigation, toc]" in out
    for cls in ("pf-hero-split", "pf-sphere-stage", "pf-featured-grid", "pf-paper-list"):
        assert f'class="{cls}"' in out
    assert 'id="pf-search"' in out
    assert out.count('<article class="pf-featured-card">') == 2
    assert out.count('class="pf-paper-row"') == 25  # no former 20-paper cap; featured papers searchable
    assert "English fallback" not in out
    assert 'Paper 27 &lt;vision&gt;' not in out
    assert '&lt;vision&gt; &amp; &quot;agent&quot;' in out
    assert '中文结论 24：&lt;可靠&gt; &amp; 安全' in out
    data = sphere_data(out)
    assert set(data) == {"venues", "topics"}
    assert len(data["venues"]) == 10
    assert {item["label"] for item in data["venues"]} >= {"CVPR", "arXiv", "NeurIPS"}
    assert any(item["empty"] for item in data["venues"])
    assert any(item["kind"] == "topic" for item in data["topics"])
    assert any(item["kind"] == "tag" for item in data["topics"])
    assert sum(item["kind"] == "tag" for item in data["topics"]) <= 18
    assert all(len(item["label"]) <= 18 for group in data.values() for item in group)
    assert all(".md" not in href for href in Links(out).hrefs)
    assert all(".md" not in item["href"] for group in data.values() for item in group)
    before, after = out.split('??? abstract', 1)
    assert "| 来源 |" not in before
    assert '    | 来源 |' in after
    assert "pf-bento-explore" not in out and "pf-venue-radar" not in out
    assert "<script>" not in out  # interaction is shipped once as a site asset
    # Focus cards favour code while maintaining recency among code-bearing papers.
    focus = before.split('<div class="pf-featured-grid">')[1].split('<section class="pf-paper-list"')[0]
    assert "papers/p24/" in focus and "papers/p2/" in focus


def test_hostile_names_cannot_close_json_script(home, tmp_path):
    add_paper(home, 0, tags=['</script><img src=x onerror="alert(1)">'])
    cfg, repo = home
    p = repo.get_paper("p0")
    p.topic_tags_json = json.dumps(['</script><img src=x onerror="alert(1)">'])
    repo.update_fields("p0", topic_tags_json=p.topic_tags_json)
    out = build_index(cfg, repo)
    data = sphere_data(out)
    assert data["topics"][0]["full_name"].endswith('</script><img src=x onerror="alert(1)">')
    assert '<img src=x' not in out
    assert out.count("</script>") == 1


def test_venue_limits_and_arxiv_alias_merge(home, tmp_path):
    for i in range(16):
        add_paper(home, i, venue=f"Very Long Scientific Journal Title {i}")
    add_paper(home, 18, venue="ARXIV (CORNELL UNIVERSITY)")
    cfg, repo = home
    out = build_index(cfg, repo)
    data = sphere_data(out)
    assert len(data["venues"]) == 22  # 9 core + arXiv + top 12 other venues
    arxiv = next(item for item in data["venues"] if item["label"] == "arXiv")
    assert arxiv["count"] == 1 and arxiv["href"] == "venues/ARXIV-2026/"
    assert all(len(item["label"]) <= 18 for item in data["venues"])


def test_rebuild_syncs_assets_and_resolves_all_directory_targets(home, tmp_path):
    cfg, repo = home
    # Avoid nonexistent script warnings in our isolated strict-build fixture.
    (cfg.paper_repo_path / "docs").mkdir()
    (cfg.paper_repo_path / "docs" / "math.js").write_text("", encoding="utf-8")
    add_paper(home, 0, venue="ARXIV (CORNELL UNIVERSITY)")
    rebuild_all(cfg, repo)
    docs = cfg.paper_repo_path / "docs"
    out = (docs / "index.md").read_text(encoding="utf-8")
    assert "pf-hero-split" in out and 'id="pf-sphere-data"' in out
    js = docs / "javascripts/tag_sphere.js"
    assert js.exists()
    assert "IntersectionObserver" in js.read_text(encoding="utf-8")
    config_path = cfg.paper_repo_path / "mkdocs.yml"
    first = config_path.read_text(encoding="utf-8")
    assert first.count("javascripts/tag_sphere.js") == 1 and "  - math.js" in first
    sync_homepage_assets(cfg)
    assert config_path.read_text(encoding="utf-8") == first
    data = sphere_data(out)
    hrefs = Links(out).hrefs + [item["href"] for group in data.values() for item in group]
    for href in hrefs:
        if href.startswith(("#", "https:")):
            continue
        target = docs / unquote(href).rstrip("/")
        assert target.with_suffix(".md").is_file() or (target / "index.md").is_file(), href
    from paperflow.publisher.mkdocs_service import MkDocsService
    result = MkDocsService(cfg.paper_repo_path, cfg.workspace_path).build_strict()
    assert result.ok, result.raw_output
    assert result.error_count == result.warning_count == 0


def test_empty_home_and_dry_run(home, tmp_path):
    cfg, repo = home
    out = build_index(cfg, repo)
    assert "精读正在积累" in out
    assert all(item["empty"] for item in sphere_data(out)["venues"])
    assert sphere_data(out)["topics"] == []
    rebuild_all(cfg, repo, dry_run=True)
    assert not (cfg.paper_repo_path / "docs/index.md").exists()
    assert not (cfg.paper_repo_path / "docs/javascripts/tag_sphere.js").exists()


@pytest.mark.parametrize("setting", ["", "extra_javascript: []\n", "extra_javascript: [math.js]\n"])
def test_mount_missing_or_inline_script_list(home, tmp_path, setting):
    cfg, _ = home
    path = cfg.paper_repo_path / "mkdocs.yml"
    path.write_text("site_name: Test\n" + setting, encoding="utf-8")
    sync_homepage_assets(cfg)
    text = path.read_text(encoding="utf-8")
    sync_homepage_assets(cfg)
    assert path.read_text(encoding="utf-8") == text
    assert text.count("javascripts/tag_sphere.js") == 1
    if "math.js" in setting:
        assert "math.js" in text


def test_browser_interactions_and_animation_lifecycle(home, tmp_path):
    """Run the shipped JavaScript in Chromium against an isolated generated homepage."""
    import importlib.util
    import shutil
    import subprocess
    import markdown
    from paperflow.publisher.ai_notice import append_ai_notice

    spec = importlib.util.find_spec("playwright")
    if not spec or not shutil.which("node"):
        pytest.skip("Browser regression requires the optional Playwright package and Node.js")
    cfg, repo = home
    for i in range(25):
        add_paper(home, i, code=i in (2, 24))
    sync_homepage_assets(cfg)
    body = markdown.markdown(append_ai_notice(build_index(cfg, repo)), extensions=["meta", "tables", "pymdownx.details"])
    page = tmp_path / "home.html"
    page.write_text('<!doctype html><meta charset="utf-8"><body class="md-typeset" data-md-color-scheme="default" style="margin:0;padding:24px;box-sizing:border-box"><style>*,*::before,*::after{box-sizing:border-box}</style>' + body + '</body>', encoding="utf-8")
    browser = next((str(path) for path in [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    ] if path.is_file()), None)
    options = {
        "html": str(page), "js": str(cfg.paper_repo_path / "docs/javascripts/tag_sphere.js"),
        "css": str(cfg.paper_repo_path / "docs/stylesheets/extra.css"),
        "playwright": str(Path(spec.origin).parent / "driver/package"), "browser": browser,
        "screenshot": str(tmp_path / "homepage.png"),
    }
    script = tmp_path / "browser.cjs"
    script.write_text(Path(__file__).with_name("homepage_sphere_browser.cjs").read_text(encoding="utf-8"), encoding="utf-8")
    settings = tmp_path / "browser.json"
    settings.write_text(json.dumps(options), encoding="utf-8")
    result = subprocess.run([shutil.which("node"), str(script), str(settings)], capture_output=True,
                            text=True, encoding="utf-8", timeout=90, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_browser_real_material_navigation(home, tmp_path):
    """Back/forward must restore tags after Material reprocesses inline scripts."""
    import importlib.util
    import shutil
    import subprocess
    import sys

    spec = importlib.util.find_spec("playwright")
    node = shutil.which("node")
    if not spec or not node:
        pytest.skip("Browser regression requires Playwright and Node.js")
    cfg, repo = home
    add_paper(home, 0)
    rebuild_all(cfg, repo)
    web = tmp_path / "web"
    web.mkdir()

    url = "https://paperflow.test/paper_repo/"
    (cfg.paper_repo_path / "mkdocs.yml").write_text(
        f"site_name: Navigation regression\nsite_url: {url}\n"
        "theme:\n  name: material\n  features:\n    - navigation.instant\n"
        "extra_javascript:\n  - javascripts/tag_sphere.js\n"
        "extra_css:\n  - stylesheets/extra.css\n", encoding="utf-8")
    build = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(web / "paper_repo")],
        cwd=cfg.paper_repo_path, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert build.returncode == 0, build.stdout + build.stderr
    browser = next((str(path) for path in [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    ] if path.is_file()), None)
    settings = tmp_path / "navigation.json"
    settings.write_text(json.dumps({
        "url": url, "playwright": str(Path(spec.origin).parent / "driver/package"), "browser": browser,
        "site": str(web / "paper_repo"),
    }), encoding="utf-8")
    result = subprocess.run(
        [node, str(Path(__file__).with_name("homepage_navigation_browser.cjs")), str(settings)],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
