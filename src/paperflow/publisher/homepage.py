"""Homepage markup and JSON data; animation lives in the bundled native script."""

from __future__ import annotations

import html
import json
from collections import Counter

from ..config import ALL_VENUES, VENUE_DISPLAY_NAMES
from ..utils.timeutil import today_date


def _escape(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _json_tags(value) -> list[str]:
    try:
        tags = json.loads(value or "[]")
    except (ValueError, TypeError):
        return []
    return list(dict.fromkeys(t.strip() for t in tags if isinstance(t, str) and t.strip())) if isinstance(tags, list) else []


def _short(text: str) -> str:
    aliases = {"SCIENTIFIC REPORTS": "Sci. Reports", "NATURE COMMUNICATIONS": "Nature Comm."}
    return aliases.get(text.upper(), text if len(text) <= 18 else text[:17] + "…")


def _venue_key(venue: str) -> str:
    key = (venue or "UNCATEGORIZED").upper()
    return "ARXIV" if key == "ARXIV (CORNELL UNIVERSITY)" else key


def render_index(config, repo) -> str:
    from .aggregator import (
        _doc_href, _extract_tldr_from_md, _find_thumbnail, _format_short_date,
        _select_tags_for_card, _select_tags_for_featured, _tags_from_md,
        _tldr_of, _topic_slug, _venue_display_short,
    )

    papers = repo.get_all_papers()
    year = today_date().year
    docs = config.paper_repo_path / "docs"
    published = []
    for p in papers:
        rel = getattr(p, "md_blog_path", "")
        if p.status in ("PUBLISHED", "CLEANED") and p.tier in ("S", "A") and rel and (docs / rel).is_file():
            tags = _tags_from_md(docs / rel) or _json_tags(p.topic_tags_json)
            published.append((p, rel, _extract_tldr_from_md(docs / rel) or _tldr_of(p), tags))
    published.sort(key=lambda item: (item[0].pub_date or item[0].fetch_date or "", item[0].paper_uid), reverse=True)
    # Focus cards favour available code, then recency. Every paper stays searchable in the stream.
    featured = sorted(published, key=lambda item: bool(item[0].code_url), reverse=True)[:2]
    topic_counts: Counter[str] = Counter()
    venue_counts: Counter[str] = Counter()
    for p in papers:
        topic_counts.update(_json_tags(p.topic_tags_json))
        paper_year = p.pub_year or (p.pub_date or p.fetch_date or str(year))[:4]
        if str(paper_year) == str(year):
            venue_counts[_venue_key(p.venue)] += 1
    venues = list(ALL_VENUES) + ["ARXIV"]
    others = sorted(
        {_venue_key(p.venue) for p in papers} - set(venues),
        key=lambda v: (-venue_counts[v], v),
    )
    full_names = {key: value.full_name for key, value in config.venues.all().items()}
    full_names["ARXIV"] = "arXiv 预印本"
    venue_data = []
    for venue in venues + [v for v in others if venue_counts[v]][:12]:
        display = VENUE_DISPLAY_NAMES.get(venue, venue)
        venue_data.append({
            "label": _short(_venue_display_short(display)),
            "full_name": full_names.get(venue, display),
            "count": venue_counts[venue], "href": _doc_href(f"venues/{display}-{year}.md"),
            "kind": "core" if venue in venues else "venue", "empty": venue_counts[venue] == 0,
        })
    topic_data = [{
        "label": _short(tag), "full_name": f"研究方向：{tag}", "count": count,
        "href": _doc_href(f"topics/{_topic_slug(tag)}.md"), "kind": "topic", "empty": False,
    } for tag, count in topic_counts.most_common()]
    keywords: Counter[str] = Counter()
    for _, _, _, tags in published:
        keywords.update(set(tags))
    # Rank by frequency, favour readable short Chinese/English labels on ties.
    short_tags = sorted(
        (t for t in keywords if t not in topic_counts and len(t) <= 18),
        key=lambda t: (-keywords[t], not any("\u4e00" <= c <= "\u9fff" for c in t), len(t), t),
    )[:18]
    topic_data += [{
        "label": tag, "full_name": tag, "count": keywords[tag], "href": "#pf-search",
        "kind": "tag", "empty": False,
    } for tag in short_tags]
    # A JSON script is raw text: escape '<' rather than HTML-escaping JSON quotes.
    payload = json.dumps({"venues": venue_data, "topics": topic_data}, ensure_ascii=False)
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    try:
        sites = repo.count_sites(is_public=1)["public"]
    except (AttributeError, KeyError):
        sites = 0
    updated = today_date().isoformat()
    lines = ["---", "hide: [navigation, toc]", "---", "", '<section class="pf-hero-split">',
             '<header class="pf-editorial-header">',
             f'<p class="pf-home-eyebrow">RESEARCH LIBRARY · {year}</p>',
             f'<h1 class="pf-editorial-header__title">PaperFlow {year}</h1>',
             '<p class="pf-editorial-header__tagline">顶会顶刊与核心方向前沿精读库</p>',
             '<div class="pf-meta-strip">']
    for count, label in [(len(published), "篇已发布精读"),
                         (sum(p.tier == "S" for p in papers), "篇 S 级精读"),
                         (sum(bool(p.code_url) for p in papers), "篇开源代码"), (sites, "个收录网站"),
                         (len(papers), "篇总收录")]:
        lines.append(f'<span class="pf-meta-strip__item"><strong>{count}</strong> {label}</span>')
    lines += [f'<span class="pf-home-updated">更新于 {updated}</span>', '</div>',
              '<nav class="pf-editorial-header__actions" aria-label="快捷入口">']
    for label, rel in [("📊 能力对照", f"matrix/sota-{year}.md"),
                       ("💻 开源精选", f"matrix/open-source-{year}.md"), ("🌐 网站导航", "sites/index.md")]:
        lines.append(f'<a class="pf-editorial-header__btn" href="{_escape(_doc_href(rel))}">{label}</a>')
    lines += ['</nav>', '<nav class="pf-home-topics" aria-label="研究方向">', '<span>研究方向</span>']
    for tag, count in topic_counts.most_common():
        href = _escape(_doc_href(f"topics/{_topic_slug(tag)}.md"))
        lines.append(f'<a href="{href}" class="pf-home-topic">{_escape(tag)} <span>· {count}</span></a>')
    if not topic_counts:
        lines.append('<span class="pf-home-updated">研究方向即将收录</span>')
    lines += ['</nav>', '</header>', '<div class="pf-sphere" aria-label="交互式收录导航">',
              '<div class="pf-sphere-modes" role="group" aria-label="标签球体模式">',
              '<button type="button" data-sphere-mode="venues" aria-pressed="true">🏛️ 期刊与会议</button>',
              '<button type="button" data-sphere-mode="topics" aria-pressed="false">🏷️ 方向与标签</button>',
              '</div>', '<div class="pf-sphere-stage">',
              # Material recreates inline scripts without type/id on instant navigation.
              # Template contents stay inert, preserving the JSON on every round trip.
              f'<template data-pf-sphere-data><script type="application/json" id="pf-sphere-data">{payload}</script></template>',
              '<div class="pf-sphere-cloud" role="group" aria-label="期刊与会议"></div>',
              '<noscript>请启用 JavaScript 使用球体；全部来源与方向也可从本页链接访问。</noscript>',
              '</div>', '<p class="pf-sphere-tooltip" role="status" aria-live="polite">拖动旋转 · 悬停查看 · 点击探索</p>',
              '</div>', '</section>', '', '<h2 class="pf-home-section-title">焦点精读</h2>', '<div class="pf-featured-grid">']
    for p, rel, tldr, tags in featured:
        link = _escape(_doc_href(rel))
        thumb = _find_thumbnail(docs / "assets", p.paper_uid)
        lines += ['<article class="pf-featured-card">']
        if thumb:
            lines.append(f'<img class="pf-featured-card__thumb" src="{_escape(thumb)}" alt="" loading="lazy">')
        lines += ['<div class="pf-featured-card__content"><div class="pf-featured-card__badges">',
                  f'<span class="pf-featured-card__badge pf-featured-card__badge--venue">{_escape(_venue_display_short(p.venue))}</span>',
                  f'<span class="pf-featured-card__badge pf-featured-card__badge--tier-{p.tier.lower()}">{p.tier} 级精读</span>',
                  f'<span class="pf-featured-card__badge pf-featured-card__badge--date">{_escape(p.pub_date or p.fetch_date)}</span>']
        if p.code_url:
            lines.append('<span class="pf-featured-card__badge pf-featured-card__badge--code">💻 代码</span>')
        lines += ['</div>', f'<h2 class="pf-featured-card__title"><a href="{link}">{_escape(p.title)}</a></h2>',
                  f'<p class="pf-featured-card__tldr">{_escape(tldr)}</p>',
                  '<div class="pf-featured-card__footer"><div class="pf-featured-card__tags">']
        lines += [f'<span class="pf-featured-card__tag">{_escape(t)}</span>' for t in _select_tags_for_featured(tags)]
        lines += ['</div>', f'<a class="pf-featured-card__read" href="{link}">阅读精读 →</a>', '</div></div></article>']
    if not featured:
        lines.append('<p class="pf-home-empty">精读正在积累，下一篇发现从这里开始。</p>')
    lines += ['</div>', '', '<section class="pf-paper-list" id="pf-reading-stream" aria-labelledby="latest-papers-heading">',
              '<div class="pf-paper-list__toolbar"><h2 id="latest-papers-heading" class="pf-paper-list__title">最新精读</h2>',
              '<div class="pf-paper-list__search-wrapper"><input type="search" class="pf-paper-list__search" id="pf-search" placeholder="搜索标题、标签、Venue、TL;DR…" aria-label="搜索精读论文"></div>',
              '<div class="pf-paper-list__filter-group">']
    for key, name in [("all", "全部"), ("tier-s", "S 级"), ("has-code", "有代码")]:
        active = key == "all"
        lines.append(f'<button type="button" class="pf-paper-list__filter-btn{" active" if active else ""}" data-filter="{key}" aria-pressed="{str(active).lower()}">{name}</button>')
    lines += ['</div></div>', '<div class="pf-paper-list__rows" id="pf-paper-rows">']
    for p, rel, tldr, tags in published:
        search_text = " ".join([p.title, p.venue, tldr, *tags])
        lines += [f'<div class="pf-paper-row" data-tier="{_escape(p.tier)}" data-code="{"yes" if p.code_url else "no"}" data-search="{_escape(search_text)}">',
                  '<div class="pf-paper-row__left">',
                  f'<span class="pf-paper-row__date">{_escape(_format_short_date(p.pub_date or p.fetch_date))}</span>',
                  f'<span class="pf-paper-row__venue">{_escape(_venue_display_short(p.venue))}</span></div>',
                  '<div class="pf-paper-row__middle">',
                  f'<h3 class="pf-paper-row__title"><a href="{_escape(_doc_href(rel))}">{_escape(p.title)}</a></h3>',
                  f'<p class="pf-paper-row__tldr" title="{_escape(tldr)}">{_escape(tldr)}</p></div>',
                  '<div class="pf-paper-row__right"><div class="pf-paper-row__tags">']
        lines += [f'<span class="pf-paper-row__tag">{_escape(_short(t))}</span>' for t in _select_tags_for_card(tags)]
        lines.append('</div>')
        if p.code_url:
            lines.append(f'<a class="pf-paper-row__code" href="{_escape(p.code_url)}" target="_blank" rel="noopener noreferrer" aria-label="开源代码">💻</a>')
        lines.append('</div></div>')
    lines += ['</div>', f'<p class="pf-list-empty" role="status" hidden>没有匹配的精读，请尝试其他关键词。</p>',
              '<nav class="pf-pager" id="pf-pager" aria-label="精读分页">',
              '<button type="button" class="pf-pager__btn" data-page="prev" aria-label="上一页">←</button>',
              '<span class="pf-pager__pages"></span>',
              '<button type="button" class="pf-pager__btn" data-page="next" aria-label="下一页">→</button>',
              f'<span class="pf-pager__info" role="status" aria-live="polite">共 {len(published)} 篇</span>',
              '</nav></section>', '',
              f'??? abstract "📋 以列表查看全部来源明细（共 {len(venues + others)} 个来源）"', '',
              '    | 来源 | ' + str(year) + ' 年收录 |', '    | :--- | ---: |']
    for venue in venues + others:
        display = VENUE_DISPLAY_NAMES.get(venue, venue)
        href = _escape(_doc_href(f"venues/{display}-{year}.md"))
        # Keep the table inside the Markdown details block; HTML anchors use directory URLs.
        label = _escape(display).replace("|", "&#124;")
        lines.append(f'    | <a href="{href}">{label}</a> | {venue_counts[venue]} |')
    return "\n".join(lines) + "\n"
