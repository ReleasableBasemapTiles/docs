#!/usr/bin/env node
// Check the tabs in the built site's pages, in a browser.
//
//     node scripts/check_tabs.mjs [site]
//
// Serves site/ from this machine and opens its pages with tabs in headless
// Chromium. Nothing is requested from anywhere else. It uses the Playwright
// and Chromium of the feature guide's renderer, which the render step needs:
//
//     (cd .sources/RBT-Public/feature-guide && npm ci && npx playwright install chromium)
//
// It checks docs/assets/tab-line.js. The face the chosen tab's label is drawn
// in, IBM Plex Sans 500, is held back until the theme has drawn the line under
// that tab, and once the face is in, the line must match the label. Each such
// case also runs with tab-line.js blocked, where the line must still be wrong,
// so a pass is not for want of the problem. And the tabs must do the same with
// and without the script: pressing them, linked tabs, a remembered tab and
// instant navigation, normally and with every form input disabled. With
// scripting off, the theme's labels must switch the tabs as they always have.
// Exits with status 1 if a check fails.

import { createServer } from "node:http";
import { readFile, readdir, stat } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(fileURLToPath(new URL("..", import.meta.url)));
const GUIDE = path.join(ROOT, ".sources", "RBT-Public", "feature-guide");
const SITE = path.resolve(process.argv[2] ?? path.join(ROOT, "site"));
const FACE = /\/ibm-plex-sans-latin-500-normal\.woff2$/; // the tab labels' face
const SCRIPT = /\/assets\/tab-line\.js$/;
const TYPES = {
  ".css": "text/css",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".json": "application/json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".xml": "application/xml",
};

function quit(message) {
  console.error(`error: ${message}`);
  process.exit(1);
}

const failures = [];
let checks = 0;
function check(ok, what, detail = "") {
  checks++;
  if (!ok) failures.push(detail ? `${what}: ${detail}` : what);
  return ok;
}

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function until(test, what, ms = 15000) {
  for (const end = Date.now() + ms; !test(); await sleep(50)) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
  }
}

// --- the site and its pages ---------------------------------------------------

// site/ over HTTP as GitHub Pages serves it: a folder's index.html for the folder.
function serve() {
  const server = createServer(async (request, response) => {
    let file = path.join(SITE, decodeURIComponent(new URL(request.url, "http://localhost").pathname));
    try {
      if (!file.startsWith(SITE + path.sep)) throw new Error("outside the site");
      if ((await stat(file)).isDirectory()) file = path.join(file, "index.html");
      const body = await readFile(file);
      response.writeHead(200, { "content-type": TYPES[path.extname(file)] ?? "application/octet-stream" });
      response.end(body);
    } catch {
      response.writeHead(404, { "content-type": TYPES[".html"] });
      response.end(await readFile(path.join(SITE, "404.html")).catch(() => "not found"));
    }
  });
  return new Promise(resolve => server.listen(0, "127.0.0.1", () => resolve(server)));
}

// Every built page with tabs: its address and how many tab sets it has.
async function pagesWithTabs() {
  const pages = [];
  for (const file of await readdir(SITE, { recursive: true })) {
    if (path.basename(file) !== "index.html") continue;
    const sets = (await readFile(path.join(SITE, file), "utf8")).split('class="tabbed-set').length - 1;
    if (!sets) continue;
    const folder = path.dirname(file).split(path.sep).join("/");
    pages.push({ address: folder === "." ? "/" : `/${folder}/`, sets });
  }
  return pages.sort((a, b) => a.address.localeCompare(b.address));
}

// --- a page in the browser ----------------------------------------------------

