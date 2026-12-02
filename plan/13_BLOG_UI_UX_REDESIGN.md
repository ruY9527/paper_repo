# Phase 16：在线静态博客（`paper_repo`）视觉与布局全面重构

> **背景与目标**：当前部署在 GitHub Pages 的 MkDocs-Material 站点处于“零样式定制”状态，存在版心过窄、首页被 17 个超长名字的杂牌期刊撑爆、高价值论文被 6 列大表格挤成字墙、详情页紫色悬浮按钮遮挡导航、`math_fix.py` 误把中文加粗行包进 `$$` 公式块、以及每页底部突兀大蓝框声明等严重视觉问题。
>
> 本阶段（Phase 16）在不更换 MkDocs-Material 框架、100% 保持 `mkdocs build --strict` 零警告通过的前提下，通过 **专属设计系统 CSS + 页面模板重构 + 导航精简 + 排版 Bug 修复**，将博客升级为**现代、克制、宽屏舒适的高级学术情报站**。

---

## 1. 视觉设计系统（`paper_repo/docs/stylesheets/extra.css`）

新建 `paper_repo/docs/stylesheets/extra.css`（并在 `src/paperflow/publisher/` 中内置其生成/同步逻辑，确保重建或初始化博客时自动写入），定义以下设计规范：

### 1.1 全局版心与配色变量（亮/暗双主题深度适配）
- **宽屏舒适版心**：
  ```css
  .md-grid { max-width: 78rem; }  /* 从默认 61rem 扩大至 1248px，彻底消除表格与双列卡片挤压 */
  ```
- **高级克制配色（告别素颜默认蓝紫）**：
  - 亮色模式 `[data-md-color-scheme="default"]`：
    - 页面背景 `#f8fafc`，卡片底色 `#ffffff`，柔和边框 `1px solid #e2e8f0`
    - 主强调色 `#4f46e5`（靛青），辅色 `#0ea5e9`（天青），深色正文 `#0f172a`，次级灰 `#64748b`
  - 暗色模式 `[data-md-color-scheme="slate"]`：
    - 页面背景 `#0b1120`，卡片底色 `#111827`，微妙边框 `1px solid rgba(148,163,184,.16)`
    - 主强调色 `#818cf8`，正文 `#f1f5f9`，次级灰 `#94a3b8`
- **精致中英文字体与行高**：
  - `body`: `Inter, "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif`
  - 正文 `line-height: 1.78`，段间距舒展，代码块圆角 `10px`。

### 1.2 核心 UI 组件类（供 `aggregator.py` / `blog_articles.py` / `blog_renderer.py` 统一使用）
1. **`.pf-editorial-header`**：极简杂志式首屏页头（无大面积彩色渐变背景，总高 `~120px`，左侧主标题 + 一句话定位 + 内联微数据胶囊条 `.pf-meta-strip`，右侧 3 个描边快捷按钮）。
2. **`.pf-featured-grid` / `.pf-featured-card`**：顶部焦点精读双列大卡（仅 2 张，清晰标题 + 中文 TL;DR + 徽章 + 可选架构图缩略图，hover 微妙上浮与柔和阴影）。
3. **`.pf-paper-list` / `.pf-paper-row`**：杂志式高密度单列精读列表（左列固定宽日期+Venue 徽章、中列标题+单行中文 TL;DR、右列最多 2 个极短标签+开源图标，柔和底线分隔 + 悬停高亮，移动端自动折行）。
4. **`.pf-filter-bar` & `.pf-pager`**：极简融合式搜索框 + 胶囊筛选按钮（`全部` / `S 级` / `有代码`）+ 现代圆角分页按钮。
5. **`.pf-bento-explore` & `.pf-venue-radar`**：底部 40/60 双栏 Bento 探索区（左栏研究方向列表，右栏 3×3 紧凑顶会雷达网格，0 收录项 `.is-empty` 自动淡灰弱化）。
6. **`.pf-article-hero`**：论文详情页顶部元信息头卡（替代丑陋的悬浮紫色 `.pf-back-home`）。
7. **`.pf-sota-card`**：跨论文能力对照页卡片样式，带清晰的字段标签（`.pf-field-label`）与柔和分隔线。
8. **`.pf-ai-footer`**：低调克制的页脚细灰免责条（替代每页底部一大坨显眼的蓝色 `!!! note` 框）。

---

## 2. `paper_repo/mkdocs.yml` 配置升级

