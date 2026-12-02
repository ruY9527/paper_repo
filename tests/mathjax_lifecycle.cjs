const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const source = fs.readFileSync(process.argv[2], "utf8");
const subscribers = new Set();
let root = { isConnected: true };
const document = new EventTarget();
document.readyState = "complete";
document.body = root;
document.querySelector = () => root;
const window = new EventTarget();
const errors = [];
const context = vm.createContext({
  window, document, EventTarget, AbortController, HTMLScriptElement: class {},
  console: { error: (...args) => errors.push(args) },
  document$: { subscribe(callback) {
    subscribers.add(callback); callback();
    return { unsubscribe() { subscribers.delete(callback); } };
  } }
});
const flush = () => new Promise(resolve => setImmediate(resolve));
const navigate = () => [...subscribers].forEach(callback => callback());
(async () => {
  vm.runInContext(source, context);
  assert.equal(window.MathJax.startup.typeset, false);
  assert.equal(subscribers.size, 1);
  // Navigation before the CDN finishes loading must not throw or lose setup.
  navigate();
  let ready;
  let finish;
  let running = 0;
  let maxRunning = 0;
  let renders = 0;
  const startup = new Promise(resolve => ready = resolve);
  Object.assign(window.MathJax, {
    startup: { promise: startup, output: { clearCache() {} } },
    typesetClear() {}, texReset() {},
    typesetPromise() {
      renders++; running++; maxRunning = Math.max(maxRunning, running);
      return new Promise(resolve => { finish = () => { running--; resolve(); }; });
    }
  });
  window.dispatchEvent(new Event("load"));
  await flush();
  assert.equal(renders, 0);
  ready(); await flush();
  assert.equal(renders, 1);
  navigate(); navigate();
  finish(); await flush();
  assert.equal(renders, 1); // repeated events for this page do not clear its CSS
  root.isConnected = false;
  root = { isConnected: true };
  navigate(); await flush();
  assert.equal(renders, 2);
  // A second navigation during rendering queues the replacement page.
  root.isConnected = false;
  root = { isConnected: true };
  navigate();
  finish(); await flush();
  assert.equal(renders, 3);
  finish(); await flush();
  assert.equal(maxRunning, 1);
  vm.runInContext(source, context);
  assert.equal(subscribers.size, 1);
  await flush(); finish(); await flush();
  window.__paperflowMathJax.destroy();
  assert.equal(subscribers.size, 0);
  assert.deepEqual(errors, []);
  console.log("MathJax lifecycle passed: delayed loading, navigation, deduplication, serialization and cleanup.");
})().catch(error => { console.error(error); process.exitCode = 1; });