// A fresh browser context, so nothing is cached or stored from another case.
//   script    false blocks tab-line.js: the site as it was without it
//   hold      font files to hold back until held.release()
//   store     a [key, value] to put in localStorage first
//   disabled  every input, select and textarea is kept disabled, as on a
//             network whose isolation service refuses form inputs
async function open(browser, origin, options = {}) {
  const { script = true, width = 1440, scheme = "light", hold = null, store = null, disabled = false, js = true } = options;
  const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme, javaScriptEnabled: js });
  const held = {
    routes: [],
    released: false,
    scripts: 0,
    release() {
      this.released = true;
      for (const route of this.routes.splice(0)) route.continue().catch(() => {});
    },
  };
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (SCRIPT.test(url.pathname)) {
      held.scripts++;
      if (!script) return route.abort();
    }
    if (hold?.test(url.pathname) && !held.released) return void held.routes.push(route);
    return route.continue();
  });
  // How many listeners wait for fonts to finish loading.
  await context.addInitScript(() => {
    window.__rbtFontListeners = 0;
    const add = document.fonts.addEventListener.bind(document.fonts);
    document.fonts.addEventListener = (type, ...rest) => {
      if (type === "loadingdone") window.__rbtFontListeners++;
      return add(type, ...rest);
    };
  });
  if (store) await context.addInitScript(([key, value]) => localStorage.setItem(key, value), store);
  if (disabled) {
    await context.addInitScript(() => {
      const off = () => document.querySelectorAll("input, select, textarea").forEach(input => { input.disabled = true; });
      new MutationObserver(off).observe(document, { childList: true, subtree: true });
    });
  }
  const page = await context.newPage();
  page.on("pageerror", error => check(false, `script error on ${new URL(page.url()).pathname}`, error.message));
  return { context, page, held };
}

// Each tab set as the page has it: the chosen label, and the line under it.
function snap() {
  return [...document.querySelectorAll(".tabbed-set")].map(set => {
    const label = set.querySelector(":scope > input:checked")?.labels[0] ?? null;
    const labels = set.querySelector(":scope > .tabbed-labels");
    return {
      chosen: label?.htmlFor ?? null,
      shown: Boolean(label?.getClientRects().length),
      width: label?.getBoundingClientRect().width ?? null,
      left: label?.offsetLeft ?? null,
      x: set.style.getPropertyValue("--md-indicator-x"),
      w: set.style.getPropertyValue("--md-indicator-width"),
      drawn: labels ? getComputedStyle(labels, "::before").width : null,
    };
  });
}

const off = set => Math.abs(set.width - parseFloat(set.w)) > 1 || parseFloat(set.x) !== set.left;

// The line under the chosen tab of each set that shows is that tab's label.
function matches(sets, what) {
  const shown = sets.filter(set => set.shown);
  if (!check(shown.length > 0, what, "no tab set shows")) return;
  shown.forEach((set, i) => check(
    !off(set) && Math.abs(set.width - parseFloat(set.drawn)) <= 1,
    what,
    `set ${i + 1}: label ${set.width.toFixed(2)}px wide at ${set.left}px, line ${set.w} (drawn ${set.drawn}) at ${set.x}`,
  ));
}

// Once the theme has drawn the line under each tab set that shows.
function drawn(page) {
  return page.waitForFunction(() => {
    const shown = [...document.querySelectorAll(".tabbed-set")]
      .filter(set => set.querySelector(":scope > input:checked")?.labels[0]?.getClientRects().length);
    return shown.length > 0 && shown.every(set => set.style.getPropertyValue("--md-indicator-width"));
  });
}

// Once every font but the held one is in, and the theme has measured again
// for those: they change the height of the text in a tab set, which makes the
// theme measure the line again. Let through before then, the held face would
// arrive in time for that measurement, and the line would come out right
// without tab-line.js.
async function onlyHeldToCome(page, held) {
  await until(() => held.routes.length > 0, "the request for the tab labels' face");
  await page.waitForFunction(count => [...document.fonts].filter(face => face.status === "loading").length <= count, held.routes.length);
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await sleep(300);
}

