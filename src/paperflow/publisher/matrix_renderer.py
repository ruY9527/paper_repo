"""HTML-only knowledge matrix views; interaction lives in matrix_ui.js."""

from __future__ import annotations

import html
from collections import Counter

from .matrix_formatter import (
    DOMAINS, _innovation_values, classify_domain, clean_innovation_tags,
    clean_metric_field, identify_project_link, plain_text, safe_web_url,
)
from ..utils.timeutil import today_date

_FIELDS = [("task", "研究任务"), ("backbone", "方法骨架"), ("datasets", "数据集/场景"),
           ("sota_summary", "核心结论"), ("innovation_tags", "创新点")]


def _esc(value) -> str:
    return html.escape(str(value), quote=True)


def _link(href: str, text: str, *, css="", external=False) -> str:
    label = _esc(plain_text(text))
    if not href:
        return f'<span class="{css}">{label}</span>'
    target = ' target="_blank" rel="noopener noreferrer"' if external else ""
    return f'<a class="{css}" href="{_esc(href)}"{target}>{label}</a>'


def _paper_links(config, paper) -> tuple[str, str]:
    """HTML resolves from matrix/<page>/, one directory deeper than the MD file."""
    from .aggregator import _doc_href
    if not paper:
        return "", ""
    docs = (config.paper_repo_path / "docs").resolve()
    rel = str(getattr(paper, "md_blog_path", "") or "").replace("\\", "/")
    if rel:
        path = (docs / rel).resolve()
        if path.is_relative_to(docs) and path.suffix == ".md" and path.is_file():
            note = _doc_href("../../" + str(path.relative_to(docs)).replace("\\", "/"))
            return note, note
    source = safe_web_url(getattr(paper, "paper_url", ""))
    return source, ""


def _header(year, title, description, stats):
    return [
        '---', 'hide: [navigation, toc]', '---', '',
        '<header class="pf-matrix-header">', '<p class="pf-matrix-eyebrow">PAPERFLOW / KNOWLEDGE MATRIX</p>',
        f'<h1>{year} {_esc(title)}</h1>', f'<p class="pf-matrix-intro">{_esc(description)}</p>',
        '<div class="pf-matrix-stats">' + ''.join(
            f'<span><strong>{count}</strong> {_esc(label)}</span>' for count, label in stats) + '</div>', '</header>',
    ]


def _toolbar(kind, filters, total):
    search_id = "pf-matrix-search" if kind == "sota" else "pf-repo-search"
    label = "搜索标题、任务、方法、数据集、结论、创新点" if kind == "sota" else "搜索标题、仓库名、项目简介"
    lines = ['<div class="pf-matrix-toolbar">',
             f'<label class="pf-matrix-search" for="{search_id}"><span aria-hidden="true">⌕</span>',
             f'<span class="pf-visually-hidden">{label}</span><input class="pf-search" type="search" id="{search_id}" placeholder="{label}" autocomplete="off"></label>',
             '<div class="pf-matrix-filters" role="group" aria-label="筛选条目">',
             f'<button type="button" data-matrix-filter="all" aria-pressed="true">全部 <span>{total}</span></button>']
    for key, name, count in filters:
        lines.append(f'<button type="button" data-matrix-filter="{key}" aria-pressed="false">{_esc(name)} <span>{count}</span></button>')
    lines.append('</div>')
    if kind == "sota":
        lines += ['<div class="pf-matrix-views" role="group" aria-label="视图切换">',
                  '<button type="button" data-matrix-view="cards" aria-pressed="true">🃏 卡片视图</button>',
                  '<button type="button" data-matrix-view="table" aria-pressed="false">📋 紧凑对照表</button>', '</div>']
    lines += ['</div>', f'<p class="pf-matrix-result" data-matrix-result role="status" aria-live="polite">显示 {total} 条，共 {total} 条</p>']
    return lines