更新 `paper_repo/mkdocs.yml`（同时同步更新 `cli.py` / `init` 模板，确保新旧仓库一致）：
1. 挂载 `extra_css: [stylesheets/extra.css]`。
2. 调整 `theme.palette`：亮色顶栏用深岩灰/白色克制风格（`primary: custom` 或 `slate` + CSS 定制顶栏渐变），暗色模式协调过渡。
3. 开启以下 `theme.features` 提升现代感与丝滑体验：
   - `navigation.tabs`
   - `navigation.tabs.sticky`（顶部导航吸顶）
   - `navigation.instant`（无刷新 SPA 级秒切）
   - `navigation.path`（详情页顶部优雅面包屑）
   - `navigation.top`
   - `toc.follow`
   - `search.suggest` / `search.highlight` / `content.code.copy`
4. **确保 `nav:` 精简整洁**（顶部最多 5 个一级 Tab）：
   - `首页: index.md`
   - `顶会总表`（9 大顶会/顶刊 + `arXiv 预印本`）
   - `研究方向`（由 `aggregator.py` 动态挂载）
   - `知识矩阵`（`跨论文能力对照` + `开源代码精选`）
   - `网站导航: sites/index.md`

---

## 3. 首页（`paper_repo/docs/index.md`）精华版重构（Editorial + Bento 极简科研风）

> **核心设计原则**：少即是多（参考 Anthropic Research / Linear / Vercel）。**严禁**使用占半屏的浮夸大蓝紫渐变 Hero、4 个臃肿 KPI 大方块以及 20 张高矮不齐的双列大卡片！打开首屏 80% 空间直接留给核心论文内容。

### 3.1 首页四段式精华布局（`publisher/aggregator.py:build_index`）
1. **首页全宽无侧栏**：顶部写入 MkDocs Frontmatter：
   ```yaml
   ---
   hide:
     - navigation
     - toc
   ---
   ```
2. **① 极简杂志式首屏页头（`.pf-editorial-header`，总高度控制在 `~120px`）**：
   - 左侧：克制大气的站点主标题 `PaperFlow 2026` + 一句话定位 + **内联微数据胶囊条**（`43 篇收录 · 15 篇精读 · 6 篇开源 · 1 网站 · 更新于 YYYY-MM-DD`），取消大面积彩色渐变背景与 4 个大 KPI 方块。
   - 右侧：3 个轻量描边快捷入口按钮（`📊 能力对照`、`💻 开源精选`、`🌐 网站导航`）。
3. **② 焦点精读（`.pf-featured-grid`，仅 2 张精选大卡）**：
   - 从已发布 S/A 级论文中挑出最值得关注的 **Top 2**（优先最新且带开源代码，或最新 S 级），采用双列精致卡片高亮展示：
     - 顶部徽章行（Venue、S/A 徽章、日期、代码绿标）；
     - 清晰标题 + 精炼中文 `tldr`（优先读博客 MD Frontmatter 的 `tldr`，最多 2~3 行）；
     - 若 `paper_repo/docs/assets/<uid>/fig_1.webp` 存在，可在卡片右侧或顶部优雅展示小缩略图（`object-fit: cover`，固定高度防撑爆）。
4. **③ 极简杂志式单列精读流（`.pf-paper-list` / `.pf-paper-row`）**：
   - **用高密度单列水平行取代 20 张双列大卡片**，彻底解决卡片高矮参差、视觉吵杂的问题：
     - 顶部一行融合式工具栏：标题「最新精读」 + 轻量搜索框 + 胶囊筛选（`全部` / `S 级` / `有代码`）；
     - 每行（`.pf-paper-row`）极简三段结构，悬停时柔和背景高亮：
       - **左列（固定宽 `110px`）**：短日期（`MM-DD`）+ 精致小 Venue 徽章；
       - **中列（自适应）**：加粗单行标题 + 下一行 **1 行精炼中文 `tldr`**（单行省略或限 70 字，一眼扫完核心贡献）；
       - **右列（右对齐）**：最多 **2 个极短标签胶囊**（不含冗长双语拼接串）+ 开源 `💻` 图标。
     - 底部现代圆角分页栏（每页 8 条，修复下方第 3.2 节所述全部 JS Bug）。