// Once the fonts are in and the line has finished moving (the theme's
// transition takes 250ms).
async function settle(page) {
  await page.evaluate(() => document.fonts.ready.then(() => new Promise(requestAnimationFrame)));
  await sleep(600);
}

// Instant navigation changes the address of the same document, whose load
// event may still wait for a font held back.
const SAME = { waitUntil: "commit" };

// Follow a link on the page, which the theme's instant navigation takes.
async function follow(page, origin, address) {
  await page.evaluate(want => {
    const link = [...document.querySelectorAll("a[href]")].find(a => a.href === want);
    if (!link) throw new Error(`no link to ${new URL(want).pathname} on ${location.pathname}`);
    link.click();
  }, origin + address);
  await page.waitForURL(url => url.pathname === address, SAME);
}

// Once the address has stopped changing. The theme writes the heading in view
// into the address 250ms after the page stops scrolling (navigation.tracking).
async function addressStill(page, quiet = 600, ms = 5000) {
  let last = await page.evaluate(() => location.href);
  let since = Date.now();
  for (const end = Date.now() + ms; Date.now() - since < quiet && Date.now() < end;) {
    await sleep(100);
    const now = await page.evaluate(() => location.href);
    if (now !== last) [last, since] = [now, Date.now()];
  }
}

// A press with the pointer in the middle of a tab's label, as a reader's
// would be: scrolled to, then pressed. Returns the label's text. tab -1 is the
// last. The press waits for the address to settle after the scroll: the theme
// and the press both write the address, and without the wait, which comes
// last depends on how fast the machine is.
async function press(page, set, tab) {
  const labels = page.locator(".tabbed-set >> visible=true").nth(set).locator(":scope > .tabbed-labels > label");
  const label = tab < 0 ? labels.last() : labels.nth(tab);
  await label.evaluate(element => element.scrollIntoView({ block: "center", behavior: "instant" }));
  await addressStill(page);
  const box = await label.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  return (await label.textContent()).trim();
}

// How many tab sets have a label of this text, and whether each has it chosen.
function chosenEverywhere(text) {
  const sets = [...document.querySelectorAll(".tabbed-set")]
    .map(set => [...set.querySelectorAll(":scope > .tabbed-labels > label")].find(label => label.textContent.trim() === text))
    .filter(Boolean);
  return { sets: sets.length, chosen: sets.every(label => label.control?.checked) };
}

// --- the cases ------------------------------------------------------------------

// The cases where the line was still wrong without tab-line.js once the face
// was in. At least one is needed, or the run cannot tell whether the script
// works: a short label can be within 1px in the fallback font.
const visible = [];

// Without tab-line.js, the theme must not measure the line again when the
// face arrives: that is the problem the script is for.
function control(before, after, what) {
  const sets = after.map((set, i) => [before[i], set]).filter(([, set]) => set.shown);
  check(sets.every(([was, now]) => was.x === now.x && was.w === now.w), what,
    "without tab-line.js the theme measured the line again once the face was in "
    + `(${sets.map(([was, now]) => `${was.w} at ${was.x} to ${now.w} at ${now.x}`).join(", ")}), so this case no `
    + "longer tests tab-line.js. If a Zensical update did that, tab-line.js may no longer be needed");
  if (sets.some(([, now]) => off(now))) visible.push(what);
}

// The tab labels' face arrives after the theme has drawn the line.
async function lateFace(browser, origin, address, options, what) {
  const before = {};
  const after = {};
  for (const script of [false, true]) {
    const { context, page, held } = await open(browser, origin, { ...options, script, hold: FACE });
    try {
      await page.goto(origin + address, { waitUntil: "domcontentloaded" });
      await drawn(page);
      await onlyHeldToCome(page, held);
      before[script] = await page.evaluate(snap);
      held.release();
      await settle(page);
      after[script] = await page.evaluate(snap);
    } finally {
      await context.close();
    }
  }
  control(before[false], after[false], what);
  matches(after[true], what);
  return after[true];
}

