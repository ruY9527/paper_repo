# Phase 18：知识矩阵（跨论文能力对照 & 开源代码精选库）深度重构

> **问题诊断**：检查当前 `paper_repo/docs/matrix/sota-2026.md` 与 `open-source-2026.md` 发现 3 个严重问题：
> 1. **HTML 块内混写 Markdown 导致渲染彻底损坏**：`<article>` / `<div>` 未加 `markdown` 属性，导致网页直接原样暴露 `[标题](../papers/...md)`（标题无法点击！）、`**arXiv**`、`` `uid` `` 和满屏 `**policy_agent**: ...` 双星号源码；
> 2. **信息极度杂乱、无分类、强行腰斩**：天文、安全、电路板、广告、机器人论文混作一锅；嵌套 JSON 扁平化后充斥 `snake_case` 原始键名且在单词中间粗暴截断（如 `InternW0-Delta**: **RoboTwin 2.0* …`）；创新点是一长串无层次的英文连字符；
> 3. **开源代码页过于简陋**：4 列光秃秃表格里 Stars 全是 `—`，无项目简介、无链接类型区分（把 `surge.sh` 主页标成“代码仓库”）、无一键 `git clone` 复制。
>
> **重构目标**：将知识矩阵升级为**结构化、按领域可筛选、支持卡片/紧凑表格双视图、支持 2~4 篇并排对比（Side-by-Side Compare）**的高级科研情报矩阵，零外部 CDN 依赖、`mkdocs build --strict` 零警告通过。

---

## 1. 数据清洗与结构化层（`src/paperflow/publisher/matrix_formatter.py`）

新建独立模块 `matrix_formatter.py`，彻底取代粗暴的 `_fmt_metric()`：

### 1.1 彻底消灭原生 HTML 内的 Markdown 符号与死链
- 所有输出到 HTML 卡片/表格的字段一律通过 `html.escape(text, quote=True)` 转义，**严禁在原生 HTML 标签内部输出 `**bold**`、`` `code` `` 或 `[text](url.md)`**！
- 所有站内链接统一使用目录式相对路径（位于 `docs/matrix/` 下，回退一级为 `../papers/2026/<venue>/<uid>/`，**绝不带 `.md` 后缀**），保证本地预览与 GitHub Pages 零 404。

### 1.2 智能指标清洗与优雅截断
实现 `clean_metric_field(value, *, max_items=4, max_chars=180) -> dict`（返回 `{"summary": str, "items": list[tuple[str, str]], "full_text": str}`）：
1. **键名美化**：内置常见科研 JSON 键名中文化/可读映射（如 `policy_agent -> 策略模型`, `primary_critic -> 主评判模型`, `benchmarks -> 基准测试`, `benchmark_count -> 基准数`, `zero_shot_success -> 零样本成功率`），未命中词典时自动把 `_` / `-` 替换为空格并做首字母大写，**彻底消灭页面上的 `snake_case` 原始键名**。
2. **嵌套结构展平**：若字段为 `dict` 或 JSON 字符串，提取为最多 `max_items` 条干净的 `(label, concise_value)` 短条目；完整内容保留在 `full_text` 供“展开详情”查看。
3. **按词/句边界优雅截断**：截断时必须回退到最近的标点（`。；，.; `）或空格边界，**绝不允许在单词、数字或 `**` 符号中间腰斩**！

### 1.3 领域自动归类（Domain Clustering）
实现 `classify_domain(paper, metrics) -> tuple[str, str]`（返回 `(domain_id, domain_label)`）：
- 结合 `paper.topic_tags_json`、`metrics.task`、`metrics.innovation_tags` 与 `paper.title` 的关键词规则，将论文归入清晰的主领域（最多 6~7 个大类，避免碎片化）：
  - `agent` → `🤖 智能体与规划`
  - `fusion_vision` → `🔬 图像融合与视觉`
  - `systems` → `⚡ 推理与系统效率`
  - `security` → `🛡️ 安全与审计`
  - `embodied` → `🦾 具身与硬件`
  - `general` → `📌 前沿综合`