5. **④ 底部 Bento 双栏探索区（`.pf-bento-explore`，桌面端左 40% / 右 60% 并排，移动端上下堆叠）**：
   - **左栏 — 核心研究方向**：展示所有方向专题（如 `Agent`、`HSI-MSI 图像融合`），每项为简洁一行卡片 + 右侧文章数胶囊。
   - **右栏 — 9 大顶会/顶刊雷达（`.pf-venue-radar`，3×3 紧凑网格）**：
     - 平铺 9 大核心顶会/顶刊 + `arXiv` 徽章网格；
     - **视觉主次分明**：有收录（`count > 0`）的单元格高亮显示数字与可点击状态；0 收录的单元格自动附加 `.is-empty` 淡灰低对比度样式，绝不抢戏；
     - **所有其他杂牌来源期刊（如 `ACS ...`、`SWARNADWIPA ...` 等）全部收进右栏底部一行极简折叠块 `??? abstract "其他来源期刊与预印本（共 N 个）"`**，首页彻底干净利落！

### 3.2 必须同步修复的 4 个实测硬伤（严禁遗留！）
1. **修复原生 HTML 内 `.md` 死链（致命 404 Bug）**：
   - 在不带 `markdown` 属性的 HTML `<div>` 中写 `<a href="venues/ARXIV-2026.md">` 或 `<a href="papers/2026/arXiv/xxx.md">`，MkDocs **不会**自动重写为 `.html`，导致线上 GitHub Pages 点击全部 404！
   - **修复**：新增辅助函数 `_doc_href(rel_md: str) -> str`，将 `venues/ARXIV-2026.md` 转为 MkDocs 目录式相对 URL `venues/ARXIV-2026/`（`sites/index.md` 转为 `sites/`），确保本地 `mkdocs serve` 与 GitHub Pages 线上点击 100% 零 404！
2. **修复 HTML 转义失效 Bug**：
   - 统一使用 Python 标准库 `html.escape(text, quote=True)`，删除无效的 `.replace("&", "&").replace("<", "<")` 写法。
3. **修复首页筛选与分页 JS 的两个 Bug**：
   - 必须对筛选后的 `visible` 数组计算索引分页（`visible.forEach((row, idx) => ...)`，先全部隐藏再显示当前页的 `visible.slice(start, end)`），严禁用全量数组下标 `i` 判断导致筛选后第 1 页空白；
   - 将 `totalPages` 提升为外层作用域变量（修复点击“下一页”时报 `ReferenceError: total is not defined`）；
   - 同时兼容 `DOMContentLoaded` 与 MkDocs Material 的 `document$.subscribe(...)`，确保开启 `navigation.instant` 无刷新切回首页时筛选与分页依然正常。
4. **必须实际重建 `paper_repo/docs/index.md`**：
   - 改完代码后必须运行 `rebuild_all(config, repo)`（或 `python -m paperflow publish --dry-run` / 重建命令），确认真实磁盘上的 `paper_repo/docs/index.md` 已更新为全新精华布局并通过 `mkdocs build --strict` 零警告校验！

---

## 4. 论文详情页重构 + `math_fix.py` 误伤修复

### 4.1 替换悬浮按钮为「Paper Hero 元信息头卡」（`publisher/back_link.py` & `blog_articles.py`）
- **删除**原有的悬浮紫色 `<style>.pf-back-home{position:fixed;...}</style>`（彻底消除遮挡左侧导航栏的问题）。
- 新增 `prepend_article_header(content: str, paper_meta: dict) -> str`：
  - 在详情页正文最顶部（Frontmatter 之后）注入优雅的 `.pf-article-hero` 卡片：
    - 徽章行：`Venue`、`Year`、`Tier`（过滤掉把长串 `arXiv preprint, submitted to...` 误写成 `tier` 的脏值，统一规范为 `S 级精读` / `A 级速览`）
    - 论文大标题 `<h1>`
    - 高亮 `TL;DR` 核心结论框（读取 Frontmatter `tldr`）
    - 快捷操作按钮组：`← 返回首页`、`📄 原文链接`（若有）、`💻 开源代码`（若有）
  - 保持幂等标记 `<!-- PF-ARTICLE-HERO -->`，重复发布不重复插入。

### 4.2 低调克制的 AI 页脚声明（`publisher/ai_notice.py`）
- 将原来占满一大坨的蓝色 `!!! note "内容由 AI 生成，请审慎甄别"` 替换为克制的底部细灰栏：
  ```html
  <!-- AI-GENERATED-NOTICE -->
  <div class="pf-ai-footer">
    <span>🤖 本页内容由 AI 辅助整理生成，仅供学习与快速检索，关键数据与结论请以论文原文为准。</span>
  </div>
  ```
- 兼容清理旧页面中已注入的旧版 `<!-- AI-GENERATED-NOTICE -->` 与 `<!-- BACK-TO-HOME -->` 区块。