// The tab chosen on one visit is chosen on the next, in a new browser.
async function rememberedTab(browser, origin, address) {
  const { context, page } = await open(browser, origin);
  let store, text;
  try {
    await page.goto(origin + address, { waitUntil: "load" });
    text = await press(page, 0, -1);
    await sleep(500);
    store = await page.evaluate(() => Object.entries(localStorage).find(([key]) => key.endsWith("__tabs")));
  } finally {
    await context.close();
  }
  if (!check(Boolean(store), "remembered tab", "pressing a tab stored nothing")) return;
  const sets = await lateFace(browser, origin, address, { store }, `late face, remembered tab "${text}"`);
  check(sets.some(set => set.shown && set.left > 0), `late face, remembered tab "${text}"`, "the chosen tab is not the first");
}

// tab-line.js puts both properties right when fonts finish loading.
async function direct(browser, origin, address) {
  for (const script of [false, true]) {
    const { context, page } = await open(browser, origin, { script });
    try {
      await page.goto(origin + address, { waitUntil: "load" });
      await press(page, 0, -1);
      await settle(page);
      await page.evaluate(() => {
        for (const set of document.querySelectorAll(".tabbed-set")) {
          set.style.setProperty("--md-indicator-x", "999px");
          set.style.setProperty("--md-indicator-width", "1px");
        }
        document.fonts.dispatchEvent(new Event("loadingdone"));
      });
      await sleep(600);
      const sets = await page.evaluate(snap);
      if (script) matches(sets, "wrong values, then loadingdone");
      else check(sets.every(set => set.x === "999px"), "wrong values, then loadingdone", "without tab-line.js they should stay");
    } finally {
      await context.close();
    }
  }
}

// The face is still on its way when instant navigation brings in a page with tabs.
async function instant(browser, origin, from, address) {
  const listeners = {};
  for (const script of [false, true]) {
    const { context, page, held } = await open(browser, origin, { script, hold: FACE });
    try {
      await page.goto(origin + from, { waitUntil: "domcontentloaded" });
      await page.waitForFunction(() => document.querySelector(".rbt-press")); // the page's scripts have run
      await page.evaluate(() => { window.__rbtSamePage = true; });
      await follow(page, origin, address);
      await drawn(page);
      await onlyHeldToCome(page, held);
      const before = await page.evaluate(snap);
      held.release();
      await settle(page);
      const sets = await page.evaluate(snap);
      check(await page.evaluate(() => window.__rbtSamePage === true), "instant navigation", "the page was loaded again, not swapped in");
      if (script) matches(sets, "late face, instant navigation");
      else control(before, sets, "late face, instant navigation");
      await page.goBack(SAME);
      await page.waitForURL(url => url.pathname === from, SAME);
      await page.goForward(SAME);
      await page.waitForURL(url => url.pathname === address, SAME);
      await drawn(page);
      await settle(page);
      if (script) matches(await page.evaluate(snap), "instant navigation back and forward");
      listeners[script] = await page.evaluate(() => window.__rbtFontListeners);
    } finally {
      await context.close();
    }
  }
  check(listeners[true] - listeners[false] === 1, "instant navigation",
    `tab-line.js should add one loadingdone listener for every page, not ${listeners[true] - listeners[false]}`);
}

