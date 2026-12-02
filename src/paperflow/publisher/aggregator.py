"""知识矩阵与自动聚合页面生成器（04 文档第 2 节）。

每次 publish 直接查 papers + paper_metrics 两表，幂等覆盖 paper_repo/docs/ 下汇总页。
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from ..config import ALL_VENUES, VENUE_DISPLAY_NAMES, AppConfig
from ..db.models import PaperStatus, PaperTier
from ..db.repository import PaperRepository
from ..utils.logger import get_logger
from ..utils.timeutil import today_date

logger = get_logger()


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _tldr_of(paper) -> str:
    """从论文获取 TL;DR：优先 frontmatter tldr，回退 paper_metrics.tldr，最后截断 abstract。"""
    # 这个函数在 build_index 中会被更详细的逻辑替代，保留兼容
    if not paper.abstract:
        return "—"
    first = paper.abstract.strip().split(". ")[0]
    return first[:100] + ("…" if len(first) > 100 else "")


def _extract_tldr_from_md(md_path: Path) -> str | None:
    """从博客 MD 的 frontmatter 读取中文 tldr 字段。"""
    if not md_path.exists():
        return None
    try:
        import frontmatter as _fm
        post = _fm.load(str(md_path))
        tldr = post.get("tldr")
        if tldr and isinstance(tldr, str):
            return tldr.strip()
    except Exception:
        pass
    return None


def _tags_from_md(md_path: Path) -> list[str]:
    """从博客 MD 的 frontmatter 读取 tags。"""
    if not md_path.exists():
        return []
    try:
        import frontmatter as _fm
        post = _fm.load(str(md_path))
        tags = post.get("tags")
        if tags and isinstance(tags, list):
            return [str(t).strip() for t in tags if str(t).strip()]
    except Exception:
        pass
    return []


def _select_tags_for_card(tags: list[str], max_tags: int = 2) -> list[str]:
    """为列表行选择最多 max_tags 个极短标签：优先短标签、中文标签。"""
    if not tags:
        return []
    # 按长度排序，优先短标签；中文标签（含中文字符）优先
    def tag_score(t: str) -> tuple:
        has_chinese = bool(re.search(r"[\u4e00-\u9fff]", t))
        return (not has_chinese, len(t))
    sorted_tags = sorted(tags, key=tag_score)
    return sorted_tags[:max_tags]


def _select_tags_for_featured(tags: list[str], max_tags: int = 3) -> list[str]:
    """为焦点卡选择最多 max_tags 个标签。"""
    if not tags:
        return []
    def tag_score(t: str) -> tuple:
        has_chinese = bool(re.search(r"[\u4e00-\u9fff]", t))
        return (not has_chinese, len(t))
    sorted_tags = sorted(tags, key=tag_score)
    return sorted_tags[:max_tags]


def _doc_href(rel_md: str) -> str:
    """
    将 .md 相对路径转为 MkDocs 目录式 URL，确保 GitHub Pages 零 404。
    示例：
      venues/ARXIV-2026.md      -> venues/ARXIV-2026/
      papers/2026/ARXIV/xxx.md  -> papers/2026/ARXIV/xxx/
      sites/index.md            -> sites/
    """
    if not rel_md:
        return ""
    parts = urlsplit(str(rel_md).replace("\\", "/"))
    if parts.scheme or parts.netloc or not parts.path:
        return rel_md
    path = parts.path
    if path.endswith(".md"):
        path = path[:-3]
        if path == "index" or path.endswith("/index"):
            path = path[:-5]
        path = path.rstrip("/") + "/" if path else "./"
    return urlunsplit(("", "", quote(path, safe="/%:@"), parts.query, parts.fragment))


def _venue_display_short(venue: str) -> str:
    """获取 Venue 的短显示名（用于左列徽章）。"""
    short_names = {
        "CVPR": "CVPR",
        "ECCV": "ECCV",
        "ICCV": "ICCV",
        "NEURIPS": "NeurIPS",
        "ICLR": "ICLR",
        "AAAI": "AAAI",
        "TPAMI": "TPAMI",
        "TIP": "TIP",
        "IJCV": "IJCV",
        "ARXIV": "arXiv",
        "ARXIV (CORNELL UNIVERSITY)": "arXiv",
    }
    return short_names.get(venue.upper(), venue)


def _format_short_date(date_str: str) -> str:
    """将 YYYY-MM-DD 格式化为 MM-DD。"""
    if not date_str or len(date_str) < 10:
        return date_str
    return date_str[5:]  # MM-DD


def _find_thumbnail(assets_dir: Path, uid: str) -> str | None:
    """查找论文的第一张图片作为缩略图。"""
    fig1 = assets_dir / uid / "fig_1.webp"
    if fig1.exists():
        return f"assets/{uid}/fig_1.webp"
    return None


def build_index(config: AppConfig, repo: PaperRepository) -> str:
    """Render the Phase 17 split hero, tag sphere and searchable reading stream."""
    from .homepage import render_index
    return render_index(config, repo)


def _topic_slug(name: str) -> str:
    """方向名 -> 文件 slug：小写、非字母数字换连字符、压缩重复。"""
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", (name or "").lower()).strip("-")
    return slug or "topic"


def build_venue_tables(config: AppConfig, repo: PaperRepository) -> dict[str, str]:
    papers = repo.get_all_papers()
    year = today_date().year
    tables: dict[str, str] = {}
    from .homepage import _venue_key
    all_rows = list(ALL_VENUES) + ["ARXIV"] + sorted(
        {_venue_key(p.venue) for p in papers} - set(ALL_VENUES) - {"ARXIV"}
    )
    for v in all_rows:
        display = VENUE_DISPLAY_NAMES.get(v, v)
        subset = [p for p in papers if _venue_key(p.venue) == v]
        subset.sort(key=lambda p: (p.pub_date or p.fetch_date), reverse=True)
        lines = [
            f"# {display} {year} 年度总表",
            "",
            f"共收录 **{len(subset)}** 篇论文。",
            "",
        ]
        if not subset:
            lines += [
                f"!!! info \"{year} 年暂无收录\"",
                f"    本 Venue 在 {year} 年暂无收录论文。",
                "    当前论文多为 arXiv 预印本，可到首页「各顶会/顶刊收录数量」的",
                "    「其它来源」查看；后续按 Venue 归类后会自动出现在这里。",
                "",
            ]
            tables[v] = "\n".join(lines) + "\n"
            continue
        lines += [
            "| 日期 | 标题 | Tier | Code | 状态 | TL;DR |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for p in subset:
            blog_rel = getattr(p, "md_blog_path", "")
            title = (p.title or p.paper_uid).replace("|", "\\|")
            title_cell = title
            if blog_rel:
                blog_file = config.paper_repo_path / "docs" / blog_rel
                if blog_file.exists():
                    title_cell = f"[{title}](../{str(blog_rel).replace(chr(92), '/')})"
            if title_cell == title:
                if p.paper_url:
                    title_cell = f"[{title}]({p.paper_url})"
                elif getattr(p, "arxiv_id", ""):
                    title_cell = f"[{title}](https://arxiv.org/abs/{p.arxiv_id})"
            code = f"[💻]({p.code_url})" if p.code_url else "—"
            access = getattr(p, "access_type", "open")
            if access == "paywall_blocked" and p.status not in ("PUBLISHED", "CLEANED"):
                status_cell = "🔒 需登录/待补传"
            else:
                status_cell = "—"
            lines.append(
                f"| {p.pub_date or p.fetch_date} | {title_cell} | {p.tier} | {code} | {status_cell} | {_tldr_of(p)} |"
            )
        tables[v] = "\n".join(lines) + "\n"
    return tables


def build_sota_matrix(config: AppConfig, repo: PaperRepository) -> str:
    """Phase 18: cleaned domain views with an accessible comparison dialog."""
    from .matrix_renderer import render_sota_matrix
    return render_sota_matrix(config, repo)


def build_open_source(config: AppConfig, repo: PaperRepository) -> str:
    """Phase 18: distinguish repositories, model hubs and project/Demo pages."""
    from .matrix_renderer import render_open_source
    return render_open_source(config, repo)


def build_weeklies(config: AppConfig, repo: PaperRepository) -> dict[str, str]:
    """按 ISO 周归档已发布 S/A 论文。"""
    weeklies: dict[str, list] = {}
    for p in repo.get_all_papers():
        if p.tier not in ("S", "A"):
            continue
        d_str = p.pub_date or p.fetch_date
        if not d_str:
            continue
        try:
            d = date.fromisoformat(d_str)
        except ValueError:
            continue
        iso = d.isocalendar()
        week_key = f"{iso.year}-W{iso.week:02d}"
        weeklies.setdefault(week_key, []).append(p)

    result: dict[str, str] = {}
    for week_key, papers in sorted(weeklies.items()):
        keywords = Counter()
        for p in papers:
            try:
                tags = json.loads(p.matched_tags_json or "[]")
            except json.JSONDecodeError:
                tags = []
            keywords.update(tags)
        top = keywords.most_common(10)

        lines = [
            f"# 趋势周报 {week_key}",
            "",
            f"本周收录 S/A 级论文 **{len(papers)}** 篇。",
            "",
            "## 论文列表",
            "",
        ]
        for p in papers:
            title = (p.title or p.paper_uid).replace("|", "\\|")
            link = title
            blog_rel = getattr(p, "md_blog_path", "")
            if blog_rel and (config.paper_repo_path / "docs" / blog_rel).exists():
                link = f"[{title}](../{str(blog_rel).replace(chr(92), '/')})"
            elif p.paper_url:
                link = f"[{title}]({p.paper_url})"
            elif getattr(p, "arxiv_id", ""):
                link = f"[{title}](https://arxiv.org/abs/{p.arxiv_id})"
            lines.append(f"- **[{p.venue} {p.pub_year}] {p.tier}** — {link}")
        lines += ["", "## 高频关键词 Top 10", ""]
        if top:
            for kw, cnt in top:
                lines.append(f"- {kw}: {cnt}")
        else:
            lines.append("_暂无关键词统计_")
        result[week_key] = "\n".join(lines) + "\n"
    return result


def build_topic_pages(config: AppConfig, repo: PaperRepository) -> dict[str, str]:
    """Phase 10：按 topic_tags_json 生成方向专题页（优先年 / 兜底年分区）。"""
    papers = repo.get_all_papers()
    grouped: dict[str, list] = {}
    for paper in papers:
        try:
            tags = json.loads(getattr(paper, "topic_tags_json", "[]") or "[]")
        except json.JSONDecodeError:
            tags = []
        for tag in tags:
            if tag:
                grouped.setdefault(tag, []).append(paper)

    primary_year = config.primary_year
    fallback_year = config.fallback_year
    pages: dict[str, str] = {}
    for tag, items in grouped.items():
        primary = [p for p in items if p.pub_year == primary_year]
        fallback = [p for p in items if p.pub_year == fallback_year]
        code_count = sum(1 for p in items if p.code_url)
        lines = [
            f"# 研究方向：{tag}",
            "",
            f"!!! info \"方向统计\"",
            f"    - {primary_year} 收录：**{len(primary)}** 篇",
            f"    - {fallback_year} 兜底：**{len(fallback)}** 篇",
            f"    - 带开源代码：**{code_count}** 篇",
            "",
        ]
        for heading, subset in (
            (f"## 🔥 {primary_year} 最新前沿", primary),
            (f"## 📌 {fallback_year} 精选兜底", fallback),
        ):
            lines += [heading, ""]
            if not subset:
                lines += ["_暂无_", ""]
                continue
            lines += [
                "| 日期 | 标题 | Venue | Tier | Code | TL;DR |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
            for p in sorted(subset, key=lambda x: x.pub_date or "", reverse=True):
                title = p.title
                blog_rel = getattr(p, "md_blog_path", "")
                if p.tier in ("S", "A") and blog_rel:
                    title = f"[{p.title}](../{str(blog_rel).replace(chr(92), '/')})"
                elif p.paper_url:
                    title = f"[{p.title}]({p.paper_url})"
                code = f"[💻]({p.code_url})" if p.code_url else "—"
                lines.append(
                    f"| {p.pub_date or p.fetch_date} | {title} | {p.venue} | {p.tier} | {code} | {_tldr_of(p)} |"
                )
            lines.append("")
        pages[_topic_slug(tag)] = "\n".join(lines) + "\n"
    return pages


def _write_navigation_indexes(docs: Path, topics: dict[str, str], weeklies: dict[str, str]) -> int:
    """Generate weekly year indexes. Flat topic pages already build to directory URLs."""
    count = 0
    years = sorted({key[:4] for key in weeklies if key[:4].isdigit()}, reverse=True)
    for year in years:
        keys = sorted((key for key in weeklies if key.startswith(year + "-")), reverse=True)
        lines = [f"# {year} 趋势周报", ""]
        lines.extend(f"- [{key}](../{key}.md)" for key in keys)
        _write(docs / "weekly" / year / "index.md", "\n".join(lines) + "\n")
        count += 1
    return count


def _navigation_entries(docs: Path) -> dict[str, list[tuple[str, str]]]:
    """收集实际存在的 topics/weekly 页面，避免向 nav 写入断链。"""
    entries: dict[str, list[tuple[str, str]]] = {"研究方向": [], "趋势周报": []}
    topics = docs / "topics"
    topic_dirs = {p.name for p in topics.iterdir() if p.is_dir() and (p / "index.md").is_file()} if topics.exists() else set()
    entries["研究方向"] = [(name, f"topics/{name}/index.md") for name in sorted(topic_dirs)]
    if topics.exists():
        entries["研究方向"].extend(
            (p.stem, f"topics/{p.name}")
            for p in sorted(topics.glob("*.md"))
            if p.stem not in topic_dirs and p.name != "index.md"
        )
    weekly = docs / "weekly"
    weekly_dirs = {p.name for p in weekly.iterdir() if p.is_dir() and (p / "index.md").is_file()} if weekly.exists() else set()
    entries["趋势周报"] = [(year, f"weekly/{year}/index.md") for year in sorted(weekly_dirs, reverse=True)]
    if weekly.exists():
        entries["趋势周报"].extend(
            (p.stem, f"weekly/{p.name}")
            for p in sorted(weekly.glob("*.md"), reverse=True)
            if p.stem[:4] not in weekly_dirs
        )
    return entries


def _upsert_nav_section(lines: list[str], title: str, entries: list[tuple[str, str]]) -> bool:
    """纯文本幂等挂载一个 nav 小节，不经过 YAML round-trip。"""
    if not entries:
        return False
    try:
        nav_start = next(i for i, line in enumerate(lines) if line.strip() == "nav:")
    except StopIteration:
        return False
    nav_end = len(lines)
    for i in range(nav_start + 1, len(lines)):
        if lines[i] and not lines[i][0].isspace():
            nav_end = i
            break
    header = f"  - {title}:"
    section_start = next(
        (i for i in range(nav_start + 1, nav_end) if lines[i].rstrip() == header), None,
    )
    if section_start is None:
        block = [header] + [f"    - {name}: {path}" for name, path in entries]
        lines[nav_end:nav_end] = block
        return True
    section_end = nav_end
    for i in range(section_start + 1, nav_end):
        if lines[i].startswith("  - "):
            section_end = i
            break
    existing = "\n".join(lines[section_start:section_end])
    missing = [f"    - {name}: {path}" for name, path in entries if f": {path}" not in existing]
    if not missing:
        return False
    lines[section_end:section_end] = missing
    return True


def _update_mkdocs_navigation(config: AppConfig) -> bool:
    path = config.paper_repo_path / "mkdocs.yml"
    if not path.exists():
        return False
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines()
    changed = False
    for title, entries in _navigation_entries(config.paper_repo_path / "docs").items():
        changed = _upsert_nav_section(lines, title, entries) or changed
    if changed:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


def rebuild_all(config: AppConfig, repo: PaperRepository, dry_run: bool = False) -> dict:
    """重建全部汇总页并安全挂载导航。dry_run 时只统计不写盘。"""
    docs = config.paper_repo_path / "docs"
    year = today_date().year
    index = build_index(config, repo)
    venues = build_venue_tables(config, repo)
    sota = build_sota_matrix(config, repo)
    opensource = build_open_source(config, repo)
    weeklies = build_weeklies(config, repo)
    topics = build_topic_pages(config, repo)

    sites_info = None
    if not dry_run:
        try:
            from ..sites.blog_renderer import sync_sites_blog
            sites_info = sync_sites_blog(config, repo)
        except Exception as exc:
            logger.warning(f"[aggregator] 网站导航页同步跳过: {exc}")

    navigation_pages = len({key[:4] for key in weeklies if key[:4].isdigit()})
    count = (1 + len(venues) + 1 + 1 + len(weeklies) + len(topics)
             + (1 if sites_info else 0) + navigation_pages)
    if not dry_run:
        from .ai_notice import append_ai_notice
        from .homepage_assets import sync_homepage_assets
        sync_homepage_assets(config)
        _write(docs / "index.md", append_ai_notice(index))
        for v, content in venues.items():
            _write(docs / "venues" / f"{VENUE_DISPLAY_NAMES.get(v, v)}-{year}.md", append_ai_notice(content))
        _write(docs / "matrix" / f"sota-{year}.md", append_ai_notice(sota))
        _write(docs / "matrix" / f"open-source-{year}.md", append_ai_notice(opensource))
        for week_key, content in weeklies.items():
            _write(docs / "weekly" / f"{week_key}.md", append_ai_notice(content))
        for slug, content in topics.items():
            _write(docs / "topics" / f"{slug}.md", append_ai_notice(content))
        _write_navigation_indexes(docs, topics, weeklies)
        _update_mkdocs_navigation(config)
        logger.info(f"[aggregator] 重建 {count} 个汇总页并挂载导航")
    return {"pages": count, "dry_run": dry_run}
