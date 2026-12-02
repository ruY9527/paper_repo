/* MathJax 3 + Arithmatex, including Material's instant navigation. */
(() => {
  "use strict";
  const key = "__paperflowMathJax";
  if (window[key]) window[key].destroy();
  const events = new AbortController();
  let subscription = null;
  let queue = Promise.resolve();
  let destroyed = false;
  let renderedRoot = null;

  if (!window.MathJax || !window.MathJax.typesetPromise) {
    window.MathJax = {
      tex: {
        inlineMath: [["\\(", "\\)"]],
        displayMath: [["\\[", "\\]"]],
        processEscapes: true,
        processEnvironments: true
      },
      options: { ignoreHtmlClass: ".*|", processHtmlClass: "arithmatex" },
      startup: { typeset: false }
    };
  }

  function render() {
    const math = window.MathJax;
    if (destroyed || !math || !math.typesetPromise || !math.startup) return;
    // Navigation can overlap font loading/typesetting. Serialize work and always
    // use the current document, rather than retaining a page that was replaced.
    queue = queue.then(() => math.startup.promise).then(() => {
      if (destroyed) return;
      const root = document.querySelector('[data-md-component="container"]') || document.body;
      if (root === renderedRoot) return;
      math.typesetClear();
      math.texReset();
      if (math.startup.output) math.startup.output.clearCache();
      return math.typesetPromise().then(() => {
        renderedRoot = root.isConnected ? root : null;
      });
    }).catch(error => console.error("PaperFlow math typesetting failed:", error));
  }
  window[key] = { destroy() {
    destroyed = true;
    events.abort();
    if (subscription) subscription.unsubscribe();
  } };
  // Extra scripts follow Material's bundle; the renderer follows this config.
  if (typeof document$ !== "undefined" && document$.subscribe) subscription = document$.subscribe(render);
  document.addEventListener("load", event => {
    if (event.target instanceof HTMLScriptElement && /(?:mathjax|tex-mml|tex-chtml)/i.test(event.target.src)) render();
  }, { capture: true, signal: events.signal });
  window.addEventListener("load", render, { once: true, signal: events.signal });
  if (document.readyState !== "loading") render();
  else document.addEventListener("DOMContentLoaded", render, { once: true, signal: events.signal });
})();