// Pressing tabs does the same with and without tab-line.js.
async function behaves(browser, origin, address, next, disabled) {
  const mode = disabled ? "with every input disabled" : "normally";
  const runs = {};
  for (const script of [false, true]) {
    const { context, page } = await open(browser, origin, { script, disabled });
    const steps = (runs[script] = []);
    const step = async (name, pressed) => {
      await settle(page);
      const sets = await page.evaluate(snap);
      const state = await page.evaluate(() => ({
        address: location.pathname + location.hash,
        stored: Object.entries(localStorage).filter(([key]) => key.endsWith("__tabs")).map(([, value]) => value),
        enabled: document.querySelectorAll("input:enabled, select:enabled, textarea:enabled").length,
      }));
      steps.push({ name, pressed, chosen: sets.map(set => [set.chosen, set.shown]), lines: sets.map(set => [set.x, set.w]), ...state });
      if (script) matches(sets, `${mode}, ${name}`);
      if (disabled) check(state.enabled === 0, `${mode}, ${name}`, `${state.enabled} form inputs are enabled`);
    };
    try {
      await page.goto(origin + address, { waitUntil: "load" });
      await step("opened", false);

      // The buttons buttons.js lays over the tab labels: on top, and no bigger.
      const labels = await page.evaluate(() => [...document.querySelectorAll(".tabbed-labels > label")]
        .filter(label => label.getClientRects().length)
        .map(label => {
          const box = label.getBoundingClientRect();
          const button = label.querySelector(".rbt-press");
          const inner = button?.getBoundingClientRect();
          const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
          return {
            top: box.top < 0 || box.bottom > innerHeight || top === button,
            fits: Boolean(inner) && inner.width <= box.width + 0.5 && inner.height <= box.height + 0.5,
          };
        }));
      check(labels.length > 0 && labels.every(label => label.top && label.fits), `${mode}, the buttons over the tab labels`,
        "each must be the top element at its label's middle and no bigger than its label");

      const second = await press(page, 0, 1);
      await step(`pressed "${second}"`, true);
      const linked = await page.evaluate(chosenEverywhere, second);
      check(linked.sets > 1 && linked.chosen, `${mode}, linked tabs`, `"${second}" chosen in every set that has it: ${JSON.stringify(linked)}`);
      const sets = await page.locator(".tabbed-set >> visible=true").count();
      await step(`pressed "${await press(page, sets - 1, -1)}" in the last set`, true);
      await step(`pressed "${await press(page, 0, 0)}"`, true);
      const last = await press(page, 0, -1);
      await step(`pressed "${last}"`, true);

      await page.reload({ waitUntil: "load" });
      await step("reloaded", false);
      check((await page.evaluate(chosenEverywhere, last)).chosen, `${mode}, remembered tab after a reload`, `"${last}"`);

      await page.evaluate(() => { window.__rbtSamePage = true; });
      await follow(page, origin, next);
      await step(`went to ${next}`, false);
      check(await page.evaluate(() => window.__rbtSamePage === true), `${mode}, instant navigation`, "the page was loaded again, not swapped in");
      check((await page.evaluate(chosenEverywhere, last)).chosen, `${mode}, remembered tab on another page`, `"${last}"`);
      await step(`pressed "${await press(page, 0, 1)}" there`, true);

      await page.goBack(SAME);
      await page.waitForURL(url => url.pathname === address, SAME);
      await step("went back", false);

      if (!disabled) {
        // The theme's own control, from the keyboard.
        await page.locator(".tabbed-set >> visible=true").first().locator(":scope > input:checked").focus();
        await page.keyboard.press("ArrowRight");
        await step("arrow key", true);
      }
    } finally {
      await context.close();
    }
  }
  const [was, now] = [runs[false], runs[true]];
  const state = s => JSON.stringify([s.name, s.chosen, s.address, s.stored]);
  was.forEach((s, i) => check(now[i] && state(s) === state(now[i]), `${mode}, ${s.name}`,
    "the chosen tabs, the address and the remembered tabs should be the same with and without tab-line.js: "
    + `without it ${state(s)}, with it ${now[i] ? state(now[i]) : "no such step"}`));
  // Where the theme has just measured, in both runs, the lines agree as well.
  was.forEach((s, i) => s.pressed && check(JSON.stringify(s.lines) === JSON.stringify(now[i]?.lines), `${mode}, ${s.name}`,
    "the lines should be the same with and without tab-line.js"));
}

