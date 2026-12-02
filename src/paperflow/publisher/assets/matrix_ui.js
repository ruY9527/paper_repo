/* Phase 18: scoped, dependency-free matrix/repository interactions. */
(() => {
  "use strict";
  const key = "__paperflowMatrixUI";
  if (window[key]) window[key].destroy();
  const bootEvents = new AbortController();
  let instances = [];
  let subscription = null;

  function mount(root) {
    const events = new AbortController();
    const signal = events.signal;
    const isSota = root.dataset.matrixPage === "sota";
    const cards = Array.from(root.querySelectorAll(isSota ? ".pf-matrix-card" : ".pf-repo-card"));
    const rows = Array.from(root.querySelectorAll("[data-matrix-row]"));
    const search = root.querySelector('input[type="search"]');
    const filters = Array.from(root.querySelectorAll("[data-matrix-filter]"));
    const timers = new Set();
    let filter = "all";
    let destroyed = false;

    function render() {
      const query = search.value.trim().toLocaleLowerCase();
      const visible = new Set();
      cards.forEach(card => {
        const kind = card.dataset.projectKind;
        const matches = isSota ? filter === "all" || card.dataset.domain === filter :
          filter === "all" || kind === filter ||
          (filter === "repos" && (kind === "github" || kind === "gitlab")) ||
          (filter === "notes" && card.dataset.hasNote === "true");
        card.hidden = !(matches && (!query || card.dataset.search.toLocaleLowerCase().includes(query)));
        if (!card.hidden) visible.add(card.dataset.paperKey || card);
      });
      rows.forEach(row => { row.hidden = !visible.has(row.dataset.paperKey); });
      root.querySelector("[data-matrix-result]").textContent = `显示 ${visible.size} 条，共 ${cards.length} 条`;
      root.querySelector("[data-matrix-empty]").hidden = visible.size !== 0;
    }
    search.addEventListener("input", render, { signal });
    filters.forEach(button => button.addEventListener("click", () => {
      filter = button.dataset.matrixFilter;
      filters.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      render();
    }, { signal }));

    const dialog = root.querySelector(".pf-compare-dialog");
    let restoreFocus = null;
    if (isSota) {
      const cardMap = new Map(cards.map(card => [card.dataset.paperKey, card]));
      const selected = new Set();
      const inputs = Array.from(root.querySelectorAll("input[data-compare-key]"));
      const bar = root.querySelector("[data-compare-bar]");
      const start = root.querySelector("[data-compare-start]");
      const notice = root.querySelector("[data-compare-notice]");

      root.querySelectorAll("[data-matrix-view]").forEach(button => button.addEventListener("click", () => {
        const table = button.dataset.matrixView === "table";
        root.querySelector("[data-matrix-cards]").hidden = table;
        root.querySelector("[data-matrix-table]").hidden = !table;
        root.querySelectorAll("[data-matrix-view]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      }, { signal }));

      function updateSelection() {
        inputs.forEach(input => {
          input.checked = selected.has(input.dataset.compareKey);
          input.disabled = selected.size === 4 && !input.checked;
        });
        bar.hidden = selected.size === 0;
        root.querySelector("[data-compare-count]").textContent = `已选 ${selected.size} 篇论文${selected.size === 1 ? "，请再选 1 篇" : ""}`;
        start.disabled = selected.size < 2;
      }
      root.addEventListener("change", event => {
        const input = event.target.closest("input[data-compare-key]");
        if (!input || !cardMap.has(input.dataset.compareKey)) return;
        if (input.checked) {
          if (selected.size >= 4 && !selected.has(input.dataset.compareKey)) {
            notice.textContent = "最多同时对比 4 篇论文，请先取消一篇。";
          } else {
            selected.add(input.dataset.compareKey);
            notice.textContent = "";
          }
        } else {
          selected.delete(input.dataset.compareKey);
        }
        updateSelection();
      }, { signal });
      root.querySelector("[data-compare-clear]").addEventListener("click", () => {
        selected.clear(); notice.textContent = ""; updateSelection();
      }, { signal });

      function cell(tag, text) {
        const element = document.createElement(tag);
        if (text) element.textContent = text;
        return element;
      }
      start.addEventListener("click", () => {
        if (selected.size < 2 || selected.size > 4) return;
        const chosen = Array.from(selected, id => cardMap.get(id));
        const table = root.querySelector("[data-compare-table]");
        const head = document.createElement("thead");
        const header = document.createElement("tr");
        const axis = cell("th", "对照维度"); axis.scope = "col";
        header.append(axis);
        chosen.forEach((card, index) => {
          const th = document.createElement("th"); th.scope = "col";
          th.append(cell("span", String.fromCharCode(65 + index) + " / "));
          const title = card.querySelector("[data-compare-title]");
          const link = title.querySelector("a");
          th.append(link ? link.cloneNode(true) : document.createTextNode(title.textContent));
          header.append(th);
        });
        head.append(header);
        const body = document.createElement("tbody");
        [["task", "研究任务"], ["backbone", "方法骨架"], ["datasets", "数据集 / 场景"],
          ["sota_summary", "核心结论"], ["innovation_tags", "创新点"], ["code", "开源代码 / 项目"]].forEach(([field, label]) => {
          const row = document.createElement("tr");
          const name = cell("th", label); name.scope = "row"; row.append(name);
          chosen.forEach(card => {
            const source = card.querySelector(`[data-compare-field="${field}"]`);
            const td = cell("td");
            // All content comes from escaped, server-rendered elements. Never parse innerHTML.
            if (field === "code" && source.querySelector("a")) td.append(source.querySelector("a").cloneNode(true));
            else td.textContent = source.textContent;
            row.append(td);
          });
          body.append(row);
        });
        table.replaceChildren(head, body);
        restoreFocus = document.activeElement;
        dialog.showModal();
        document.documentElement.classList.add("pf-matrix-dialog-open");
      }, { signal });
      root.querySelector("[data-compare-close]").addEventListener("click", () => dialog.close(), { signal });
      dialog.addEventListener("click", event => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
      }, { signal });
      dialog.addEventListener("close", () => {
        document.documentElement.classList.remove("pf-matrix-dialog-open");
        if (restoreFocus && restoreFocus.isConnected) restoreFocus.focus({ preventScroll: true });
      }, { signal });
      updateSelection();
    }

    async function copy(button) {
      if (button.disabled) return;
      button.disabled = true;
      let copied = false;
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("Clipboard API unavailable");
        await navigator.clipboard.writeText(button.dataset.clone);
        copied = true;
      } catch (_) {
        const focus = document.activeElement;
        const text = document.createElement("textarea");
        text.value = button.dataset.clone;
        text.setAttribute("readonly", "");
        text.className = "pf-copy-fallback";
        root.append(text); text.select();
        try { copied = document.execCommand("copy"); } catch (_) { /* Report failure below. */ }
        text.remove();
        if (focus && focus.isConnected) focus.focus({ preventScroll: true });
      }
      if (destroyed || !button.isConnected) return;
      button.textContent = copied ? "✓ 已复制" : "复制失败，请重试";
      button.disabled = false;
      const timer = setTimeout(() => {
        timers.delete(timer);
        if (!destroyed && button.isConnected) button.textContent = "📋 复制 git clone";
      }, 1600);
      timers.add(timer);
    }
    root.addEventListener("click", event => {
      const button = event.target.closest("button[data-clone]");
      if (button) copy(button);
    }, { signal });
    render();
    return { root, destroy() {
      destroyed = true;
      if (dialog && dialog.open) dialog.close();
      events.abort();
      timers.forEach(clearTimeout);
      if (isSota) document.documentElement.classList.remove("pf-matrix-dialog-open");
    } };
  }

  function init() {
    const roots = Array.from(document.querySelectorAll("[data-matrix-page]"));
    if (roots.length === instances.length && roots.every((root, index) => root === instances[index].root)) return;
    instances.forEach(instance => instance.destroy());
    instances = roots.map(mount);
  }
  window[key] = { destroy() {
    bootEvents.abort();
    instances.forEach(instance => instance.destroy());
    instances = [];
    if (subscription) subscription.unsubscribe();
  } };
  if (typeof document$ !== "undefined" && document$.subscribe) subscription = document$.subscribe(init);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true, signal: bootEvents.signal });
  else init();
})();