def _compare_checkbox(key, title):
    return (f'<label class="pf-matrix-select"><input type="checkbox" data-compare-key="{_esc(key)}" '
            f'aria-label="对比：{_esc(title)}"><span>+ 对比</span></label>')


def _metadata(paper, year):
    from .aggregator import _venue_display_short
    venue = plain_text(_venue_display_short(paper.venue)) if paper else "来源待补充"
    pub_year = getattr(paper, "pub_year", None) or year
    date = getattr(paper, "pub_date", None) or getattr(paper, "fetch_date", "") or ""
    return _esc(f"{venue} · {pub_year}" + (f" · {date}" if date else ""))


def render_sota_matrix(config, repo) -> str:
    papers = {p.paper_uid: p for p in repo.get_all_papers()}
    year = today_date().year
    entries = []
    for metric in repo.get_all_metrics():
        paper = papers.get(metric["paper_uid"])
        title = plain_text(paper.title if paper else metric["paper_uid"])
        href, note = _paper_links(config, paper)
        domain, domain_label = classify_domain(paper, metric)
        fields = {key: clean_metric_field(metric.get(key), max_chars=180 if key == "sota_summary" else 160)
                  for key, _ in _FIELDS}
        tags, remaining = clean_innovation_tags(metric.get("innovation_tags"))
        code = identify_project_link(getattr(paper, "code_url", ""))
        fields["innovation_tags"]["full_text"] = " · ".join(_innovation_values(metric.get("innovation_tags"))) or "未提供"
        entries.append(dict(key=metric["paper_uid"], title=title, href=href, note=note, paper=paper,
                            domain=domain, domain_label=domain_label, fields=fields, tags=tags,
                            remaining=remaining, code=code))
    entries.sort(key=lambda e: (not bool(e["note"]), e["domain"], e["title"].casefold()))
    counts = Counter(e["domain"] for e in entries)
    lines = _header(year, "跨论文能力对照", "从研究问题到量化结论，按领域筛选，选取 2–4 篇并排对照。关键指标请结合论文原文核对。",
                    [(len(entries), "篇对照"), (len(counts), "个领域"),
                     (sum(e["code"]["kind"] in ("github", "gitlab") for e in entries), "篇开源")])
    lines += [f'<nav class="pf-matrix-related" aria-label="知识矩阵页面"><a href="../open-source-{year}/">开源项目库 →</a></nav>',
              '<section class="pf-knowledge" data-matrix-page="sota">']
    lines += _toolbar("sota", [(d, label, counts[d]) for d, label in DOMAINS.items() if counts[d]], len(entries))
    lines += ['<div class="pf-matrix-cards" data-matrix-cards>']
    for entry in entries:
        e = entry
        fields = e["fields"]
        search = " ".join([e["title"], e["domain_label"], *(f["full_text"] for f in fields.values())])
        lines += [f'<article class="pf-matrix-card pf-sota-card" data-paper-key="{_esc(e["key"])}" data-domain="{e["domain"]}" data-search="{_esc(search)}">',
                  '<div class="pf-matrix-card__top"><div class="pf-matrix-meta">',
                  f'<span class="pf-domain-badge">{_esc(e["domain_label"])}</span><span>{_metadata(e["paper"], year)}</span>']
        if e["code"]["url"]:
            lines.append(_link(e["code"]["url"], "💻 " + e["code"]["label"], css="pf-matrix-code", external=True))
        lines += ['</div>', _compare_checkbox(e["key"], e["title"]), '</div>',
                  '<h2 class="pf-matrix-card__title" data-compare-title>' + _link(e["href"], e["title"]) + '</h2>',
                  '<div class="pf-matrix-takeaway"><span class="pf-field-label">核心结论</span>',
                  f'<p>{_esc(fields["sota_summary"]["summary"])}</p></div>', '<div class="pf-matrix-grid3">']
        for key, label in _FIELDS[:3]:
            field = fields[key]
            lines += [f'<section class="pf-matrix-micro"><h3 class="pf-field-label">{label}</h3>',
                      f'<p class="pf-field-value">{_esc(field["summary"])}</p></section>']
        lines += ['</div>', '<footer class="pf-matrix-tail"><div class="pf-matrix-tags" aria-label="创新点">']
        lines += [f'<span class="pf-matrix-tag">{_esc(tag)}</span>' for tag in e["tags"]]
        if e["remaining"]:
            lines.append(f'<span class="pf-matrix-tag pf-matrix-tag--more" title="展开完整指标查看全部创新点">+{e["remaining"]}</span>')
        if not e["tags"]:
            lines.append('<span class="pf-matrix-muted">创新点待补充</span>')
        lines.append('</div>')
        if e["href"]:
            lines.append(_link(e["href"], "阅读精读 →" if e["note"] else "阅读原文 ↗", css="pf-matrix-read", external=not bool(e["note"])))
        lines += ['</footer>', '<details class="pf-matrix-details"><summary>展开完整指标</summary><dl>']
        for key, label in _FIELDS:
            lines.append(f'<div><dt>{label}</dt><dd data-compare-field="{key}">{_esc(fields[key]["full_text"])}</dd></div>')
        lines.append('<div><dt>开源代码 / 项目</dt><dd data-compare-field="code">' +
                     (_link(e["code"]["url"], e["code"]["label"] + " · " + e["code"]["name"], external=True) if e["code"]["url"] else "暂未提供链接") + '</dd></div>')
        lines += ['</dl></details>', '</article>']
    lines += ['</div>', '<div class="pf-matrix-table-wrap" data-matrix-table hidden>',
              '<table class="pf-matrix-table"><thead><tr><th scope="col">论文</th><th scope="col">领域</th><th scope="col">方法骨架</th><th scope="col">数据集 / 场景</th><th scope="col">核心结论</th></tr></thead><tbody>']
    for e in entries:
        lines += [f'<tr data-matrix-row data-paper-key="{_esc(e["key"])}" data-domain="{e["domain"]}">',
                  '<td>' + _link(e["href"], e["title"]) + _compare_checkbox(e["key"], e["title"]) + '</td>',
                  f'<td>{_esc(e["domain_label"])}</td>']
        lines += [f'<td>{_esc(e["fields"][key]["summary"])}</td>' for key in ("backbone", "datasets", "sota_summary")]
        lines.append('</tr>')
    empty_text = "没有匹配的条目。请调整搜索词或筛选条件。" if entries else "暂无指标数据。分析结果写入后将自动显示在这里。"
    lines += ['</tbody></table></div>', '<p class="pf-matrix-empty" data-matrix-empty' + (' hidden' if entries else '') + '>' + empty_text + '</p>',
              '<aside class="pf-compare-bar" data-compare-bar hidden aria-label="论文对比操作">',
              '<span data-compare-count role="status" aria-live="polite"></span>',
              '<button type="button" data-compare-start disabled>开始并排对比</button>',
              '<button type="button" data-compare-clear>清空</button></aside>',
              '<p class="pf-visually-hidden" data-compare-notice role="status" aria-live="polite"></p>',
              '<dialog class="pf-compare-dialog" aria-labelledby="pf-compare-title">',
              '<header><div><p class="pf-matrix-eyebrow">SIDE BY SIDE</p><h2 id="pf-compare-title">并排横向对比</h2></div>',
              '<button type="button" data-compare-close aria-label="关闭对比弹窗">关闭 ×</button></header>',
              '<div class="pf-compare-scroll" tabindex="0" aria-label="横向滚动比较表"><table data-compare-table></table></div></dialog>', '</section>']
    return "\n".join(lines) + "\n"