### 1.4 创新点标签精简
实现 `clean_innovation_tags(raw, max_tags=4) -> tuple[list[str], int]`：
- 拆分列表/字符串，将超长连字符短语（> 28 字符）优雅缩写，去重后返回 `(前 4 个短标签, 剩余隐藏数量)`。

---

## 2. 页面一：`sota-2026.md`（跨论文能力对照）深度重构

### 2.1 页面布局结构（全宽无侧栏）
顶部写入 `hide: [navigation, toc]`，整体分 3 层：

1. **极简页头（`.pf-matrix-header`）**：
   - 标题 `2026 跨论文能力对照` + 一句话说明 + 微数据胶囊（`共 N 篇对照 · 覆盖 M 个领域 · K 篇开源`）。
2. **融合式多维工具栏（`.pf-matrix-toolbar`）**：
   - **实时搜索框**（`#pf-matrix-search`：搜标题、任务、方法、数据集、结论、创新点）；
   - **领域筛选胶囊组**（`全部` + 动态生成的各领域胶囊及数量，如 `🤖 智能体与规划 (4)`）；
   - **视图切换按钮**：
     - `🃏 卡片视图`（默认，清晰分层）
     - `📋 紧凑对照表`（5 列横向扫读表格：论文/领域/方法骨架/数据集/核心结论，方便一次性横览全部论文）。
3. **高呼吸感卡片（`.pf-matrix-card`）**：
   - **卡片头部**：
     - 左侧：领域徽章 + Venue/年份/日期 + 开源 `💻` 快捷图标（若有）；
     - 右侧：轻量 **`+ 对比`** 复选按钮（支持勾选 2~4 篇进入并排对比）；
     - 标题行：真正可点击的 `<a href="../papers/...">` 论文标题。
   - **核心结论高亮条（`.pf-matrix-takeaway`）**：
     - 将「核心结论 / SOTA」提炼为左竖线高亮摘要块放在卡片最显眼处（限 2~3 行，完整句不腰斩），一眼看到论文最硬核的量化收益。
   - **三格微结构区（`.pf-matrix-grid3`）**：
     - 桌面端 3 列并排（移动端自动单列），分别展示 **研究任务**、**方法骨架**、**数据集/场景**，柔和灰底分区、留白舒适、绝不粘连。
   - **卡片底部**：
     - 左侧：最多 **4 个**精致创新点短胶囊（超出显示 `+N`）；
     - 右侧：**【展开完整指标】**（若存在截断，点击展开原样清洗后的完整指标细节，默认收起不撑高卡片）+ **【阅读精读 →】**。
4. **🔥 悬浮并排对比栏 & 对比弹窗（Side-by-Side Compare）**：
   - 勾选任意 2~4 篇论文后，页面底部平滑弹出浮动条：`已选 2 篇论文 · [开始并排对比] [清空]`；
   - 点击【开始并排对比】打开宽屏居中弹窗，生成 **列 = 选中论文（A / B / C / D），行 = 研究任务 / 方法骨架 / 数据集 / 核心结论 / 创新点 / 开源代码** 的并排横向对比表（支持 ESC 或点击遮罩关闭），极大方便写论文 Related Work 时直接横向对照！

---

## 3. 页面二：`open-source-2026.md`（开源代码精选库）深度重构

彻底告别“4 列光秃秃且 Stars 全是 `—` 的表格”，升级为 **现代开源项目卡片库（`.pf-repo-grid`）**：

1. **顶部 `hide: [navigation, toc]` + 极简页头 + 筛选工具栏**：
   - 搜索框（搜标题、仓库名、简介）+ 筛选胶囊：`全部` / `💻 GitHub 代码仓` / `🌐 项目主页与 Demo` / `有站内精读`。
