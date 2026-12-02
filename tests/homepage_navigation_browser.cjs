/* Exercise real Material instant navigation rather than a simulated DOM swap. */
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const options = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const { chromium } = require(options.playwright);

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: options.browser || undefined });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    // Serve built pages via browser routing: deterministic and usable offline.
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      if (url.origin !== new URL(options.url).origin) return route.abort();
      let relative = decodeURIComponent(url.pathname).replace(/^\/paper_repo\//, "");
      if (!relative || relative.endsWith("/")) relative += "index.html";
      const file = path.resolve(options.site, relative);
      if (!file.startsWith(path.resolve(options.site) + path.sep) || !fs.existsSync(file)) {
        return route.fulfill({ status: 404, body: "Not found" });
      }
      const types = { ".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json", ".xml": "application/xml" };
      await route.fulfill({ path: file, contentType: types[path.extname(file)] || "application/octet-stream" });
    });
    await page.goto(options.url);
    await page.waitForFunction(() => typeof document$ !== "undefined");
    await page.waitForFunction(() => document.querySelectorAll(".pf-sphere-tag").length === 10);
    // Keep a sentinel: a full reload would hide failures in instant-navigation hooks.
    await page.evaluate(() => window.navigationSentinel = "same-document");
    async function restored() {
      await page.waitForFunction(() => document.querySelectorAll(".pf-sphere-tag").length === 10);
      assert.equal(await page.evaluate(() => window.navigationSentinel), "same-document");
      await page.locator('[data-sphere-mode="topics"]').click();
      assert.ok(await page.locator(".pf-sphere-tag").count() > 0);
      await page.locator('[data-sphere-mode="venues"]').click();
      assert.equal(await page.locator(".pf-sphere-tag").count(), 10);
    }
    // Real tag clicks, browser back/forward and the site's home link.
    for (const venue of ["ARXIV", "CVPR"]) {
      await page.locator(`.pf-sphere-tag[href="venues/${venue}-2026/"]`).evaluate(tag => tag.click());
      await page.waitForFunction(() => !document.querySelector(".pf-sphere-stage"));
      await page.goBack();
      await restored();
      await page.goForward();
      await page.waitForFunction(() => !document.querySelector(".pf-sphere-stage"));
      await page.locator('a.md-logo').first().click();
      await restored();
    }
    await page.locator('[data-sphere-mode="topics"]').click();
    await page.locator('.pf-sphere-tag[data-kind="topic"]').first().evaluate(tag => tag.click());
    await page.waitForFunction(() => !document.querySelector(".pf-sphere-stage"));
    await page.goBack();
    await restored();
    assert.deepEqual(errors, []);
    console.log("Real Material navigation passed: venue/topic tags, back, forward, home link, mode switches, no reload or JS errors.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
