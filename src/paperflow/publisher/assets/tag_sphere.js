/* PaperFlow homepage: native Fibonacci sphere and filtered pagination. No dependencies. */
(() => {
  "use strict";
  const key = "__paperflowHomepage";
  if (window[key]) window[key].destroy();
  let current = null;
  let subscription = null;
  const bootEvents = new AbortController();
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function initList(root, signal) {
    const rows = Array.from(root.querySelectorAll(".pf-paper-row"));
    const search = root.querySelector("#pf-search");
    const filters = Array.from(root.querySelectorAll("[data-filter]"));
    const pager = root.querySelector("#pf-pager");
    const pages = pager.querySelector(".pf-pager__pages");
    const info = pager.querySelector(".pf-pager__info");
    const empty = root.querySelector(".pf-list-empty");
    let filter = "all";
    let currentPage = 1;
    let totalPages = 1;
    const perPage = 8;
    function render() {
      const query = search.value.trim().toLocaleLowerCase();
      const visible = rows.filter(row =>
        (filter !== "tier-s" || row.dataset.tier === "S") &&
        (filter !== "has-code" || row.dataset.code === "yes") &&
        (!query || row.dataset.search.toLocaleLowerCase().includes(query))
      );
      totalPages = Math.ceil(visible.length / perPage) || 1;
      currentPage = Math.max(1, Math.min(currentPage, totalPages));
      rows.forEach(row => { row.hidden = true; });
      const start = (currentPage - 1) * perPage;
      const end = start + perPage;
      visible.slice(start, end).forEach(row => { row.hidden = false; });
      // Rebuild only the small page-number group; event delegation stays bound once.
      pages.replaceChildren();
      for (let page = 1; page <= totalPages; page += 1) {
        if (totalPages > 7 && page !== 1 && page !== totalPages && Math.abs(page - currentPage) > 1) {
          if (page === 2 || page === totalPages - 1) {
            const gap = document.createElement("span");
            gap.textContent = "…";
            pages.append(gap);
          }
          continue;
        }
        const button = document.createElement("button");
        button.type = "button";
        button.className = "pf-pager__btn";
        button.dataset.page = String(page);
        button.textContent = String(page);
        button.setAttribute("aria-label", `第 ${page} 页`);
        if (page === currentPage) {
          button.classList.add("active");
          button.setAttribute("aria-current", "page");
        }
        pages.append(button);
      }
      pager.querySelector('[data-page="prev"]').disabled = currentPage <= 1;
      pager.querySelector('[data-page="next"]').disabled = currentPage >= totalPages;
      info.textContent = `共 ${visible.length} 篇 · 第 ${currentPage} / ${totalPages} 页`;
      empty.hidden = visible.length !== 0;
    }
    filters.forEach(button => button.addEventListener("click", () => {
      filter = button.dataset.filter;
      filters.forEach(item => {
        item.classList.toggle("active", item === button);
        item.setAttribute("aria-pressed", String(item === button));
      });
      currentPage = 1;
      render();
    }, { signal }));
    search.addEventListener("input", () => { currentPage = 1; render(); }, { signal });
    pager.addEventListener("click", event => {
      const button = event.target.closest("button[data-page]");
      if (!button || button.disabled) return;
      const page = button.dataset.page;
      currentPage = page === "prev" ? currentPage - 1 : page === "next" ? currentPage + 1 : Number(page);
      render();
      root.scrollIntoView({ behavior: motion.matches ? "auto" : "smooth", block: "start" });
    }, { signal });
    render();
    return tag => {
      // A keyword means search all papers even if a previous tier/code filter was active.
      filters.find(button => button.dataset.filter === "all").click();
      search.value = tag;
      search.dispatchEvent(new Event("input", { bubbles: true }));
      root.scrollIntoView({ behavior: motion.matches ? "auto" : "smooth", block: "start" });
      search.focus({ preventScroll: true });
    };
  }

  function initSphere(root, searchTag, signal) {
    const stage = root.querySelector(".pf-sphere-stage");
    const cloud = root.querySelector(".pf-sphere-cloud");
    const tooltip = root.querySelector(".pf-sphere-tooltip");
    const modes = Array.from(root.querySelectorAll("[data-sphere-mode]"));
    const template = root.querySelector("template[data-pf-sphere-data]");
    const payload = template ? template.content.querySelector("#pf-sphere-data") : root.querySelector("#pf-sphere-data");
    const data = JSON.parse(payload.textContent);
    const hint = "拖动旋转 · 悬停查看 · 点击探索";
    let nodes = [];
    let frame = 0;
    let previousTime = 0;
    let inView = !("IntersectionObserver" in window);
    let destroyed = false;
    let radius = 120;
    let vx = 0.0012;
    let vy = 0.0022;
    let targetX = vx;
    let targetY = vy;
    let hovered = null;
    let focused = null;
    let pointer = null;
    let suppressClick = false;
    const activeTag = () => focused || hovered;
    const canAnimate = () => !destroyed && root.isConnected && inView && !document.hidden && !motion.matches;
    function stop() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      previousTime = 0;
    }
    function start() {
      if (!frame && canAnimate()) frame = requestAnimationFrame(tick);
    }
    function paint() {
      nodes.forEach(point => {
        const active = point.element === activeTag();
        const depth = (point.z + 1.5) / 2.5;
        point.element.style.transform = motion.matches ? "" :
          `translate3d(${point.x * radius}px, ${point.y * radius}px, 0) translate(-50%, -50%) scale(${(0.72 + 0.38 * depth) * (active ? 1.13 : 1)})`;
        point.element.style.opacity = motion.matches ? "" : String(active ? 1 : (0.30 + 0.70 * depth) * (point.empty ? 0.65 : 1));
        point.element.style.zIndex = String(active ? 110 : Math.round(depth * 100));
        point.element.style.filter = !motion.matches && !active && point.z < -0.25 ? "blur(0.6px)" : "";
        point.element.classList.toggle("is-active", active);
      });
    }
    function rotate(ax, ay) {
      const cx = Math.cos(ax), sx = Math.sin(ax), cy = Math.cos(ay), sy = Math.sin(ay);
      nodes.forEach(point => {
        const y = point.y * cx - point.z * sx;
        const z = point.y * sx + point.z * cx;
        point.y = y;
        point.z = z * cy - point.x * sy;
        point.x = z * sy + point.x * cy;
      });
    }
    function tick(time) {
      frame = 0;
      if (!canAnimate()) return;
      const dt = previousTime ? Math.min((time - previousTime) / 16.667, 2) : 1;
      previousTime = time;
      if (!pointer || !pointer.dragged) {
        const freeze = Boolean(activeTag());
        const easing = 1 - Math.pow(freeze ? 0.72 : 0.95, dt);
        vx += ((freeze ? 0 : targetX) - vx) * easing;
        vy += ((freeze ? 0 : targetY) - vy) * easing;
        if (freeze && Math.abs(vx) + Math.abs(vy) < 0.00005) vx = vy = 0;
        rotate(vx * dt, vy * dt);
      }
      paint();
      // Once a tag is settled, avoid burning frames until hover/focus changes.
      if (!activeTag() || vx || vy || (pointer && pointer.dragged)) start();
    }
    function updateActive() {
      const tag = activeTag();
      tooltip.textContent = tag ? tag.getAttribute("aria-label") : hint;
      paint();
      start();
    }
    function resize() {
      radius = Math.max(42, Math.min(155, stage.clientWidth / 2 - 72, stage.clientHeight / 2 - 30));
      paint();
    }
    function setMode(mode) {
      hovered = focused = null;
      pointer = null;
      cloud.replaceChildren();
      const items = data[mode] || [];
      nodes = items.map((item, index) => {
        const element = document.createElement(item.kind === "tag" ? "button" : "a");
        if (item.kind === "tag") {
          element.type = "button";
          element.dataset.searchTag = item.full_name;
        } else {
          element.setAttribute("href", item.href);
        }
        element.className = `pf-sphere-tag${item.empty ? " is-empty" : ""}${item.count >= 5 ? " is-popular" : ""}`;
        element.setAttribute("aria-label", `${item.full_name} · ${item.count} 篇 — ${item.kind === "tag" ? "搜索精读" : "点击查看"}`);
        element.dataset.kind = item.kind;
        const label = document.createElement("span");
        label.textContent = item.label;
        const badge = document.createElement("span");
        badge.className = "pf-sphere-tag__count";
        badge.textContent = String(item.count);
        badge.setAttribute("aria-hidden", "true");
        element.append(label, badge);
        cloud.append(element);
        // Fibonacci Sphere: equal-area y samples and the golden angle.
        const y = 1 - (2 * index + 1) / items.length;
        const r = Math.sqrt(1 - y * y);
        const theta = index * Math.PI * (3 - Math.sqrt(5));
        return { element, x: r * Math.cos(theta), y, z: r * Math.sin(theta), empty: item.empty };
      });
      if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "pf-sphere-empty";
        empty.textContent = "方向与标签即将收录";
        cloud.append(empty);
      }
      modes.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.sphereMode === mode)));
      cloud.setAttribute("aria-label", mode === "venues" ? "期刊与会议" : "方向与标签");
      tooltip.textContent = hint;
      paint();
      start();
    }
    modes.forEach(button => button.addEventListener("click", () => setMode(button.dataset.sphereMode), { signal }));
    cloud.addEventListener("click", event => {
      const tag = event.target.closest("button[data-search-tag]");
      if (tag) searchTag(tag.dataset.searchTag);
    }, { signal });
    cloud.addEventListener("pointerover", event => {
      if (event.pointerType === "touch" || (pointer && pointer.dragged)) return;
      hovered = event.target.closest(".pf-sphere-tag");
      updateActive();
    }, { signal });
    cloud.addEventListener("pointerout", event => {
      if (hovered && !hovered.contains(event.relatedTarget)) {
        hovered = null;
        updateActive();
      }
    }, { signal });
    cloud.addEventListener("focusin", event => { focused = event.target.closest(".pf-sphere-tag"); updateActive(); }, { signal });
    cloud.addEventListener("focusout", () => { focused = null; updateActive(); }, { signal });
    stage.addEventListener("pointerdown", event => {
      if (event.button !== 0 || motion.matches || event.isPrimary === false) return;
      suppressClick = false;
      pointer = { id: event.pointerId, x: event.clientX, y: event.clientY, originX: event.clientX, originY: event.clientY, dragged: false };
    }, { signal });
    stage.addEventListener("pointermove", event => {
      if (motion.matches) return;
      if (pointer && pointer.id === event.pointerId) {
        if (!pointer.dragged && Math.hypot(event.clientX - pointer.originX, event.clientY - pointer.originY) < 5) return;
        if (!pointer.dragged) {
          pointer.dragged = true;
          hovered = focused = null;
          stage.setPointerCapture(event.pointerId);
          stage.classList.add("is-dragging");
          tooltip.textContent = hint;
        }
        vx = Math.max(-0.08, Math.min(0.08, (event.clientY - pointer.y) * -0.005));
        vy = Math.max(-0.08, Math.min(0.08, (event.clientX - pointer.x) * 0.005));
        pointer.x = event.clientX;
        pointer.y = event.clientY;
        rotate(vx, vy);
        paint();
      } else if (event.pointerType !== "touch") {
        const rect = stage.getBoundingClientRect();
        targetX = (event.clientY - rect.top - rect.height / 2) / rect.height * -0.009;
        targetY = (event.clientX - rect.left - rect.width / 2) / rect.width * 0.009;
      }
      start();
    }, { signal });
    function endDrag(event) {
      if (!pointer || pointer.id !== event.pointerId) return;
      suppressClick = pointer.dragged;
      pointer = null;
      if (stage.hasPointerCapture(event.pointerId)) stage.releasePointerCapture(event.pointerId);
      stage.classList.remove("is-dragging");
      targetX = 0.0012;
      targetY = 0.0022;
      start();
    }
    window.addEventListener("pointerup", endDrag, { signal });
    window.addEventListener("pointercancel", endDrag, { signal });
    stage.addEventListener("lostpointercapture", endDrag, { signal });
    stage.addEventListener("pointerleave", () => {
      hovered = null;
      targetX = 0.0012;
      targetY = 0.0022;
      updateActive();
    }, { signal });
    stage.addEventListener("dragstart", event => event.preventDefault(), { signal });
    stage.addEventListener("click", event => {
      if (suppressClick && event.detail !== 0) {
        event.preventDefault();
        event.stopImmediatePropagation();
        suppressClick = false;
      }
    }, { capture: true, signal });
    const intersection = "IntersectionObserver" in window ? new IntersectionObserver(entries => {
      inView = entries.some(entry => entry.isIntersecting);
      if (inView) start(); else stop();
    }) : null;
    if (intersection) intersection.observe(stage);
    const sizeObserver = "ResizeObserver" in window ? new ResizeObserver(resize) : null;
    if (sizeObserver) sizeObserver.observe(stage);
    else window.addEventListener("resize", resize, { signal });
    function setMotion() {
      root.classList.toggle("is-reduced-motion", motion.matches);
      stop();
      resize();
      start();
    }
    motion.addEventListener("change", setMotion, { signal });
    document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); else start(); }, { signal });
    setMode("venues");
    setMotion();
    return () => {
      destroyed = true;
      stop();
      if (intersection) intersection.disconnect();
      if (sizeObserver) sizeObserver.disconnect();
    };
  }

  function init() {
    const stage = document.querySelector(".pf-sphere-stage");
    const list = document.querySelector(".pf-paper-list");
    if (current && current.stage === stage && stage && stage.isConnected) return;
    if (current) current.destroy();
    current = null;
    if (!stage || !list) return;
    const events = new AbortController();
    const searchTag = initList(list, events.signal);
    const cleanup = initSphere(stage.closest(".pf-sphere"), searchTag, events.signal);
    current = { stage, destroy() { events.abort(); cleanup(); } };
  }
  window[key] = { destroy() {
    bootEvents.abort();
    if (current) current.destroy();
    current = null;
    if (subscription) subscription.unsubscribe();
  } };
  // Material emits after each instant-navigation swap. A single global subscription owns all loops.
  if (typeof document$ !== "undefined" && document$.subscribe) subscription = document$.subscribe(init);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true, signal: bootEvents.signal });
  else init();
})();
