# Phase 17：首页 3D 交互式标签球体（Tag Sphere）与极简分栏布局重构

> **目标**：彻底干掉首页顶部丑陋的 26 行「各顶会/顶刊收录数量」大表格，将其重构为**首屏右侧悬浮旋转的 3D 交互式标签球体（Fibonacci 3D Tag Sphere）**，左侧搭配极简杂志式标题、微数据胶囊与快捷入口；下方承接 Top 2 焦点精读 + 极简杂志式单列精读流。
>
> **交付标准**：零外部 CDN 依赖（纯原生 JS + CSS）、60fps 丝滑交互、亮/暗双主题适配、兼容 MkDocs Material `navigation.instant`、`mkdocs build --strict` 零警告通过、并实际重新生成 `paper_repo/docs/index.md`。

---

## 1. 首页整体结构（首屏即视觉焦点）

```text
┌────────────────────────────────────────────────────────────────────────────┐
│  [左侧 50%：极简杂志式导览]               │  [右侧 50%：3D 交互式标签球体]   │
│                                          │   ( 🏛️ 期刊/会议 | 🏷️ 热门标签 ) │
│  PaperFlow 2026                          │           · CVPR ·              │
│  顶会顶刊与核心方向前沿精读库              │      · TPAMI(1)  arXiv(19) ·   │
│                                          │    · NeurIPS(1)   TIP(1)  ·     │
│  [43 收录] [15 精读] [6 开源] [1 网站]     │      · IJCV(1)   ICLR(0) ·     │
│                                          │           · AAAI ·              │
│  [📊 能力对照] [💻 开源精选] [🌐 网站导航]  │    (鼠标跟随/悬停定格/点击跳转)   │
│                                          │                                 │
│  研究方向： [Agent · 20] [Agent+图像 · 20] │                                 │
├──────────────────────────────────────────┴─────────────────────────────────┤
│  ✨ 焦点精读（Top 2 双列精选大卡：最新且优先带开源代码，含中文 TL;DR）        │
├────────────────────────────────────────────────────────────────────────────┤
│  📚 最新精读流        [🔍 搜索论文...]   (全部) (S 级) (有代码)              │
│  11-19 · arXiv   Seer: Guiding Small Deep-Research Agents...    [Agent]    │
│                  用共享决策模型指导小规模深度研究智能体搜索与验证...   💻     │
│  ...（整齐单列列表 + 现代圆角分页，每页 8 条）                                │
├────────────────────────────────────────────────────────────────────────────┤
│  ▸ 以表格查看全部来源明细（共 N 个来源）  ← 折叠收起，需要查明细时再展开      │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. 3D 交互式标签球体设计规范（`paper_repo/docs/javascripts/tag_sphere.js`）

将球体交互脚本独立存放在 `paper_repo/docs/javascripts/tag_sphere.js`（并在 `paper_repo/mkdocs.yml` 的 `extra_javascript` 中挂载，同时在 `publisher/` 内置同步写入逻辑），保持 `index.md` 干净整洁。

### 2.1 数据注入协议（由 `aggregator.py:build_index` 输出）
在首页 `.pf-sphere-stage` 容器中以 `<script type="application/json" id="pf-sphere-data">` 注入两组结构化数据（确保所有 HTML/JSON 均安全转义）：

```json
{
  "venues": [
    {
      "label": "arXiv",
      "full_name": "arXiv 预印本",
      "count": 19,
      "href": "venues/ARXIV-2026/",
      "kind": "core",
      "empty": false
    },
    {
      "label": "TPAMI",
      "full_name": "IEEE TPAMI",
      "count": 1,
      "href": "venues/TPAMI-2026/",
      "kind": "core",
      "empty": false
    },
    {
      "label": "CVPR",
      "full_name": "CVPR 2026",
      "count": 0,
      "href": "venues/CVPR-2026/",
      "kind": "core",
      "empty": true
    }
  ],
  "topics": [
    {
      "label": "Agent",
      "full_name": "研究方向：Agent（20 篇）",
      "count": 20,
      "href": "topics/agent/",
      "kind": "topic",
      "empty": false
    }
  ]
}
```

**标签精简规则（防止长名字撑爆球体）**：
- `venues` 数组包含：9 大核心顶会/顶刊（TPAMI / TIP / IJCV / CVPR / ECCV / ICCV / NeurIPS / ICLR / AAAI）+ `arXiv` + 其他有收录的来源（最多取 Top 12 个其他来源，长期刊名自动缩写或截断至 `<= 18` 字符如 `Nature Comm.`、`Sci. Reports`，完整名称放在 `full_name` 供悬停 Tooltip 显示！）。
- `topics` 数组包含：所有研究方向专题 + 已发布论文中出现频率最高的 Top 18 个短标签（优先中文或短英文标签，点击专题跳转 `topics/<slug>/`，点击普通关键词标签则自动填入下方搜索框 `#pf-search` 并平滑滚动到精读流！）。