2. **智能识别链接类型**：
   - `github.com/<owner>/<repo>` 或 `gitlab.com/...` → 标记为 `GitHub`（提取 `owner/repo` 短名 + 自动生成 `git clone https://github.com/<owner>/<repo>.git`）；
   - `huggingface.co/...` → 标记为 `HuggingFace`；
   - 其他（如 `*.surge.sh`、`*.github.io`）→ 标记为 `项目主页 / Demo`（不再误标为“代码仓库”！）。
3. **双列开源项目卡片（`.pf-repo-card`）**：
   - 头部：类型徽章（`GitHub` / `Project`）+ `Venue · 日期` + Star 徽章（**仅当 `code_stars` 非空且 > 0 时才渲染 `★ N`，绝不显示尴尬的 `—`**！）；
   - 标题：可点击跳转站内精读（若有）或原文；
   - 简介：优先展示文章 Frontmatter 的 **中文 `tldr`**（2 行截断），一眼看懂这个开源仓库解决什么问题；
   - 底部操作栏：
     - **【📋 复制 git clone】**（仅 GitHub/GitLab 仓库显示，点击复制到剪贴板并短暂变为 `✓ 已复制`）；
     - **【直达仓库 ↗】**（新窗口打开）+ **【精读笔记 →】**（若已有站内精读）。

---

## 4. 前端交互脚本与样式同步

1. **新增独立脚本 `paper_repo/docs/javascripts/matrix_ui.js`**：
   - 零外部依赖，纯原生 JS；
   - 在 `paper_repo/mkdocs.yml` 的 `extra_javascript` 挂载 `javascripts/matrix_ui.js`（并在 `publisher/homepage_assets.py` 内置同步写入逻辑）；
   - 负责：
     - `sota-2026` 实时搜索 + 领域胶囊筛选 + 卡片/表格双视图切换 + 2~4 篇并排对比弹窗；
     - `open-source-2026` 实时搜索 + 类型筛选 + 一键复制 `git clone`；
     - 完整兼容 MkDocs Material `navigation.instant`（`document$.subscribe` + `DOMContentLoaded` 双触发，防重复绑定）。
2. **样式追加到 `paper_repo/docs/stylesheets/extra.css`**：
   - 完整覆盖亮色与暗色（`slate`）双主题，保持与 Phase 16/17 极简克制风格完全一致。
3. **必须实际重建磁盘文件**：
   - 改完后立即执行 `rebuild_all(config, repo)`，确认真实的 `paper_repo/docs/matrix/sota-2026.md` 与 `paper_repo/docs/matrix/open-source-2026.md` 已全部更新为新版结构。

---

## 5. Phase 18 验收测试要求（`tests/test_knowledge_matrix.py`）

1. **清洗器与领域归类测试**：
   - 传入含嵌套 dict（如 `{"policy_agent": "GPT-6", "zero_shot_success": {"RoboTwin": 91}}`）和长连字符列表的 metrics，断言输出中**绝不含** `**` 裸 Markdown、**绝不含**未清洗的 `snake_case` 键名、截断不腰斩单词；
   - 测试不同任务准确归入对应领域分类。
2. **HTML 与零死链测试**：
   - 运行 `build_sota_matrix()` 与 `build_open_source()`：
     - 断言输出中**绝不出现**裸 `[标题](...md)`、`href="...md"` 或 `**arXiv**`；
     - 断言 `sota` 含 `.pf-matrix-card`、`.pf-matrix-table`、领域筛选胶囊与对比复选框；
     - 断言 `open-source` 正确区分 `GitHub` 与 `Project/Demo`（如 `rogue-ai.surge.sh` 不生成 `git clone`），`code_stars=None` 时不输出无意义的 `—` 徽章。
3. **构建门禁与全量回归**：
   - 在真实 `paper_repo/` 上执行 `python -m paperflow build-check`，确认 `mkdocs build --strict` **0 错误 0 警告**；
   - 运行全量 `pytest -v` 全部通过（全部测试在 `tmp_path` 隔离运行）。
