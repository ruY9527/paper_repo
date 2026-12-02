/* Browser-level regression assertions, invoked by pytest with isolated temporary files. */
const fs = require("node:fs");
const { pathToFileURL } = require("node:url");
const assert = require("node:assert/strict");
const options = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const { chromium } = require(options.playwright);

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: options.browser || undefined, timeout: 15000 });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.goto(pathToFileURL(options.html).href);
    await page.addStyleTag({ path: options.css });
    await page.evaluate(() => {
      window.subscribers = new Set();
      window.document$ = { subscribe(callback) {
        window.subscribers.add(callback);
        callback();
        return { unsubscribe() { window.subscribers.delete(callback); } };
      } };
      window.emitNavigation = () => [...window.subscribers].forEach(callback => callback());
      window.frameCount = 0;
      window.pendingFrames = new Set();
      const request = window.requestAnimationFrame.bind(window);
      const cancel = window.cancelAnimationFrame.bind(window);
      window.requestAnimationFrame = callback => {
        const id = request(time => { window.pendingFrames.delete(id); window.frameCount++; callback(time); });
        window.pendingFrames.add(id);
        return id;
      };
      window.cancelAnimationFrame = id => { window.pendingFrames.delete(id); cancel(id); };
    });
    await page.addScriptTag({ path: options.js });
    await page.waitForFunction(() => document.querySelectorAll(".pf-sphere-tag").length === 10 && window.frameCount > 2);
    const visible = () => page.locator(".pf-paper-row:not([hidden])").count();
    assert.equal(await visible(), 8);
    assert.match(await page.locator(".pf-sphere-tag").first().getAttribute("style"), /translate3d/);
    assert.equal(await page.locator('.pf-sphere-tag[href="venues/CVPR-2026/"]').count(), 1);
    assert.equal(await page.locator('.pf-sphere-tag.is-empty').count(), 9);
    await page.click('[data-page="next"]');
    assert.match(await page.locator(".pf-pager__info").textContent(), /第 2 \/ 4 页/);
    await page.fill("#pf-search", "keyword0");
    assert.equal(await visible(), 1);
    assert.match(await page.locator(".pf-pager__info").textContent(), /共 1 篇 · 第 1 \/ 1 页/);
    await page.fill("#pf-search", "");
    await page.click('[data-filter="has-code"]');
    assert.equal(await visible(), 2);
    assert.equal(await page.locator('.pf-paper-row:not([hidden])[data-code="yes"]').count(), 2);
    assert.equal(await page.locator('[data-page="next"]').isDisabled(), true);
    await page.fill("#pf-search", "nothing-matches-this");
    assert.equal(await visible(), 0);
    assert.equal(await page.locator(".pf-list-empty").isVisible(), true);
    await page.locator('[data-sphere-mode="topics"]').click();
    assert.equal(await page.locator('.pf-sphere-tag[href="topics/agent/"]').count(), 1);
    await page.locator('button[data-search-tag="shared"]').evaluate(button => button.click());
    assert.equal(await page.inputValue("#pf-search"), "shared");
    assert.match(await page.locator(".pf-pager__info").textContent(), /共 25 篇/);
    assert.equal(await page.locator('[data-filter="all"]').getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator("#pf-search").evaluate(input => document.activeElement === input), true);
    await page.locator('[data-sphere-mode="venues"]').click();
    await page.locator(".pf-sphere-stage").scrollIntoViewIfNeeded();
    await page.evaluate(() => {
      const tag = document.querySelector('.pf-sphere-tag[href="venues/TPAMI-2026/"]');
      tag.dispatchEvent(new PointerEvent("pointerover", { bubbles: true, pointerType: "mouse" }));
    });
    assert.match(await page.locator(".pf-sphere-tooltip").textContent(), /Transactions on Pattern Analysis/);
    await page.waitForTimeout(600);
    const frozen = await page.locator('.pf-sphere-tag[href="venues/TPAMI-2026/"]').getAttribute("style");
    await page.waitForTimeout(150);
    assert.equal(await page.locator('.pf-sphere-tag[href="venues/TPAMI-2026/"]').getAttribute("style"), frozen);
    await page.evaluate(() => {
      document.querySelector(".pf-sphere-cloud").dispatchEvent(new PointerEvent("pointerout", { bubbles: true, pointerType: "mouse" }));
    });
    const rect = await page.locator(".pf-sphere-stage").boundingBox();
    const url = page.url();
    await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2);
    await page.mouse.down();
    await page.mouse.move(rect.x + rect.width / 2 + 75, rect.y + rect.height / 2 + 30, { steps: 8 });
    assert.equal(await page.locator(".pf-sphere-stage.is-dragging").count(), 1);
    await page.mouse.up();
    assert.equal(await page.locator(".pf-sphere-stage.is-dragging").count(), 0);
    assert.equal(page.url(), url); // drag must not activate an underlying venue link
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(120);
    const offscreen = await page.evaluate(() => window.frameCount);
    await page.waitForTimeout(150);
    assert.equal(await page.evaluate(() => window.frameCount), offscreen);
    assert.equal(await page.evaluate(() => window.pendingFrames.size), 0);
    await page.locator(".pf-sphere-stage").scrollIntoViewIfNeeded();
    await page.waitForFunction(count => window.frameCount > count, offscreen);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.waitForTimeout(100);
    assert.equal(await page.locator(".pf-sphere-cloud").evaluate(cloud => getComputedStyle(cloud).display), "flex");
    assert.equal(await page.locator(".pf-sphere-tag").first().evaluate(tag => tag.style.transform), "");
    assert.equal(await page.evaluate(() => window.pendingFrames.size), 0);
    // Mode switching remains usable in the static accessibility fallback.
    await page.locator('[data-sphere-mode="topics"]').click();
    await page.locator('button[data-search-tag="shared"]').click();
    assert.equal(await page.inputValue("#pf-search"), "shared");
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const markup = await page.locator("body").innerHTML();
    await page.evaluate(() => { document.body.innerHTML = "<main>Other page</main>"; window.emitNavigation(); });
    assert.equal(await page.evaluate(() => window.pendingFrames.size), 0);
    await page.evaluate(html => { document.body.innerHTML = html; window.emitNavigation(); window.emitNavigation(); }, markup);
    assert.equal(await page.locator(".pf-sphere-tag").count(), 10);
    assert.equal(await page.evaluate(() => window.subscribers.size), 1);
    await page.addScriptTag({ path: options.js }); // repeated script execution must also clean up
    assert.equal(await page.locator(".pf-sphere-tag").count(), 10);
    assert.equal(await page.evaluate(() => window.subscribers.size), 1);
    assert.ok(await page.evaluate(() => window.pendingFrames.size <= 1));
    // Narrow screen layout and static cloud should remain inside the viewport.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    assert.equal(await page.locator(".pf-sphere-stage").evaluate(stage => Math.round(stage.getBoundingClientRect().height)), 300);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    await page.locator('[data-sphere-mode="venues"]').click();
    await page.evaluate(() => document.body.dataset.mdColorScheme = "slate");
    await page.waitForTimeout(250);
    assert.equal(await page.locator(".pf-sphere-tag.is-empty").first().evaluate(tag => getComputedStyle(tag).backgroundColor), "rgb(17, 24, 39)");
    await page.screenshot({ path: options.screenshot, fullPage: true });
    assert.deepEqual(errors, []);
    console.log("Browser assertions passed: pagination/search, tags, hover/drag, offscreen pause, reduced motion, instant navigation, mobile layout.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