### 2.2 3D 球面数学与渲染逻辑（纯原生 JS，零外部依赖）
1. **斐波那契球面均匀分布（Fibonacci Sphere）**：
   对 $N$ 个标签（索引 $i = 0 \dots N-1$）：
   - $y_i = 1 - \frac{2i + 1}{N}$
   - $r_i = \sqrt{1 - y_i^2}$
   - $\theta_i = i \cdot \pi (3 - \sqrt{5})$（黄金角）
   - $(x_i, y_i, z_i) = (r_i \cos\theta_i,\; y_i,\; r_i \sin\theta_i)$
2. **3D 旋转与透视投影**：
   - 每帧按当前角速度 `(vx, vy)` 绕 X / Y 轴旋转所有点；
   - 球体半径 `R` 根据容器宽度自适应（桌面端 `~155px`，移动端 `~120px`）；
   - 透视投影系数：`depth = (z + 1.5) / 2.5`（范围 `0.2 ~ 1.0`）：
     - `scale = 0.72 + 0.38 * depth`
     - `opacity = 0.30 + 0.70 * depth`
     - `zIndex = Math.round(depth * 100)`
     - 背面标签（`z < -0.25`）可加轻微 `filter: blur(0.6px)` 强化空间景深感！
   - 使用 `transform: translate3d(px, py, 0) translate(-50%, -50%) scale(...)` GPU 硬件加速，60fps 丝滑无卡顿。
3. **高级交互体验**：
   - **默认优雅缓慢自转**（极轻柔，不眼晕）；
   - **鼠标跟随控制**：鼠标在 `.pf-sphere-stage` 内移动时，根据相对球心偏移平滑改变旋转方向与速度；
   - **悬停定格高亮**：鼠标悬停在任意 Tag 胶囊上时，**自动减速/暂停旋转**、该胶囊高亮放大、并在球体底部状态条显示完整信息（如 `IEEE Transactions on Pattern Analysis and Machine Intelligence · 1 篇 — 点击查看`）；
   - **支持拖拽旋转**：按下鼠标拖拽可直接手动拨动球体，松开后平滑惯性减速恢复自转；
   - **顶部模式切换**：点击球体上方切换胶囊（`🏛️ 期刊与会议` / `🏷️ 方向与标签`），平滑重新分布球面标签；
   - **性能与无障碍保护**：
     - 使用 `IntersectionObserver`：球体滚出视口时自动暂停 `requestAnimationFrame`；
     - 若系统开启 `prefers-reduced-motion: reduce`，自动降级为整齐的静态居中胶囊云；
     - 兼容 MkDocs Material `navigation.instant`：监听 `document$.subscribe(...)` 与 `DOMContentLoaded`，切走页面自动清理旧动画循环，切回首页无缝重启（防重复初始化与内存泄漏）。

### 2.3 视觉样式规范（追加到 `paper_repo/docs/stylesheets/extra.css`）
- **首屏双栏 Hero（`.pf-hero-split`）**：桌面端 `display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 2rem; align-items: center;`；移动端（`< 960px`）自动上下堆叠。
- **球体舞台（`.pf-sphere-stage`）**：
  - 高度 `360px`（移动端 `300px`），圆角 `20px`，背景带极其克制的**径向微光光晕**（亮色：淡靛青柔光 `radial-gradient(circle, rgba(79,70,229,.08), transparent 70%)`；暗色：`radial-gradient(circle, rgba(129,140,248,.14), transparent 70%)`）；
  - 微妙边框 `1px solid var(--pf-border-subtle)`，科技感与克制高级感兼具。