// With scripting off, the theme's labels switch the tabs and nothing of this
// site's scripts is fetched.
async function noScript(browser, origin, address) {
  const { context, page, held } = await open(browser, origin, { js: false });
  try {
    await page.goto(origin + address, { waitUntil: "load" });
    const set = page.locator(".tabbed-set >> visible=true").first();
    await set.locator(":scope > .tabbed-labels > label").nth(1).click();
    const state = await set.evaluate(set => ({
      second: set.querySelector(":scope > input:checked") === set.querySelectorAll(":scope > input")[1],
      shows: [...set.querySelectorAll(":scope > .tabbed-content > .tabbed-block")].map(block => getComputedStyle(block).display !== "none"),
    }));
    check(state.second && state.shows[1] && !state.shows[0], "scripting off", `the second label should switch to its tab: ${JSON.stringify(state)}`);
    check(held.scripts === 0 && !(await page.evaluate(() => document.querySelector(".rbt-press, .tabbed-set[style]"))),
      "scripting off", "no script of this site should run");
  } finally {
    await context.close();
  }
}

// --- the run --------------------------------------------------------------------

let chromium;
try {
  ({ chromium } = createRequire(path.join(GUIDE, "package.json"))("playwright"));
} catch {
  quit("this check uses the feature guide's Playwright, which is not installed. Run:\n"
    + "  (cd .sources/RBT-Public/feature-guide && npm ci && npx playwright install chromium)");
}
const shown = process.argv[2] ?? "site";
await stat(path.join(SITE, "index.html")).catch(() => quit(`${shown} has no index.html. Run: zensical build`));

const pages = await pagesWithTabs();
const features = pages.filter(page => /^\/feature-guide\/features\/[^/]+\/$/.test(page.address));
const feature = features.find(page => page.sets > 1);
const next = features.find(page => page !== feature);
if (!feature || !next) {
  quit(`${shown} has no feature page with two or more tab sets and another with tabs, which this check needs. `
    + "If the feature guide no longer uses tabs, this check and docs/assets/tab-line.js may no longer be needed.");
}
const others = pages.filter(page => !page.address.startsWith("/feature-guide/")).slice(0, 1);

const server = await serve();
const origin = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch().catch(error => quit(`could not start Chromium: ${error.message.split("\n")[0]}. Run:\n`
  + "  (cd .sources/RBT-Public/feature-guide && npx playwright install chromium)"));

async function run(name, body) {
  try {
    await body();
  } catch (error) {
    check(false, name, error.message.split("\n")[0]);
  }
}

try {
  for (const { address } of [feature, ...others]) {
    for (const width of [1440, 390]) {
      for (const scheme of ["light", "dark"]) {
        const what = `late face, ${address} at ${width}px, ${scheme}`;
        await run(what, () => lateFace(browser, origin, address, { width, scheme }, what));
      }
    }
  }
  await run("remembered tab", () => rememberedTab(browser, origin, feature.address));
  await run("wrong values, then loadingdone", () => direct(browser, origin, feature.address));
  await run("instant navigation", () => instant(browser, origin, "/feature-guide/features/", feature.address));
  await run("pressing tabs normally", () => behaves(browser, origin, feature.address, next.address, false));
  await run("pressing tabs with every input disabled", () => behaves(browser, origin, feature.address, next.address, true));
  await run("scripting off", () => noScript(browser, origin, feature.address));
} finally {
  await browser.close();
  server.close();
}
check(visible.length > 0, "late face",
  "in no case was the line still wrong without tab-line.js once the face was in, so this run cannot tell whether "
  + "tab-line.js works: the fallback font may draw the tab labels as wide as IBM Plex Sans here");

const where = [feature, next, ...others].map(page => page.address).join(", ");
if (failures.length) {
  console.log(failures.join("\n"));
  quit(`${failures.length} of ${checks} tab checks failed, on ${where}`);
}
console.log(`checked the tabs on ${where}: ${checks} checks passed`);