def render_open_source(config, repo) -> str:
    from .aggregator import _extract_tldr_from_md
    year = today_date().year
    metrics = {m["paper_uid"]: m for m in repo.get_all_metrics()}
    entries = []
    for paper in repo.get_all_papers():
        project = identify_project_link(paper.code_url or getattr(paper, "project_url", ""))
        if not project["url"]:
            project = identify_project_link(getattr(paper, "project_url", ""))
        if not project["url"]:
            continue
        href, note = _paper_links(config, paper)
        tldr = None
        if note:
            path = config.paper_repo_path / "docs" / str(paper.md_blog_path).replace("\\", "/")
            tldr = _extract_tldr_from_md(path)
        tldr = tldr or metrics.get(paper.paper_uid, {}).get("tldr") or paper.abstract
        if not tldr or tldr == "—":
            tldr = "项目简介待补充，可通过项目链接了解详情。"
        entries.append(dict(paper=paper, project=project, href=href or project["url"], note=note,
                            title=plain_text(paper.title or paper.paper_uid), tldr=plain_text(tldr)))
    entries.sort(key=lambda e: (-(e["paper"].code_stars or 0), e["title"].casefold()))
    counts = Counter(e["project"]["kind"] for e in entries)
    filters = [("repos", "💻 GitHub / GitLab", counts["github"] + counts["gitlab"]),
               ("huggingface", "🤗 HuggingFace", counts["huggingface"]),
               ("project", "🌐 项目主页与 Demo", counts["project"]),
               ("notes", "有站内精读", sum(bool(e["note"]) for e in entries))]
    lines = _header(year, "开源代码精选库", "代码、模型与项目演示分开标注。找到可复用的实现，也读懂它解决的问题。",
                    [(len(entries), "个项目"), (counts["github"] + counts["gitlab"], "个代码仓库"),
                     (sum(bool(e["note"]) for e in entries), "篇站内精读")])
    lines += [f'<nav class="pf-matrix-related" aria-label="知识矩阵页面"><a href="../sota-{year}/">跨论文能力对照 →</a></nav>',
              '<section class="pf-knowledge" data-matrix-page="repos">', *_toolbar("repos", filters, len(entries)), '<div class="pf-repo-grid">']
    for e in entries:
        p, project = e["paper"], e["project"]
        search = " ".join([e["title"], project["name"], project["label"], e["tldr"]])
        lines += [f'<article class="pf-repo-card" data-project-kind="{project["kind"]}" data-has-note="{str(bool(e["note"])).lower()}" data-search="{_esc(search)}">',
                  f'<div class="pf-repo-meta"><span class="pf-domain-badge">{_esc(project["label"])}</span><span>{_metadata(p, year)}</span>']
        if p.code_stars and p.code_stars > 0 and project["kind"] in ("github", "gitlab"):
            lines.append(f'<span class="pf-repo-stars" aria-label="{p.code_stars} 个 Star">★ {p.code_stars:,}</span>')
        lines += ['</div>', f'<p class="pf-repo-name">{_esc(project["name"])}</p>',
                  '<h2>' + _link(e["href"], e["title"]) + '</h2>',
                  f'<p class="pf-repo-tldr" title="{_esc(e["tldr"])}">{_esc(e["tldr"])}</p>', '<footer>']
        if project["clone"]:
            lines.append(f'<button type="button" class="pf-clone-copy" data-clone="{_esc(project["clone"])}">📋 复制 git clone</button>')
        lines.append(_link(project["url"], "直达仓库 ↗" if project["clone"] else ("访问 HuggingFace ↗" if project["kind"] == "huggingface" else "访问项目 / Demo ↗"), external=True))
        if e["note"]:
            lines.append(_link(e["note"], "精读笔记 →"))
        lines += ['</footer>', '</article>']
    lines += ['</div>', '<p class="pf-matrix-empty" data-matrix-empty' + (' hidden' if entries else '') + '>没有匹配的项目。请调整搜索词或筛选条件。</p>', '</section>']
    return "\n".join(lines) + "\n"