- **球体 Tag 胶囊（`.pf-sphere-tag`）**：
  - 圆角药丸 `border-radius: 999px`，毛玻璃质感 `backdrop-filter: blur(6px)`，内含 `名称 + 圆形数字角标`；
  - **权重分级**：
    - `count >= 5`（高频主力如 `arXiv`）：大一号字号、靛青主色描边高亮；
    - `1 <= count < 5`（已收录顶会如 `TPAMI`/`TIP`/`IJCV`/`NeurIPS`）：标准清晰卡片样式；
    - `count == 0`（暂未收录的顶会如 `CVPR`/`ICLR`）：`.is-empty` 柔和淡灰半透明胶囊，视觉主次分明。

---

## 3. 下半屏内容区与 4 项必修 Bug（`src/paperflow/publisher/aggregator.py`）

1. **焦点精读（`.pf-featured-grid`，Top 2 双列卡片）**：
   - 挑最新且优先带开源代码的 2 篇 S/A 级论文，展示 Venue/Tier/代码徽章、清晰标题、**中文 `tldr`**（优先读博客 MD Frontmatter 的 `tldr`）与可选架构图缩略图。
2. **极简杂志式单列精读流（`.pf-paper-list` / `.pf-paper-row`）**：
   - 融合式筛选栏（搜索框 + `全部` / `S 级` / `有代码`）；
   - 单列水平行：左列短日期 + Venue 徽章、中列标题 + 单行中文 `tldr`、右列最多 2 个短标签 + 代码图标；
   - 底部现代圆角分页（每页 8 条）。
3. **底部折叠明细表**：
   - 将完整的所有来源统计表收进页面最底部的折叠块 `??? abstract "📋 以列表查看全部来源明细（共 N 个来源）"`，既不破坏首页美感，又保留查明细入口。
4. **同步彻底修复 `aggregator.py` 中 4 个已有 Bug**：
   - **修复 HTML 内 `.md` 死链**：实现 `_doc_href(rel_md)` 将 `venues/ARXIV-2026.md`、`papers/.../*.md`、`sites/index.md` 统一转为目录式相对 URL（`venues/ARXIV-2026/`、`sites/`），确保线上 GitHub Pages 点击零 404；
   - **修复 HTML 转义**：统一使用 `html.escape(text, quote=True)`，删除无效的 `.replace("&", "&")`；
   - **修复分页筛选 JS Bug**：基于筛选后的 `visible` 数组切片分页，修复 `totalPages` 变量作用域导致的 `ReferenceError`，并兼容 `navigation.instant`；
   - **实际重建磁盘文件**：改完后必须运行 `rebuild_all(config, repo)`，确认真实的 `paper_repo/docs/index.md` 已更新为全新 3D 标签球体首页！

---

## 4. Phase 17 验收标准（`tests/test_homepage_sphere.py`）

1. **HTML 结构与数据校验**：
   - 运行 `build_index()` 后断言：含 `hide: [navigation, toc]`、`.pf-hero-split`、`.pf-sphere-stage`、`<script type="application/json" id="pf-sphere-data">`（可被 `json.loads` 合法解析，且含 `venues` 与 `topics` 两组数据）；
   - 断言首页主体**不再出现**裸露平铺的 26 行 Venue 大表格（完整列表位于 `??? abstract` 折叠块内）；
   - 断言所有原生 HTML `<a>` 和 JSON 中的 `href` **绝不含 `.md` 后缀**（零线上 404）；
   - 断言存在 `.pf-featured-grid`（最多 2 张）与 `.pf-paper-list` 单列精读流；
   - 断言 `paper_repo/docs/javascripts/tag_sphere.js` 存在且 `paper_repo/mkdocs.yml` 的 `extra_javascript` 已挂载 `javascripts/tag_sphere.js`。
2. **严格构建与全量回归**：
   - 在真实 `paper_repo/` 上执行 `python -m paperflow build-check` 确认 `mkdocs build --strict` **0 错误 0 警告**；
   - 运行全量 `pytest -v` 全部通过。