### 4.3 修复 `pipeline/math_fix.py` 误伤中文加粗标题 Bug
- **现象**：实测发现 `arxiv_2609.20935.md` 第 85 行出现了 `$$\n**真实走一遍：以 GOODS-N 的一个 P750L rate 帧里的 z~1 星系为例。**\n$$`（因为句中含 `z~1` 被正则误判为裸公式，连带着整句中文加粗全包进了 `$$`！）。
- **修复规则**：
  - `fix_bare_math()` 绝不能包裹以 `**` 开头/结尾的 Markdown 加粗行、列表项（`- ` / `1. `）、标题（`#`）、或中文字符占比 `> 30%` 的普通叙述段落；
  - 仅针对真正的独立数学方程行（含 `=` 且主要为 LaTeX/ASCII 数学符号与变量）做补全。

### 4.4 一键刷新历史已发布文章样式
- 在 `publisher/blog_articles.py` 或 `aggregator.py` 提供 `refresh_published_articles_ui(config, repo)`（并在 `paperflow publish` / `rebuild_all` 或新命令 `paperflow refresh-blog-ui` 中可调用）：
  - 遍历 `paper_repo/docs/papers/**/*.md`，自动移除旧的 `.pf-back-home` 与大蓝框 `!!! note`，重新应用新的 `.pf-article-hero`、`.pf-ai-footer` 与修复后的 `math_fix`，让之前已发布的 10+ 篇历史文章立刻焕然一新！

---

## 5. 跨论文能力对照页（`sota-2026.md`）与网站导航页（`sites/index.md`）美化

1. **`build_sota_matrix()`（`aggregator.py`）**：
   - 页面顶部增加轻量前端搜索过滤框（按标题/任务/方法/数据集即时过滤卡片）。
   - 每篇论文渲染为 `.pf-sota-card` 卡片：顶部标题 + Venue/日期徽章，内部用清晰的 5 行结构化标签展示；清洗掉原始蛇形下划线键名（如将 `policy_agent` 转为可读标签，单字段限制在 160 字内保持呼吸感）。
2. **`render_sites_index()`（`sites/blog_renderer.py`）**：
   - 在每张网站卡片标题左侧优雅展示 Favicon（`<img class="pf-favicon" src="..." onerror="this.style.display='none'">`）+ 域名副标签 + 精致标签胶囊 + 柔和悬停动效。

---

## 6. Phase 16 验收测试要求（`tests/test_blog_ui_redesign.py`）

1. **样式与配置验证**：
   - 验证 `paper_repo/docs/stylesheets/extra.css` 成功生成且 `mkdocs.yml` 已挂载 `extra_css` 与 `navigation.tabs.sticky` / `navigation.instant` / `navigation.path`。
2. **首页精华布局与 4 项硬伤修复验证**：
   - 构造 9 大顶会 + 5 个超长名杂牌期刊 + 10 篇带中文 `tldr` 的已发布论文，运行 `build_index()`：
     - 断言顶部含 `hide: [navigation, toc]`、`.pf-editorial-header`、`.pf-featured-grid`（恰好 2 张焦点卡）、`.pf-paper-list`（单列列表行）、`.pf-bento-explore`（含 `.pf-venue-radar`）；
     - 断言所有原生 HTML `<a>` 链接均已转为目录式 URL（**绝不出现** `href="...md"` 导致线上 404）；
     - 断言单行列表优先展示中文 `tldr` 且标签 `<= 2` 个，特殊字符 `<>&"` 通过 `html.escape()` 正确转义；
     - 断言杂牌期刊位于折叠块 `??? abstract` 内，0 收录顶会带 `.is-empty` 弱化类；
     - 断言分页 JS 对 `visible` 列表分页且无未定义 `total` 作用域错误。
3. **详情页头卡与 `math_fix` 修复验证**：
   - 断言新发布文章含 `.pf-article-hero` 和 `.pf-ai-footer`，且**不含**旧的 `position:fixed` `.pf-back-home`；
   - 测试 `fix_bare_math("**真实走一遍：以 GOODS-N 的一个 P750L rate 帧里的 z~1 星系为例。**")` 断言**不会被包进 `$$ ... $$`**。
4. **严格构建门禁验证**：
   - 在临时 `paper_repo` 与真实 `paper_repo` 上运行 `mkdocs build --strict` 断言 **0 错误 0 警告**；
   - 运行全量 `pytest -v` 确认全部测试 100% 通过无回归。
