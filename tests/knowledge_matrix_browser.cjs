/* Exercise the built site with Material's real instant-navigation bundle. */
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const options = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const { chromium } = require(options.playwright);
const origin = "https://paperflow.test";

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: options.browser || undefined });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      let relative = decodeURIComponent(url.pathname).replace(/^\/paper_repo\//, "");
      if (!relative || relative.endsWith("/")) relative += "index.html";
      const file = path.resolve(options.site, relative);
      if (!file.startsWith(path.resolve(options.site) + path.sep) || !fs.existsSync(file)) return route.fulfill({ status: 404, body: "Not found" });
      const types = { ".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".xml": "application/xml", ".json": "application/json" };
      return route.fulfill({ path: file, contentType: types[path.extname(file)] || "application/octet-stream" });
    });
    await page.goto(origin + "/paper_repo/matrix/sota-2026/");
    await page.waitForFunction(() => Boolean(window.__paperflowMatrixUI));
    await page.evaluate(() => window.matrixNavigationSentinel = "same-document");
    const cards = page.locator(".pf-matrix-card:not([hidden])");
    assert.equal(await cards.count(), 6);
    await page.fill("#pf-matrix-search", "Robot Control");
    assert.equal(await cards.count(), 1);
    await page.click('[data-matrix-view="table"]');
    assert.equal(await page.locator('[data-matrix-table]').isVisible(), true);
    assert.equal(await page.locator('[data-matrix-row]:not([hidden])').count(), 1);
    await page.fill("#pf-matrix-search", "");
    await page.click('[data-matrix-filter="agent"]');
    assert.equal(await page.locator('[data-matrix-row]:not([hidden])').count(), 1);
    await page.fill("#pf-matrix-search", "never-matches-anything");
    assert.equal(await page.locator("[data-matrix-empty]").isVisible(), true);
    await page.fill("#pf-matrix-search", "");
    await page.click('[data-matrix-filter="all"]');
    await page.click('[data-matrix-view="cards"]');
    const pick = i => page.locator(`.pf-matrix-card [data-compare-key="matrix_p${i}"]`);
    await pick(0).check();
    assert.equal(await page.locator("[data-compare-start]").isDisabled(), true);
    for (const i of [1, 2, 3]) await pick(i).check();
    assert.equal(await pick(4).isDisabled(), true);
    assert.equal(await page.locator('[data-matrix-row] input:checked').count(), 4);
    await page.locator("[data-compare-start]").click();
    assert.equal(await page.locator("dialog").evaluate(el => el.open), true);
    assert.equal(await page.locator("[data-compare-table] thead th").count(), 5);
    assert.equal(await page.locator("[data-compare-table] tbody tr").count(), 6);
    assert.match(await page.locator("[data-compare-table]").textContent(), /CompleteBenchmarkIdentifier/);
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("dialog").evaluate(el => el.open), false);
    assert.equal(await page.locator("[data-compare-start]").evaluate(el => document.activeElement === el), true);
    await pick(0).uncheck();
    assert.equal(await pick(4).isDisabled(), false);
    await page.locator("[data-compare-clear]").click();
    assert.equal(await page.locator("[data-compare-bar]").isVisible(), false);
    await page.click('[data-matrix-view="table"]');
    for (const i of [0, 1]) await page.locator(`[data-matrix-row] [data-compare-key="matrix_p${i}"]`).check();
    assert.equal(await pick(0).isChecked(), true);
    await page.locator("[data-compare-start]").click();
    await page.mouse.click(1, 1);
    assert.equal(await page.locator("dialog").evaluate(el => el.open), false);
    await page.locator('[data-matrix-view="cards"]').click();
    await page.locator('.pf-matrix-card details').first().locator('summary').click();
    assert.equal(await page.locator('.pf-matrix-card details').first().getAttribute('open'), "");
    await page.screenshot({ path: path.join(options.output, "matrix-desktop.png"), fullPage: true });

    // Follow a real note link and browser-back: relative paths must work after build.
    const note = page.locator('.pf-matrix-card [data-compare-title] a').first();
    await note.click();
    await page.waitForFunction(() => !document.querySelector("[data-matrix-page]"));
    assert.ok(page.url().includes("/papers/2026/arXiv/"));
    await page.goBack();
    await page.waitForFunction(() => document.querySelectorAll(".pf-matrix-card").length === 6);
    assert.equal(await page.evaluate(() => window.matrixNavigationSentinel), "same-document");
    await page.locator('.pf-matrix-related a').click();
    await page.waitForFunction(() => document.querySelectorAll(".pf-repo-card").length === 5);
    assert.equal(await page.evaluate(() => window.matrixNavigationSentinel), "same-document");
    assert.equal(await page.locator('.pf-repo-card button[data-clone]').count(), 3);
    await page.click('[data-matrix-filter="project"]');
    assert.equal(await page.locator('.pf-repo-card:not([hidden])').count(), 1);
    assert.equal(await page.locator('.pf-repo-card:not([hidden]) button[data-clone]').count(), 0);
    await page.click('[data-matrix-filter="huggingface"]');
    assert.equal(await page.locator('.pf-repo-card:not([hidden])').count(), 1);
    await page.click('[data-matrix-filter="all"]');
    await page.fill("#pf-repo-search", "alpha");
    assert.equal(await page.locator('.pf-repo-card:not([hidden])').count(), 1);
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
      writeText: async text => { window.copiedCommand = text; }
    } }));
    const copy = page.locator('.pf-repo-card:not([hidden]) button[data-clone]');
    await copy.click();
    await page.waitForFunction(() => window.copiedCommand);
    assert.equal(await page.evaluate(() => window.copiedCommand), "git clone https://github.com/team/alpha.git");
    assert.equal(await copy.textContent(), "✓ 已复制");
    // Exercise both unavailable-API fallback and a real failure message.
    await page.evaluate(() => {
      Object.defineProperty(navigator, "clipboard", { configurable: true, value: undefined });
      document.execCommand = command => command === "copy";
    });
    await copy.click();
    assert.equal(await copy.textContent(), "✓ 已复制");
    await page.evaluate(() => { document.execCommand = () => false; });
    await copy.click();
    assert.equal(await copy.textContent(), "复制失败，请重试");
    await page.fill("#pf-repo-search", "");
    await page.evaluate(() => { document.body.dataset.mdColorScheme = "slate"; });
    assert.equal(await page.locator('.pf-repo-card').first().evaluate(el => getComputedStyle(el).backgroundColor), "rgb(17, 24, 39)");
    await page.waitForFunction(() => getComputedStyle(document.querySelector('.pf-repo-card h2 a')).color === "rgb(241, 245, 249)");
    await page.screenshot({ path: path.join(options.output, "repos-dark.png"), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    const mobileLayout = await page.evaluate(() => ({
      viewport: innerWidth, width: document.documentElement.scrollWidth,
      overflow: [...document.querySelectorAll("body *")].filter(el => {
        const rect = el.getBoundingClientRect();
        return rect.width && rect.right > innerWidth + 1;
      }).slice(0, 12).map(el => ({ tag: el.tagName, class: el.className, width: el.getBoundingClientRect().width }))
    }));
    assert.ok(mobileLayout.width <= mobileLayout.viewport, JSON.stringify(mobileLayout));
    assert.equal(await page.locator('.pf-repo-grid').evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length), 1);
    await page.screenshot({ path: path.join(options.output, "repos-mobile.png"), fullPage: true });
    await page.goBack();
    await page.waitForFunction(() => document.querySelectorAll(".pf-matrix-card").length === 6);
    await page.fill("#pf-matrix-search", "Robot Control");
    assert.equal(await cards.count(), 1);
    // Re-execution should replace listeners rather than stack them.
    await page.addScriptTag({ path: path.join(options.site, "javascripts/matrix_ui.js") });
    await page.fill("#pf-matrix-search", "");
    await pick(0).check();
    assert.match(await page.locator("[data-compare-count]").textContent(), /已选 1 篇/);
    await pick(1).check();
    await page.locator("[data-compare-start]").click();
    assert.equal(await page.locator("dialog").isVisible(), true);
    await page.screenshot({ path: path.join(options.output, "compare-mobile.png") });
    await page.keyboard.press("Escape");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.locator("[data-compare-start]").click();
    await page.goForward();
    await page.waitForFunction(() => document.querySelectorAll(".pf-repo-card").length === 5);
    assert.equal(await page.evaluate(() => document.documentElement.classList.contains("pf-matrix-dialog-open")), false);
    await page.goBack();
    await page.waitForFunction(() => document.querySelectorAll(".pf-matrix-card").length === 6);
    assert.equal(await page.locator('input[data-compare-key]:checked').count(), 0);
    assert.deepEqual(errors, []);
    console.log("Matrix browser workflows passed: search/domain/views, 2–4 comparisons, ESC/backdrop/focus, real note links, clone/fallback/failure, instant navigation, repeated scripts and mobile/dark layouts.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
