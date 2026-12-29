#!/usr/bin/env node
/**
 * Zero-dependency Node 22 render & contract test suite for custom:aula-smart-card.
 * Verifies syntax, HA getConfigForm/getStubConfig,
 * adaptive 1–4 child layouts (standard, compact, wall_tablet), live hass fallback,
 * interactive progress celebration, and strict XSS escaping.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const SRC_CARD = path.join(
  REPO_ROOT,
  "custom_components",
  "aula_smart",
  "frontend",
  "aula-smart-card.js",
);

// Lightweight Shadow DOM stub supporting querySelectorAll + click dispatch
class FakeShadowRoot {
  constructor() {
    this._html = "";
    this._listeners = [];
    this._cache = new Map();
  }
  get innerHTML() {
    return this._html;
  }
  set innerHTML(val) {
    this._html = String(val ?? "");
    this._listeners = [];
    this._cache = new Map();
  }
  querySelectorAll(selector) {
    if (this._cache.has(selector)) return this._cache.get(selector);
    const matches = [];
    const attrMatch = selector.match(/^\[([a-z0-9-]+)(?:=['"]([^'"]+)['"])?\]$/i);
    if (!attrMatch) return matches;
    const [, attrName, attrVal] = attrMatch;
    const tagRe = /<([a-z0-9-]+)\b([^>]*)>/gi;
    let m;
    while ((m = tagRe.exec(this._html)) !== null) {
      const attrsStr = m[2];
      const valRe = new RegExp(`\\b${attrName}=["']([^"']*)["']`, "i");
      const vmRes = attrsStr.match(valRe);
      if (!vmRes) continue;
      if (attrVal !== undefined && vmRes[1] !== attrVal) continue;
      const el = {
        _attrs: attrsStr,
        getAttribute(name) {
          const r = new RegExp(`\\b${name}=["']([^"']*)["']`, "i");
          const hit = attrsStr.match(r);
          return hit ? hit[1] : null;
        },
        addEventListener(ev, fn) {
          this._handlers = this._handlers || {};
          this._handlers[ev] = this._handlers[ev] || [];
          this._handlers[ev].push(fn);
        },
        click() {
          for (const fn of this._handlers?.click || []) fn();
        },
        dispatch(ev, payload) {
          for (const fn of this._handlers?.[ev] || []) fn(payload);
        },
      };
      matches.push(el);
    }
    this._listeners.push({ selector, matches });
    this._cache.set(selector, matches);
    return matches;
  }
}

class FakeHTMLElement {
  attachShadow() {
    this.shadowRoot = new FakeShadowRoot();
    return this.shadowRoot;
  }
}

function loadCardClass() {
  const registry = new Map();
  const sandbox = {
    HTMLElement: FakeHTMLElement,
    customElements: {
      get: (name) => registry.get(name),
      define: (name, cls) => registry.set(name, cls),
    },
    window: {},
    navigator: { clipboard: { writeText: () => Promise.resolve() } },
    document: {},
    console: { info: () => {}, warn: console.warn, error: console.error },
    FormData,
    setTimeout,
    clearTimeout,
  };
  sandbox.globalThis = sandbox;
  const src = fs.readFileSync(SRC_CARD, "utf8");
  vm.runInNewContext(src, sandbox, { filename: SRC_CARD });
  const CardClass = registry.get("aula-smart-card");
  assert.ok(CardClass, "aula-smart-card custom element was not registered");
  return { CardClass, customCards: sandbox.window.customCards };
}

function collectSchemaFieldNames(schema, out = new Set()) {
  for (const item of schema || []) {
    if (item.name) out.add(item.name);
    if (Array.isArray(item.schema)) collectSchemaFieldNames(item.schema, out);
  }
  return out;
}

function bodyOf(html) {
  const idx = html.indexOf("<ha-card");
  return idx >= 0 ? html.slice(idx) : html;
}

// 1. Syntax & version checks
execFileSync(process.execPath, ["--check", SRC_CARD], { stdio: "pipe" });
const srcBuf = fs.readFileSync(SRC_CARD);
const srcText = srcBuf.toString("utf8");
assert.ok(
  srcText.includes('const CARD_VERSION = "0.6.7";'),
  "CARD_VERSION must be bumped to 0.6.7",
);
const mpMatches = [...srcText.matchAll(/MobilePay Box ([0-9A-Z]{6})/g)].map((m) => m[1]);
assert.ok(
  mpMatches.length > 0 && mpMatches.every((code) => code === "1234AB"),
  `Demo fixture must only use placeholder MobilePay Box 1234AB, found: ${mpMatches.join(", ")}`,
);

const { CardClass, customCards } = loadCardClass();
assert.ok(
  Array.isArray(customCards) &&
    customCards.some((c) => c.type === "aula-smart-card" && c.preview === true),
  "window.customCards entry missing",
);

// 2. getConfigForm() & getStubConfig()
const stub = CardClass.getStubConfig();
assert.equal(stub.title, "Skole & Husk");
assert.equal(stub.layout, "standard");
assert.equal(stub.accent_theme, "auto");
assert.equal(stub.demo_children, 0);
assert.equal(stub.show_status_strip, true);
assert.equal(stub.show_sleep_timeline, true);
assert.equal(stub.show_pack_progress, true);
assert.equal(stub.show_weekplan_tab, true);
assert.equal(stub.show_birthdays_meetings, true);
assert.equal(stub.show_slip_scanner, true);
assert.equal(stub.show_search, true);

const form = CardClass.getConfigForm();
assert.ok(Array.isArray(form.schema) && form.schema.length >= 5, "getConfigForm schema missing");
assert.equal(typeof form.computeLabel, "function");
assert.equal(typeof form.computeHelper, "function");

const fields = collectSchemaFieldNames(form.schema);
const expectedFields = [
  "title",
  "layout",
  "accent_theme",
  "child_filter",
  "demo_children",
  "show_status_strip",
  "show_sleep_timeline",
  "show_pack_progress",
  "show_husk",
  "show_weekplan_tab",
  "show_parent_tasks",
  "show_posts",
  "show_schedule",
  "show_birthdays_meetings",
  "show_slip_scanner",
  "show_search",
  "show_completed",
  "show_refresh_button",
  "husk_entity",
  "tasks_entity",
  "posts_entity",
];
for (const f of expectedFields) {
  assert.ok(fields.has(f), `getConfigForm() missing field: ${f}`);
  assert.ok(form.computeLabel({ name: f }).length > 0, `computeLabel empty for ${f}`);
}

// 3. Matrix render test: demo_children 1..4 × 3 layouts × themes
const layouts = ["standard", "compact", "wall_tablet"];
const themes = ["auto", "nordic_pine", "ocean_slate", "warm_clay"];

for (const count of [1, 2, 3, 4]) {
  for (const layout of layouts) {
    const theme = themes[(count + layouts.indexOf(layout)) % themes.length];
    const card = new CardClass();
    card.setConfig({
      title: `Demo ${count} (${layout})`,
      layout,
      accent_theme: theme,
      demo_children: count,
    });
    const html = card.shadowRoot.innerHTML;
    assert.ok(html.includes(`layout-${layout}`), `Missing layout-${layout}`);
    assert.ok(html.includes(`data-theme="${theme}"`), `Missing theme ${theme}`);
    assert.ok(html.includes("pack-box"), `Missing pack-box for count=${count} ${layout}`);
    assert.ok(html.includes("pack-track"), `Missing pack-track for count=${count} ${layout}`);
    assert.ok(html.includes("schedule-strip"), `Missing schedule-strip for count=${count} ${layout}`);

    if (layout !== "compact") {
      const expectedGrid =
        count === 1
          ? "count-1"
          : count === 2
            ? "count-2"
            : count === 3
              ? "count-3"
              : "count-many";
      assert.ok(
        html.includes(`children-grid ${expectedGrid}`),
        `Expected ${expectedGrid} for demo_children=${count} in ${layout}`,
      );
      assert.ok(
        !html.includes("Viser i morgen"),
        `Child cards must not repeat noisy "Viser i morgen" text (count=${count}, layout=${layout})`,
      );
      if (count === 1) {
        assert.ok(
          !html.includes('class="filter-bar"'),
          "1-child layout must not render redundant child filter pills",
        );
      } else {
        assert.ok(
          html.includes('class="filter-bar"'),
          `${count}-child layout should render child filter pills`,
        );
      }
    } else {
      assert.ok(html.includes("compact-status-strip"), "Compact layout missing status strip");
      assert.ok(html.includes("radar-strip"), "Compact layout missing Ugens Radar micro-chips");
    }

    if (layout === "wall_tablet") {
      assert.ok(html.includes("tablet-grid"), "wall_tablet missing 2-column tablet-grid");
      assert.ok(html.includes("data-action=\"copy-mp\""), "wall_tablet missing MobilePay copy button");
      assert.ok(html.includes("href=\"sms:12345678\""), "wall_tablet missing SMS RSVP link");
      assert.ok(html.includes("Vis ren info"), "wall_tablet missing Silent-Inbox info toggle");
    }
  }
}

// 3b. v0.3.0 HA Sections getGridOptions() has NO fixed rows property (prevents overlap)
for (const layout of layouts) {
  const card = new CardClass();
  card.setConfig({ layout, demo_children: 3 });
  const opts = card.getGridOptions();
  assert.equal("rows" in opts, false, `getGridOptions() for ${layout} must NOT define fixed rows`);
  assert.equal("min_rows" in opts, false, `getGridOptions() for ${layout} must NOT define min_rows`);
  assert.ok(typeof opts.columns === "number" && opts.columns > 0);
  assert.ok(typeof opts.min_columns === "number" && opts.min_columns > 0);
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes(":host { display: block;"), "Missing :host display: block");
  assert.ok(html.includes("ha-card { display: block; height: auto; overflow: hidden;"), "Missing ha-card auto height");
}

// 3c. v0.3.0 3-child zero-orphan CSS & clean 1-line pickup shortening
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 0 });
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: {
          today: "2026-12-10",
          tomorrow: "2026-12-11",
          active_day: "2026-12-11",
          active_day_label: "I morgen",
          children_status: [
            { name: "Barn1", presence_state: "Gået", check_out: "14:14", picked_up_by: "Anders Jensen (Far)", show_tomorrow: true },
            { name: "Barn2", presence_state: "SFO", check_in: "07:55", expected_out: "15:30", show_tomorrow: true },
            { name: "Barn3", presence_state: "Gået", check_out: "14:20", picked_up_short: "Mor", picked_up_by: "Sofie Hansen (Mor)", show_tomorrow: true },
          ],
          items: [],
          active_day_items: [],
        },
      },
    },
  };
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes("children-grid count-3"), "3-child layout should use count-3");
  assert.ok(html.includes(".children-grid.count-3 .child-card:nth-child(3) { grid-column: 1 / -1; }"), "Missing 3rd-child full-width anti-orphan CSS");
  assert.ok(html.includes("Ud 14:14 · Far"), "Client-side pickup shortening failed for 'Anders Jensen (Far)'");
  assert.ok(html.includes("Ud 14:20 · Mor"), "Backend picked_up_short failed for 'Mor'");
  assert.ok(!html.includes("Anders Jensen"), "Long parent name should not clutter checkout line");
  assert.ok(!html.includes("Viser i morgen"), "Repeated 'Viser i morgen' must be removed from child cards");
}

// 3d. v0.3.0 Weekend rollover (backend Monday + client-side Saturday fallback) & Circadian Header
{
  // Backend sends Friday evening rolled to Monday 14/12 + active_lessons
  const cardBackend = new CardClass();
  cardBackend.setConfig({ layout: "standard", demo_children: 0 });
  cardBackend.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "2",
        attributes: {
          today: "2026-12-11",
          tomorrow: "2026-12-12",
          active_day: "2026-12-14",
          active_day_label: "Mandag 14/12",
          is_weekend_rollover: true,
          children_status: [
            { name: "Freja", presence_state: "Gået", check_out: "14:14", picked_up_short: "Far", show_tomorrow: true },
          ],
          active_lessons: {
            Freja: [{ subject: "Svømning", start: "10:00", end: "11:30", note: "Svømmehal" }],
          },
          items: [
            { id: "mon-1", child: "Freja", date: "2026-12-14", type: "husk", title: "Svømmetøj og håndklæde", completed: false },
            { id: "mon-2", child: "Freja", date: "2026-12-14", type: "aendring", completion_kind: "set", title: "Ingen idræt i 2. modul", completed: false },
          ],
          active_day_items: [
            { id: "mon-1", child: "Freja", date: "2026-12-14", type: "husk", title: "Svømmetøj og håndklæde", completed: false },
            { id: "mon-2", child: "Freja", date: "2026-12-14", type: "aendring", completion_kind: "set", title: "Ingen idræt i 2. modul", completed: false },
          ],
        },
      },
    },
  };
  const htmlBe = cardBackend.shadowRoot.innerHTML;
  assert.ok(htmlBe.includes("Fokus: Mandag 14/12"), "Circadian header missing Monday focus pill");
  assert.ok(htmlBe.includes("Uge 50"), "Circadian header missing ISO week 'Uge 50'");
  assert.ok(htmlBe.includes("Weekend-ro"), "Weekend rollover missing calm Weekend-ro badge");
  assert.ok(!htmlBe.includes("Intet at pakke i morgen"), "Must never show depressing 'Intet at pakke i morgen' on weekend");
  assert.ok(bodyOf(htmlBe).includes("Svømning"), "Collapsed Monday schedule summary should mention Svømning");
  const schToggleBe = cardBackend.shadowRoot.querySelectorAll("[data-action='toggle-schedule']");
  assert.equal(schToggleBe.length, 1, "Schedule toggle button missing");
  schToggleBe[0].click();
  assert.ok(bodyOf(cardBackend.shadowRoot.innerHTML).includes("sch-row hl-swim"), "Expanded active_lessons for Monday should render Svømning highlight");
  assert.ok(htmlBe.includes("🏊"), "Contextual BAG_EMOJI should render 🏊 for svømmetøj");

  // Client-side fallback when older backend sends Saturday 2026-12-12 without active_day_label
  const cardFallback = new CardClass();
  cardFallback.setConfig({ layout: "standard", demo_children: 0 });
  cardFallback.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "1",
        attributes: {
          today: "2026-12-11",
          tomorrow: "2026-12-12",
          active_day: "2026-12-12",
          children_status: [{ name: "Freja", show_tomorrow: true }],
          items: [
            { id: "mon-f1", child: "Freja", date: "2026-12-14", type: "tur", title: "Tur til Skovby kirke", completed: false },
          ],
          active_day_items: [],
        },
      },
    },
  };
  const htmlFb = cardFallback.shadowRoot.innerHTML;
  assert.ok(htmlFb.includes("Fokus: Mandag 14/12"), "Client-side weekend fallback must roll Saturday 2026-12-12 to Mandag 14/12");
  assert.ok(htmlFb.includes("Tur til Skovby kirke"), "Client-side weekend fallback should pull Monday items");
  assert.ok(!htmlFb.includes("I morgen (0)"), "Client-side weekend fallback must never show empty 'I morgen (0)'");
}

// 3e. v0.3.0 Parent-Task Spotlight Banner + Click to Switch to Forældre Tab
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 2 });
  const htmlActive = card.shadowRoot.innerHTML;
  assert.ok(htmlActive.includes('class="task-spotlight"'), "Parent-task spotlight must render on non-tasks tab when openTasks > 0");
  assert.ok(htmlActive.includes("2 forældreopgaver"), "Spotlight missing open parent task count");
  assert.ok(htmlActive.includes("Næste:"), "Spotlight missing next task preview");

  const spotBtns = card.shadowRoot.querySelectorAll("[data-action='goto-tasks']");
  assert.equal(spotBtns.length, 1, "Spotlight button missing goto-tasks action");
  spotBtns[0].click();
  assert.equal(card._tab, "tasks", "Clicking spotlight must switch to 'tasks' tab");
  assert.ok(!card.shadowRoot.innerHTML.includes('class="task-spotlight"'), "Spotlight must hide when already on Forældre tab");
}

// 3f. v0.3.0 Day-Grouped Pine-Bar Timeline in Kommende + 3-Way Completion UX (Set pill for aendring)
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 0 });
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "4",
        attributes: {
          today: "2026-12-11",
          tomorrow: "2026-12-12",
          active_day: "2026-12-14",
          active_day_label: "Mandag 14/12",
          is_weekend_rollover: true,
          children_status: [{ name: "Freja", show_tomorrow: true }],
          items: [
            { id: "k1", child: "Freja", date: "2026-12-14", type: "husk", title: "Aflevér biblioteksbøger", completed: false },
            { id: "k2", child: "Freja", date: "2026-12-14", type: "aendring", title: "Ingen idræt i 2. modul", completed: false },
            { id: "k3", child: "Freja", date: "2026-12-17", type: "tur", title: "Tur til Skovby kirke", completed: false },
            { id: "k4", child: "Freja", date: "2026-12-18", type: "foedselsdag", title: "Fødselsdag i 2.A", completed: false },
          ],
          active_day_items: [
            { id: "k1", child: "Freja", date: "2026-12-14", type: "husk", title: "Aflevér biblioteksbøger", completed: false },
            { id: "k2", child: "Freja", date: "2026-12-14", type: "aendring", title: "Ingen idræt i 2. modul", completed: false },
          ],
        },
      },
    },
  };

  // Check active tab: k1 has packing checkbox + 📚, k2 (aendring) has Set pill instead of packing checkbox
  const activeHtml = card.shadowRoot.innerHTML;
  assert.ok(activeHtml.includes("📚"), "Biblioteksbøger should get contextual 📚 emoji");
  const k2Start = activeHtml.indexOf('data-id="k2"');
  const k2Slice = activeHtml.slice(k2Start, k2Start + 1200);
  assert.ok(k2Slice.includes('class="set-pill '), "aendring item must render Set pill");
  assert.ok(k2Slice.includes("Set ✓"), "Set pill must display Set ✓");
  assert.ok(!k2Slice.includes('class="check '), "aendring item must NOT render a packing checkbox");

  // Switch to Kommende tab -> verify Day-Grouped Pine-Bar Timeline
  const weekTab = card.shadowRoot
    .querySelectorAll("[data-tab]")
    .find((b) => b.getAttribute("data-tab") === "week");
  assert.ok(weekTab, "Kommende tab button missing");
  weekTab.click();
  const weekHtml = card.shadowRoot.innerHTML;
  assert.ok(weekHtml.includes('class="timeline-groups"'), "Kommende tab missing day-grouped timeline container");
  assert.ok(weekHtml.includes('class="day-bar"'), "Kommende tab missing pine day-header bars");
  assert.ok(weekHtml.includes("Mandag 14/12"), "Kommende timeline missing Mandag 14/12 header");
  assert.ok(weekHtml.includes("Torsdag 17/12"), "Kommende timeline missing Torsdag 17/12 header");
  assert.ok(weekHtml.includes("Fredag 18/12"), "Kommende timeline missing Fredag 18/12 header");
  assert.ok(weekHtml.includes("row type-tur "), "Missing colored left-border type-tur class");
  assert.ok(weekHtml.includes("row type-aendring "), "Missing colored left-border type-aendring class");
}

// 3g. v0.3.0 Compact mode Ugens Radar micro-chips when active day has 0 items
{
  const card = new CardClass();
  card.setConfig({ layout: "compact", demo_children: 0 });
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "2",
        attributes: {
          today: "2026-12-11",
          tomorrow: "2026-12-12",
          active_day: "2026-12-14",
          active_day_label: "Mandag 14/12",
          is_weekend_rollover: true,
          children_status: [{ name: "Freja", presence_state: "Gået", check_out: "14:14", picked_up_short: "Far" }],
          items: [
            { id: "r1", child: "Freja", date: "2026-12-17", type: "tur", title: "Skovby kirke", completed: false },
            { id: "r2", child: "Freja", date: "2026-12-18", type: "aendring", title: "Ingen idræt", completed: false },
          ],
          active_day_items: [],
        },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "2",
        attributes: {
          items: [
            { id: "rp1", child: "Freja", deadline: "2026-12-15", type: "svarfrist", stream: "parent_task", title: "Bestille morgenmad", completed: false },
            { id: "rp2", child: "Freja", deadline: "2026-12-16", type: "betaling", stream: "parent_task", title: "Juleklip 50 kr", completed: false },
          ],
        },
      },
    },
  };
  const compactHtml = card.shadowRoot.innerHTML;
  assert.ok(compactHtml.includes('class="radar-strip"'), "Compact mode must render Ugens Radar strip even with 0 active items");
  assert.ok(compactHtml.includes("Skovby kirke"), "Radar micro-chip missing upcoming tur");
  assert.ok(compactHtml.includes("Ingen idræt"), "Radar micro-chip missing upcoming aendring");
  assert.ok(compactHtml.includes("2 forældre"), "Radar micro-chip missing parent task count pill");
}

// 3h. v0.4.0 Information Hierarchy (Tabs + Action List BEFORE Schedule) & Collapsible Schedule Strip
{
  const liveHass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "2",
        attributes: {
          today: "2026-12-11",
          tomorrow: "2026-12-12",
          active_day: "2026-12-14",
          active_day_label: "Mandag 14/12",
          is_weekend_rollover: true,
          children_status: [
            { name: "Freja", institution_type: "school", presence_state: "Gået", check_out: "14:15", picked_up_short: "Far", show_tomorrow: true },
            { name: "Ida", institution_type: "school", presence_state: "Gået", check_out: "14:20", picked_up_short: "Far", show_tomorrow: true },
            { name: "Noah", institution_type: "kindergarten", presence_state: "Gået", check_out: "14:30", picked_up_short: "Far", show_tomorrow: true },
          ],
          active_lessons: {
            Freja: [
              { subject: "Dansk", start: "08:00", end: "11:30" },
              { subject: "SFO", start: "11:30", end: "13:00" },
            ],
            Ida: [
              { subject: "Idræt", start: "08:00", end: "09:30", note: "Hallerne" },
              { subject: "Dansk", start: "10:00", end: "13:00" },
            ],
          },
          items: [
            { id: "m1", child: "Ida", date: "2026-12-14", type: "husk", title: "Husk idrætstøj (fra skema)", completed: false },
            { id: "m2", child: "Freja", date: "2026-12-14", type: "husk", title: "Medbring læsebog (fra ugeplan)", completed: false },
          ],
          active_day_items: [
            { id: "m1", child: "Ida", date: "2026-12-14", type: "husk", title: "Husk idrætstøj (fra skema)", completed: false },
            { id: "m2", child: "Freja", date: "2026-12-14", type: "husk", title: "Medbring læsebog (fra ugeplan)", completed: false },
          ],
        },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "1",
        attributes: {
          items: [
            {
              id: "pt1",
              child: "Freja",
              deadline: "2026-12-11",
              type: "svarfrist",
              stream: "parent_task",
              title: "Bestille morgenmad inden d. 11/12 kl. 12:00",
              completed: false,
            },
          ],
        },
      },
    },
  };

  // Standard layout: Tabs + Action List MUST come BEFORE Schedule; Schedule collapsed by default
  const stdCard = new CardClass();
  stdCard.setConfig({ layout: "standard", demo_children: 0 });
  stdCard.hass = liveHass;
  const stdBody = bodyOf(stdCard.shadowRoot.innerHTML);

  const headIdx = stdBody.indexOf('class="circ-head"');
  const spotIdx = stdBody.indexOf('class="task-spotlight"');
  const heroIdx = stdBody.indexOf('class="hero-card"');
  const packIdx = stdBody.indexOf('class="pack-box');
  const listIdx = stdBody.indexOf('class="list hero-list"');
  const statusIdx = stdBody.indexOf('class="children-grid');
  const schedIdx = stdBody.indexOf('class="schedule-wrap');
  const tabsIdx = stdBody.indexOf('class="tabs"');

  assert.ok(headIdx > -1 && heroIdx > headIdx, "Hero focus card must follow Header");
  assert.ok(spotIdx > headIdx && heroIdx > spotIdx, "Parent spotlight must appear above Hero card");
  assert.ok(packIdx > heroIdx, "Pack progress must live inside Hero focus card");
  assert.ok(listIdx > packIdx, "Action list must follow pack progress inside Hero card");
  assert.ok(statusIdx > listIdx, "Presence cards must appear below Hero focus card");
  assert.ok(schedIdx > listIdx, "Schedule section must appear AFTER Hero action list in standard layout");
  assert.ok(tabsIdx > schedIdx, "Bottom navigation dock tabs must anchor cleanly below content");

  // Collapsed by default in standard layout
  assert.ok(stdBody.includes('data-expanded="false"'), "Schedule must be collapsed by default in standard layout");
  assert.ok(stdBody.includes('aria-expanded="false"'), "Schedule toggle must have aria-expanded=false when collapsed");
  assert.ok(!stdBody.includes('class="schedule-body"'), "Collapsed schedule must not render expanded timetable rows");
  assert.ok(stdBody.includes("Freja: 08:00–13:00 (Dansk, SFO)"), "1-line schedule summary missing Freja summary");
  assert.ok(stdBody.includes("Ida: 08:00–13:00 (Idræt, Dansk)"), "1-line schedule summary missing Ida summary");

  // Tapping schedule toggle expands per-child compact timetable rows
  const toggleBtn = stdCard.shadowRoot.querySelectorAll("[data-action='toggle-schedule']")[0];
  assert.ok(toggleBtn, "Missing schedule toggle button");
  toggleBtn.click();
  const expandedBody = bodyOf(stdCard.shadowRoot.innerHTML);
  assert.ok(expandedBody.includes('data-expanded="true"'), "Clicking schedule toggle must expand schedule");
  assert.ok(expandedBody.includes('class="schedule-body"'), "Expanded schedule missing schedule-body");
  assert.ok(expandedBody.includes('class="sch-row hl-gear"'), "Expanded schedule must highlight Idræt with hl-gear");
  assert.ok(expandedBody.includes("08:00–09:30"), "Expanded schedule missing compact start–end time range");
  assert.ok(expandedBody.includes("10:00–13:00"), "Expanded schedule missing second lesson time range");

  // Wall tablet layout: Schedule expanded by default
  const tabCard = new CardClass();
  tabCard.setConfig({ layout: "wall_tablet", demo_children: 0 });
  tabCard.hass = liveHass;
  const tabBody = bodyOf(tabCard.shadowRoot.innerHTML);
  assert.ok(tabBody.includes('data-expanded="true"'), "Schedule must be expanded by default in wall_tablet layout");
  assert.ok(tabBody.includes('aria-expanded="true"'), "wall_tablet schedule toggle must have aria-expanded=true");
  assert.ok(tabBody.includes('class="schedule-body"'), "wall_tablet schedule must render expanded timetable rows by default");
  assert.ok(tabBody.includes('class="sch-row hl-gear"'), "wall_tablet schedule missing Idræt highlight");

  // 3h2. Bevægelse != Idræt: "Bevægelse" must NOT be highlighted with hl-gear
  const bevCard = new CardClass();
  bevCard.setConfig({ layout: "wall_tablet", demo_children: 0 });
  bevCard.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: {
          today: "2026-12-10",
          tomorrow: "2026-12-11",
          active_day: "2026-12-10",
          active_day_label: "I dag",
          items: [],
          today_items: [],
          tomorrow_items: [],
          active_day_items: [],
          children_status: [{ name: "Freja", institution_type: "school", presence_state: "Til stede" }],
          today_lessons: {
            Freja: [
              { subject: "Bevægelse", start: "08:00", end: "08:45", note: "" },
              { subject: "Idræt", start: "09:00", end: "09:45", note: "" },
            ],
          },
          active_lessons: {
            Freja: [
              { subject: "Bevægelse", start: "08:00", end: "08:45", note: "" },
              { subject: "Idræt", start: "09:00", end: "09:45", note: "" },
            ],
          },
        },
      },
    },
    callService: async () => {},
    callWS: async () => ({}),
  };
  const bevBody = bodyOf(bevCard.shadowRoot.innerHTML);
  assert.ok(
    bevBody.includes("Bevægelse") && !/class="sch-row hl-gear"[^>]*>[\s\S]*?Bevægelse/.test(bevBody),
    "Bevægelse must NOT be highlighted with hl-gear (bevægelse != idræt)",
  );
  assert.ok(
    /class="sch-row hl-gear"[\s\S]*?Idræt/.test(bevBody),
    "Idræt must still be highlighted with hl-gear",
  );

  // 3i. Parent-task spotlight does NOT duplicate "inden" when title already contains "inden d. 11/12"
  const spotStart = stdBody.indexOf('class="task-spotlight"');
  const spotEnd = stdBody.indexOf("</button>", spotStart);
  const spotSlice = stdBody.slice(spotStart, spotEnd);
  assert.ok(
    spotSlice.includes("Bestille morgenmad inden d. 11/12 kl. 12:00"),
    "Spotlight should show full 43-char title cleanly under 56-char limit",
  );
  const indenMatches = spotSlice.match(/\binden\b/gi) || [];
  assert.equal(indenMatches.length, 1, `Spotlight must not duplicate 'inden', got: ${spotSlice}`);
  assert.ok(!spotSlice.includes("inden Fre 11/12"), "Spotlight must not append duplicate deadline date");

  // Also test "senest" suppression & normal deadline append when title lacks a date
  const spotCard2 = new CardClass();
  spotCard2.setConfig({ layout: "standard", demo_children: 0 });
  spotCard2.hass = {
    states: {
      "sensor.aula_smart_local_husk": { state: "0", attributes: { today: "2026-12-10", active_day: "2026-12-11", items: [], active_day_items: [] } },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "1",
        attributes: {
          items: [
            { id: "ps1", child: "Freja", deadline: "2026-12-11", type: "svarfrist", stream: "parent_task", title: "Tilmeld juleklip senest fredag", completed: false },
          ],
        },
      },
    },
  };
  const spotSlice2 = bodyOf(spotCard2.shadowRoot.innerHTML);
  assert.ok(!spotSlice2.includes("inden Fre 11/12"), "Spotlight must not append 'inden' when title already says 'senest'");

  const spotCard3 = new CardClass();
  spotCard3.setConfig({ layout: "standard", demo_children: 0 });
  spotCard3.hass = {
    states: {
      "sensor.aula_smart_local_husk": { state: "0", attributes: { today: "2026-12-10", active_day: "2026-12-11", items: [], active_day_items: [] } },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "1",
        attributes: {
          items: [
            { id: "ps2", child: "Freja", deadline: "2026-12-11", type: "betaling", stream: "parent_task", title: "Betal 50 kr til klassekassen", completed: false },
          ],
        },
      },
    },
  };
  assert.ok(
    bodyOf(spotCard3.shadowRoot.innerHTML).includes(
      'Betal 50 kr til klassekassen<span class="spot-deadline"> · inden Fre 11/12</span>',
    ),
    "Spotlight should append nowrap '· inden <date>' when title does not already include a deadline",
  );

  // Long title with appended deadline uses tighter 36-char budget so '· inden DD/MM' never clips on 390px mobile
  const spotCard4 = new CardClass();
  spotCard4.setConfig({ layout: "standard", demo_children: 3 });
  const spotBody4 = bodyOf(spotCard4.shadowRoot.innerHTML);
  const spot4Start = spotBody4.indexOf('class="task-spotlight"');
  const spot4End = spotBody4.indexOf("</button>", spot4Start);
  const spot4Slice = spotBody4.slice(spot4Start, spot4End);
  assert.ok(
    spot4Slice.includes('Tilmeld julefrokost i institutionen…<span class="spot-deadline"> · inden Tor 10/12</span>'),
    `Spotlight with appended deadline must cap long title to 36 chars so deadline stays visible, got: ${spot4Slice}`,
  );

  // 3j. "(fra skema)" and "(fra ugeplan)" stripped from displayed titles and shown as clean muted chips
  assert.ok(!stdBody.includes("(fra skema)"), "'(fra skema)' suffix must be stripped from displayed titles");
  assert.ok(!stdBody.includes("(fra ugeplan)"), "'(fra ugeplan)' suffix must be stripped from displayed titles");
  assert.ok(stdBody.includes('<span class="title">Husk idrætstøj</span>'), "Clean title 'Husk idrætstøj' missing");
  assert.ok(stdBody.includes('<span class="chip source">Skema</span>'), "Muted 'Skema' source chip missing");
  assert.ok(stdBody.includes('<span class="title">Medbring læsebog</span>'), "Clean title 'Medbring læsebog' missing");
  assert.ok(stdBody.includes('<span class="chip source">Ugeplan</span>'), "Muted 'Ugeplan' source chip missing");

  // 3k. Kindergarten child renders 🧸 and School child renders 🏫
  const frejaIdx = stdBody.indexOf('<span class="cc-name">Freja</span>');
  const frejaSlice = stdBody.slice(frejaIdx, frejaIdx + 160);
  assert.ok(frejaSlice.includes("🏫"), "School child Freja must render 🏫 icon");

  const noahIdx = stdBody.indexOf('<span class="cc-name">Noah</span>');
  const noahSlice = stdBody.slice(noahIdx, noahIdx + 160);
  assert.ok(noahSlice.includes("🧸"), "Kindergarten child Noah must render 🧸 icon");
  assert.ok(!noahSlice.includes("🌳"), "Kindergarten child must use 🧸 instead of 🌳");
}

// 4. Interactive demo check-off -> 100% Skoletaske celebration
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 1 });
  assert.ok(card.shadowRoot.innerHTML.includes("1/2 pakket"), "Initial 1-child demo should be 1/2 pakket");
  const uncompletedItem = card._byId.get("demo-h2");
  assert.ok(uncompletedItem && !uncompletedItem.completed);
  card._toggleTodo(uncompletedItem);
  assert.ok(
    card.shadowRoot.innerHTML.includes("✓ Klar til i morgen!"),
    "Toggling final item should show green celebration state",
  );
  assert.ok(card.shadowRoot.innerHTML.includes('class="pack-box ready"'));
}

// 5. Live HA entity rendering + fallback + XSS escaping
{
  const serviceCalls = [];
  const card = new CardClass();
  card.setConfig({ layout: "wall_tablet", demo_children: 0 });
  card.hass = {
    callService: (domain, service, data) => serviceCalls.push({ domain, service, data }),
    states: {
      "sensor.aula_smart_local_husk": {
        state: "1",
        attributes: {
          today: "2026-12-08",
          tomorrow: "2026-12-09",
          active_day: "2026-12-09",
          parser_version: "0.3.2",
          children_status: [
            {
              name: "Emil",
              institution_type: "school",
              presence_state: "7",
              check_in: "07:55",
              expected_out: "15:15",
              comment: "<img src=x onerror=alert(1)>",
              show_tomorrow: true,
              flip_reason: "evening",
            },
          ],
          today_lessons: {},
          tomorrow_lessons: {
            Emil: [{ subject: "Idræt", start: "09:45", end: "11:15", note: "Hal" }],
          },
          items: [
            {
              id: "x1",
              child: "Emil",
              date: "2026-12-09",
              type: "husk",
              stream: "kid_packing",
              title: "<script>alert('xss')</script> Husk sko",
              quote: "<b>Kilde</b>",
              completed: false,
            },
          ],
          active_day_items: [
            {
              id: "x1",
              child: "Emil",
              date: "2026-12-09",
              type: "husk",
              stream: "kid_packing",
              title: "<script>alert('xss')</script> Husk sko",
              quote: "<b>Kilde</b>",
              completed: false,
            },
          ],
        },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "1",
        attributes: {
          items: [
            {
              id: "p1",
              child: "Emil",
              deadline: "2026-12-11",
              type: "betaling",
              stream: "parent_task",
              title: "Betal tur",
              mobilepay_box: "9911XX",
              amount_dkk: 45,
              rsvp_phone: "12345678",
              sms_rsvp_href: "javascript:alert(1)",
              completed: false,
            },
          ],
        },
      },
      "sensor.aula_smart_local_opslag": {
        state: "1",
        attributes: {
          items: [
            {
              id: "post1",
              kind: "post",
              child: "Emil",
              title: "Tur til skoven",
              relevant: true,
              actionCount: 1,
              summary: "Husk madpakke",
            },
            {
              id: "post2",
              kind: "post",
              child: "Emil",
              title: "Ren info besked",
              relevant: false,
              actionCount: 0,
              summary: "Kun til orientering",
            },
          ],
        },
      },
      "todo.aula_smart_local_pakkeliste_emil": { state: "1", attributes: {} },
    },
  };

  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes(">SFO<"), "Presence state '7' must normalize to 'SFO'");
  assert.ok(html.includes("hl-gear"), "Idræt lesson should be highlighted with hl-gear");
  assert.ok(!html.includes("<script>"), "Raw <script> tag leaked into rendered HTML!");
  assert.ok(!html.includes("<img src=x"), "Raw <img> tag leaked into rendered HTML!");
  assert.ok(!html.includes("javascript:alert"), "Unsafe javascript: href was not sanitized!");
  assert.ok(html.includes('href="sms:12345678"'), "Safe sms: fallback href missing");

  // Trigger refresh & todo toggle
  card._triggerRefresh();
  card._toggleTodo(card._byId.get("x1"));
  assert.equal(serviceCalls[0].domain, "aula_smart");
  assert.equal(serviceCalls[0].service, "refresh");
  assert.equal(serviceCalls[1].domain, "todo");
  assert.equal(serviceCalls[1].service, "update_item");
  assert.equal(serviceCalls[1].data.entity_id, "todo.aula_smart_local_pakkeliste_emil");
  if (card._refreshTimer) clearTimeout(card._refreshTimer);
}

// 6. Graceful fallback when children_status is absent (legacy `children` only)
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 0 });
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: {
          today: "2026-12-08",
          tomorrow: "2026-12-09",
          active_day: "2026-12-08",
          children: [{ name: "Alma", showTomorrow: false, flipReason: "today" }],
          items: [],
          active_day_items: [],
        },
      },
    },
  };
  assert.ok(card.shadowRoot.innerHTML.includes("Alma"), "Legacy children fallback failed");
}

// 7. child_filter pins card to a single child and hides filter pills
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 3, child_filter: "Ida" });
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes("Ida"), "Pinned child Ida missing");
  assert.ok(!html.includes('class="filter-bar"'), "child_filter should hide filter-bar");
  assert.ok(html.includes("children-grid count-1"), "child_filter should use count-1 grid");
  assert.ok(bodyOf(html).includes("Svømning"), "Ida's Svømning lesson missing from collapsed schedule summary");
  const idaToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-schedule']")[0];
  assert.ok(idaToggle, "Schedule toggle missing for child_filter card");
  idaToggle.click();
  assert.ok(bodyOf(card.shadowRoot.innerHTML).includes("sch-row hl-swim"), "Ida's Svømning lesson highlight missing when expanded");
}

// 8. set hass() skips redundant re-renders (demo mode & unchanged entity refs) + dark-mode contrast vars
{
  const card = new CardClass();
  let renders = 0;
  const origRender = card._render.bind(card);
  card._render = () => {
    renders += 1;
    origRender();
  };

  // Demo mode ignores hass ticks after initial render
  card.setConfig({ layout: "standard", accent_theme: "nordic_pine", demo_children: 2 });
  assert.equal(renders, 1);
  card.hass = { states: { "sensor.unrelated_clock": { state: "12:00", attributes: {} } } };
  card.hass = { states: { "sensor.unrelated_clock": { state: "12:01", attributes: {} } } };
  assert.equal(renders, 1, "Demo mode must not re-render on hass ticks");
  assert.ok(
    card.shadowRoot.innerHTML.includes("--accent-fg: color-mix("),
    "Missing dark-mode high-contrast --accent-fg token",
  );
  assert.ok(
    card.shadowRoot.innerHTML.includes("--indigo-fg: #B3CBE0") &&
      card.shadowRoot.innerHTML.includes(".presence-badge.sfo { color: var(--indigo-fg);"),
    "Missing dark-mode contrast lift on presence badges",
  );

  // Live mode skips re-render when the 3 Aula entity refs are unchanged, re-renders when one changes
  const huskRef = { state: "0", attributes: { today: "2026-12-08", tomorrow: "2026-12-09", items: [], active_day_items: [] } };
  const tasksRef = { state: "0", attributes: { items: [] } };
  const postsRef = { state: "0", attributes: { items: [] } };
  card.setConfig({ layout: "standard", demo_children: 0 });
  const beforeLive = renders;
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": huskRef,
      "sensor.aula_smart_local_foraeldreopgaver": tasksRef,
      "sensor.aula_smart_local_opslag": postsRef,
      "sensor.clock": { state: "1" },
    },
  };
  assert.equal(renders, beforeLive + 1, "Initial live hass should render once");

  // Unrelated entity changes, Aula refs identical -> zero re-renders
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": huskRef,
      "sensor.aula_smart_local_foraeldreopgaver": tasksRef,
      "sensor.aula_smart_local_opslag": postsRef,
      "sensor.clock": { state: "2" },
    },
  };
  assert.equal(renders, beforeLive + 1, "Unchanged Aula entity refs must skip re-render");

  // One Aula entity ref updates -> re-renders
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": { ...huskRef, state: "1" },
      "sensor.aula_smart_local_foraeldreopgaver": tasksRef,
      "sensor.aula_smart_local_opslag": postsRef,
    },
  };
  assert.equal(renders, beforeLive + 2, "Updated Aula entity ref must trigger re-render");
}

// 9. v0.5.0 Demo rich data: Daycare sleep chip, Birthdays & Meetings strip + Meeting spotlight, Ugeplan + Tap-to-Source, Man-Fre schedule, Search, Dismiss/Undo/Restore, Slip Scanner
{
  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 3 });
  const body = bodyOf(card.shadowRoot.innerHTML);

  // Daycare sleep chip on Noah (demo_children: 3)
  assert.ok(body.includes("💤 12:15–13:45 (1t 30m)"), "Demo 3 missing daycare sleep chip on Noah");

  // Header quick actions 🔍 and 📷
  assert.ok(body.includes('data-action="toggle-search"'), "Header missing 🔍 search button");
  assert.ok(body.includes('data-action="open-scanner"'), "Header missing 📷 slip scanner button");

  // Meeting Spotlight + Birthdays & Meetings strip (collapsed by default: _bmOpen = false)
  assert.ok(body.includes('class="meeting-spotlight"'), "Demo 3 missing booked meeting spotlight");
  assert.ok(body.includes("Samtale"), "Meeting spotlight missing Samtale label");
  assert.ok(body.includes('class="bm-strip'), "Demo 3 missing Birthdays & Meetings strip");
  assert.strictEqual(card._bmOpen, false, "Birthdays & Meetings strip must default to collapsed (_bmOpen = false)");
  assert.ok(body.includes('class="bm-count-pill"'), "Collapsed bm-strip must render count pill");
  assert.ok(!body.includes("Maja (2.A)"), "Collapsed bm-strip must hide expanded birthday rows until clicked");

  const bmToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-bm']")[0];
  assert.ok(bmToggle, "Missing toggle-bm button on Birthdays & Meetings strip");
  bmToggle.click();
  const bmExpBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(bmExpBody.includes("Maja (2.A)"), "Expanded Birthdays strip missing Maja (2.A)");
  assert.ok(bmExpBody.includes("I morgen"), "Expanded Birthdays strip missing 'I morgen' pill");
  assert.ok(bmExpBody.includes("Om 7 dage"), "Expanded Birthdays strip missing 'Om 7 dage' pill");
  assert.ok(bmExpBody.includes("Skole-hjem-samtale"), "Expanded Meetings strip missing Skole-hjem-samtale");

  // Schedule Strip Dag | Uge (Man-Fre) toggle
  const schToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-schedule']")[0];
  schToggle.click();
  const schDayBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(schDayBody.includes('data-action="schedule-mode"'), "Expanded schedule missing Dag | Uge toggle");
  const weekModeBtn = card.shadowRoot
    .querySelectorAll("[data-action='schedule-mode']")
    .find((b) => b.getAttribute("data-mode") === "week");
  assert.ok(weekModeBtn, "Missing Uge (Man–Fre) toggle button");
  weekModeBtn.click();
  const schWeekBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(schWeekBody.includes('class="week-schedule-grid"'), "Uge (Man–Fre) mode missing week-schedule-grid");
  assert.ok(schWeekBody.includes("wsch-lesson is-special"), "Weekly schedule must highlight Idræt/Svømning/Bibliotek/Udeskole in warm amber");
  assert.ok(schWeekBody.includes("Man 7/12") && schWeekBody.includes("Fre 11/12"), "Weekly schedule missing Mon–Fri day headers");

  // Expand ⓘ on prose item -> shows 'Åbn i ugeplan →' + 'Skjul punkt' -> Tap-to-Source switches to Ugeplan tab with highlight
  const quoteBtns = card.shadowRoot.querySelectorAll("[data-action='quote']");
  const h2QuoteBtn = quoteBtns.find((b) => b.getAttribute("data-id") === "demo-h2");
  assert.ok(h2QuoteBtn, "Missing quote button for demo-h2");
  h2QuoteBtn.click();
  const expBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(expBody.includes('data-action="open-in-weekplan"'), "Expanded prose item missing 'Åbn i ugeplan →' button");
  assert.ok(expBody.includes('data-action="dismiss-item"'), "Expanded item missing 'Skjul punkt' button");

  const openWpBtn = card.shadowRoot.querySelectorAll("[data-action='open-in-weekplan']")[0];
  openWpBtn.click();
  assert.equal(card._tab, "weekplan", "Tap-to-Source must switch to 'weekplan' tab");
  const wpBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(wpBody.includes('class="weekplan-wrap"'), "Ugeplan tab missing weekplan-wrap");
  assert.ok(wpBody.includes("Denne uge (Uge 50)"), "Ugeplan tab missing Denne uge toggle");
  assert.ok(wpBody.includes("Næste uge (Uge 51)"), "Ugeplan tab missing Næste uge toggle");
  assert.ok(wpBody.includes('<mark class="wp-highlight">'), "Tap-to-Source must highlight matching quote in Ugeplan");

  // Switch Ugeplan period to Næste uge
  const nextPeriodBtn = card.shadowRoot
    .querySelectorAll("[data-action='weekplan-period']")
    .find((b) => b.getAttribute("data-period") === "next");
  nextPeriodBtn.click();
  assert.ok(bodyOf(card.shadowRoot.innerHTML).includes("fælles julearrangement"), "Næste uge letter content missing");

  // Switch back to active tab, dismiss demo-h2 -> optimistic hide + Undo toast + Skjulte punkter (1) footer
  const activeTab = card.shadowRoot.querySelectorAll("[data-tab]").find((b) => b.getAttribute("data-tab") === "active");
  activeTab.click();
  const h2DismissBtn = card.shadowRoot
    .querySelectorAll("[data-action='dismiss-item']")
    .find((b) => b.getAttribute("data-id") === "demo-h2");
  assert.ok(h2DismissBtn, "Missing dismiss-item button on expanded demo-h2");
  h2DismissBtn.click();
  const afterDismissBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(!afterDismissBody.includes("Aflevér biblioteksbøger"), "Dismissed item must disappear from active list");
  assert.ok(afterDismissBody.includes("Punkt skjult"), "Dismiss must show toast");
  assert.ok(afterDismissBody.includes('data-action="undo-dismiss" data-id="demo-h2"'), "Dismiss toast must show Fortryd button for demo-h2");
  assert.ok(afterDismissBody.includes("Skjulte punkter (1)"), "Dismissed footer must show Skjulte punkter (1)");

  // Expand Skjulte punkter footer and click Gendan
  card.shadowRoot.querySelectorAll("[data-action='toggle-dismissed']")[0].click();
  assert.ok(bodyOf(card.shadowRoot.innerHTML).includes("Gendan"), "Expanded dismissed footer missing Gendan button");
  card.shadowRoot.querySelectorAll("[data-action='restore-item']")[0].click();
  assert.ok(bodyOf(card.shadowRoot.innerHTML).includes('data-id="demo-h2"'), "Restored item must reappear in active list");
  assert.ok(!bodyOf(card.shadowRoot.innerHTML).includes("Skjulte punkter"), "Dismissed footer should hide when empty");

  // Local instant search (🔍) filters across actions, weekplan, schedule, birthdays, posts
  card.shadowRoot.querySelectorAll("[data-action='toggle-search']")[0].click();
  const searchInput = card.shadowRoot.querySelectorAll("[data-action='search-input']")[0];
  assert.ok(searchInput, "Clicking 🔍 must reveal search input");
  searchInput.dispatch("input", { target: { value: "svømning", selectionStart: 8 } });
  const searchBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(searchBody.includes('class="search-results"'), "Typing query must render live search-results");
  assert.ok(searchBody.includes("Svømning"), "Search results missing matching Svømning lesson");
  assert.ok(searchBody.includes("Ugeplaner"), "Search results missing matching Ugeplan snippet");
  card.shadowRoot.querySelectorAll("[data-action='clear-search']")[0].click();

  // Slip Scanner modal (📷) 2-step flow
  card.shadowRoot.querySelectorAll("[data-action='open-scanner']")[0].click();
  const scanPickBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(scanPickBody.includes('class="scanner-modal"'), "Clicking 📷 must open scanner modal");
  assert.ok(scanPickBody.includes('accept="image/*,application/pdf"'), "Scanner file input missing accept image/pdf");
  assert.ok(!scanPickBody.includes('capture="environment"'), "Scanner file input must NOT set capture=environment (blocks PDF/gallery pickers on mobile)");

  card.shadowRoot.querySelectorAll("[data-action='scanner-demo-sample']")[0].click();
  const scanReviewBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(scanReviewBody.includes('class="draft-card'), "Step 2 review missing editable draft cards");
  assert.ok(scanReviewBody.includes("Gem til overblik"), "Step 2 review missing 'Gem til overblik' button");
  card.shadowRoot.querySelectorAll("[data-action='save-draft']")[0].click();
  const afterSaveBody = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(afterSaveBody.includes("Gemt til overblik ✓"), "Saving draft must show confirmation toast");
  assert.ok(!afterSaveBody.includes('class="scanner-modal"'), "Saving draft must close scanner modal");

  if (card._toastTimer) clearTimeout(card._toastTimer);
}

// 10. v0.5.0 Pick-and-choose toggles off & compact layout streamlining & wall_tablet placement
{
  const card = new CardClass();
  card.setConfig({
    layout: "standard",
    demo_children: 3,
    show_weekplan_tab: false,
    show_birthdays_meetings: false,
    show_slip_scanner: false,
    show_search: false,
    show_sleep_timeline: false,
  });
  const body = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(!body.includes('data-tab="weekplan"'), "show_weekplan_tab: false must hide Ugeplan tab");
  assert.ok(!body.includes('class="bm-strip'), "show_birthdays_meetings: false must hide Birthdays & Meetings strip");
  assert.ok(!body.includes('class="meeting-spotlight"'), "show_birthdays_meetings: false must hide Meeting spotlight");
  assert.ok(!body.includes('data-action="open-scanner"'), "show_slip_scanner: false must hide 📷 button");
  assert.ok(!body.includes('data-action="toggle-search"'), "show_search: false must hide 🔍 button");
  assert.ok(!body.includes("💤"), "show_sleep_timeline: false must hide 💤 sleep chip");

  // Compact layout streamlines out 🔍, 📷, Ugeplan tab, and full bm-strip
  const compactCard = new CardClass();
  compactCard.setConfig({ layout: "compact", demo_children: 3 });
  const cBody = bodyOf(compactCard.shadowRoot.innerHTML);
  assert.ok(!cBody.includes('data-action="open-scanner"'), "Compact layout should streamline out 📷 button");
  assert.ok(!cBody.includes('data-action="toggle-search"'), "Compact layout should streamline out 🔍 button");
  assert.ok(!cBody.includes('class="bm-strip'), "Compact layout should streamline out full bm-strip");

  // wall_tablet puts bm-strip inside right-col
  const tabletCard = new CardClass();
  tabletCard.setConfig({ layout: "wall_tablet", demo_children: 3 });
  const tBody = bodyOf(tabletCard.shadowRoot.innerHTML);
  const rightIdx = tBody.indexOf('class="tablet-col right-col"');
  const bmIdx = tBody.indexOf('class="bm-strip');
  assert.ok(rightIdx > -1 && bmIdx > rightIdx, "wall_tablet must place Birthdays & Meetings strip in right-col");
}

// 11. v0.5.0 Lazy WebSocket hydration (fetch once, re-fetch ONLY when `updated` changes) + live dismiss/save_draft WS + rich XSS safety
{
  const wsCalls = [];
  const makeRichPayload = (extraBdayName = "Emil") => ({
    today: "2026-12-11",
    active_day: "2026-12-14",
    active_day_label: "Mandag 14/12",
    week_plans: {
      Freja: {
        current_week_label: "Uge 50",
        next_week_label: "Uge 51",
        current_html_clean: "Mandag:\n<script>alert('wp')</script> Husk idrætstøj til salen.\n---\nGod uge!",
        next_html_clean: "Tirsdag:\nJulehygge i 2.A.",
      },
    },
    week_schedules: {
      Freja: [
        { date: "2026-12-14", weekday: "Mandag", short_day: "Man", lessons: [{ subject: "Idræt", start: "08:00", end: "09:30" }] },
        { date: "2026-12-15", weekday: "Tirsdag", short_day: "Tir", lessons: [{ subject: "Dansk", start: "08:00", end: "10:00" }] },
      ],
    },
    birthdays: [
      { date: "2026-12-12", name: extraBdayName, child: "Freja", days_until: 1 },
    ],
    meetings: [
      { date: "2026-12-18", start: "16:00", end: "16:20", summary: "Skole-hjem-samtale", location: "Lokale 4", child: "Freja", days_until: 7 },
    ],
    sleep_by_child: {
      Noah: [{ start: "12:00", end: "13:30", duration_min: 90 }],
    },
    dismissed_items: [],
  });

  let nextRichPayload = makeRichPayload("<img src=x onerror=alert(9)> Oskar");
  const callWS = (msg) => {
    wsCalls.push(msg);
    if (msg.type === "aula_smart/get_rich_data") {
      return Promise.resolve(nextRichPayload);
    }
    if (msg.type === "aula_smart/dismiss_action") {
      return Promise.resolve({ ok: true, dismissed_count: msg.dismissed ? 1 : 0 });
    }
    if (msg.type === "aula_smart/save_draft") {
      return Promise.resolve({ ok: true, saved_count: msg.items.length });
    }
    return Promise.resolve({ ok: true });
  };

  const huskV1 = {
    state: "1",
    attributes: {
      today: "2026-12-11",
      tomorrow: "2026-12-12",
      active_day: "2026-12-14",
      active_day_label: "Mandag 14/12",
      updated: "2026-12-11T16:00:00+01:00",
      children_status: [
        { name: "Freja", institution_type: "school", presence_state: "Gået", show_tomorrow: true },
        { name: "Noah", institution_type: "kindergarten", presence_state: "Gået", show_tomorrow: true },
      ],
      items: [
        { id: "live-1", child: "Freja", date: "2026-12-14", type: "husk", source: "prose", title: "Husk idrætstøj", quote: "Husk idrætstøj til salen.", completed: false },
      ],
      active_day_items: [
        { id: "live-1", child: "Freja", date: "2026-12-14", type: "husk", source: "prose", title: "Husk idrætstøj", quote: "Husk idrætstøj til salen.", completed: false },
      ],
    },
  };

  const card = new CardClass();
  card.setConfig({ layout: "standard", demo_children: 0 });
  card.hass = { callWS, states: { "sensor.aula_smart_local_husk": huskV1 } };

  await new Promise((r) => setTimeout(r, 15));
  assert.equal(wsCalls.filter((c) => c.type === "aula_smart/get_rich_data").length, 1, "Should fetch get_rich_data once on connect");

  // Same `updated` timestamp across ticks -> ZERO extra WS calls
  card.hass = { callWS, states: { "sensor.aula_smart_local_husk": { ...huskV1, state: "1" } } };
  card.hass = { callWS, states: { "sensor.aula_smart_local_husk": { ...huskV1, state: "1" } } };
  await new Promise((r) => setTimeout(r, 15));
  assert.equal(wsCalls.filter((c) => c.type === "aula_smart/get_rich_data").length, 1, "Unchanged `updated` timestamp must NOT re-fetch get_rich_data");

  // Check hydrated sleep chip, birthdays, meetings, and XSS escaping in rich data
  const liveBmToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-bm']")[0];
  assert.ok(liveBmToggle, "Missing toggle-bm button on hydrated card");
  liveBmToggle.click();
  const hydratedHtml = card.shadowRoot.innerHTML;
  assert.ok(hydratedHtml.includes("💤 12:00–13:30 (1t 30m)"), "WS sleep_by_child must render daycare sleep chip on Noah");
  assert.ok(hydratedHtml.includes("Oskar"), "WS birthday missing");
  assert.ok(!hydratedHtml.includes("<img src=x"), "XSS in WS birthday was not escaped!");

  // Check weekplan XSS escaping & <hr> divider + live array-shaped week_schedules
  card.shadowRoot.querySelectorAll("[data-tab]").find((b) => b.getAttribute("data-tab") === "weekplan").click();
  const wpLiveHtml = card.shadowRoot.innerHTML;
  assert.ok(!wpLiveHtml.includes("<script>alert('wp')</script>"), "XSS in WS weekplan was not escaped!");
  assert.ok(wpLiveHtml.includes("Husk idrætstøj til salen."), "WS weekplan text missing");
  assert.ok(wpLiveHtml.includes('<hr class="wp-divider" />'), "WS weekplan '---' separator should render <hr class='wp-divider' />");

  card.shadowRoot.querySelectorAll("[data-action='toggle-schedule']")[0].click();
  card.shadowRoot.querySelectorAll("[data-action='schedule-mode']").find((b) => b.getAttribute("data-mode") === "week").click();
  const liveWeekSchHtml = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(liveWeekSchHtml.includes("Man 14/12"), "Array-shaped rich_data week_schedules must format Man 14/12 header");
  assert.ok(liveWeekSchHtml.includes("wsch-lesson is-special"), "Live weekly schedule must highlight Idræt in warm amber");

  // New `updated` timestamp -> triggers 1 fresh get_rich_data fetch
  nextRichPayload = makeRichPayload("Alma");
  const huskV2 = {
    ...huskV1,
    attributes: { ...huskV1.attributes, updated: "2026-12-11T16:15:00+01:00" },
  };
  card.hass = { callWS, states: { "sensor.aula_smart_local_husk": huskV2 } };
  await new Promise((r) => setTimeout(r, 15));
  assert.equal(wsCalls.filter((c) => c.type === "aula_smart/get_rich_data").length, 2, "Changed `updated` timestamp must re-fetch get_rich_data");
  assert.ok(card.shadowRoot.innerHTML.includes("Alma"), "Fresh rich data did not render");

  // Live dismiss_action WS call
  card.shadowRoot.querySelectorAll("[data-tab]").find((b) => b.getAttribute("data-tab") === "active").click();
  card.shadowRoot.querySelectorAll("[data-action='quote']")[0].click();
  card.shadowRoot.querySelectorAll("[data-action='dismiss-item']")[0].click();
  await new Promise((r) => setTimeout(r, 15));
  const dismissCall = wsCalls.find((c) => c.type === "aula_smart/dismiss_action");
  assert.ok(dismissCall && dismissCall.action_id === "live-1" && dismissCall.dismissed === true, "Dismiss must call aula_smart/dismiss_action WS");

  // Live save_draft WS call
  card._scannerOpen = true;
  card._scannerStep = "review";
  card._scannerFileName = "tur.pdf";
  card._scannerDrafts = [
    { include: true, title: "Madpakke til zoo", date: "2026-12-15", type: "tur", child: "Freja", time_place: "", quote: "" },
  ];
  await card._saveSlipDrafts();
  const saveCall = wsCalls.find((c) => c.type === "aula_smart/save_draft");
  assert.ok(saveCall && saveCall.items.length === 1 && saveCall.items[0].title === "Madpakke til zoo", "Save draft must call aula_smart/save_draft WS");

  if (card._toastTimer) clearTimeout(card._toastTimer);
}

// 14. v0.6.0 Papir & Ler design contract: Hero focus card, Ugens radar toggle, dark/light mode, Scan seddel CTA
{
  const card = new CardClass();
  card.setConfig({ title: "Skole & Husk", layout: "standard", demo_children: 3 });
  card.hass = {
    themes: { darkMode: true },
    states: {},
  };
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes('data-mode="dark"'), "Dark HA theme must set data-mode=dark");
  assert.ok(html.includes('class="hero-card"'), "Standard active view must render Hero focus card");
  assert.ok(html.includes('class="hero-headline"'), "Hero card must render editorial serif headline");
  assert.ok(html.includes('class="radar-card collapsed"'), "Standard active view must render collapsed Ugens radar card");
  assert.ok(html.includes('class="scan-cta-btn'), "Standard view must render warm cream Scan seddel CTA");
  assert.ok(html.includes("child-dot"), "Per-child deterministic color dots missing");

  // Toggle Ugens radar open
  const radarToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-radar']")[0];
  assert.ok(radarToggle, "Ugens radar toggle button missing");
  radarToggle.click();
  assert.ok(
    card.shadowRoot.innerHTML.includes('class="radar-card expanded"'),
    "Clicking Ugens radar must expand upcoming timeline",
  );

  // Light mode switch
  card.hass = { themes: { darkMode: false }, states: {} };
  card._render();
  assert.ok(card.shadowRoot.innerHTML.includes('data-mode="light"'), "Light HA theme must set data-mode=light");
}

// 15. Posts opt-in disabled hint (standard Opslag tab + wall_tablet panel)
{
  const makeHass = (postsEnabled) => ({
    themes: { darkMode: true },
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: {
          today: "2026-12-14",
          tomorrow: "2026-12-15",
          active_day: "2026-12-14",
          active_day_label: "I dag",
          items: [],
          children_status: [{ name: "Maja", institution_type: "school" }],
        },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "0",
        attributes: { items: [], open_count: 0 },
      },
      "sensor.aula_smart_local_opslag": {
        state: "0",
        attributes: { items: [], total: 0, posts_enabled: postsEnabled },
      },
    },
  });

  // Disabled -> shows opt-in configuration hint in standard Opslag tab
  const cardStd = new CardClass();
  cardStd.setConfig({ title: "Skole & Husk", layout: "standard" });
  cardStd.hass = makeHass(false);
  cardStd._tab = "posts";
  cardStd._render();
  assert.ok(
    cardStd.shadowRoot.innerHTML.includes("posts-disabled-hint"),
    "Opslag tab must render posts-disabled-hint when posts_enabled is false",
  );
  assert.ok(
    cardStd.shadowRoot.innerHTML.includes("Konfigurer"),
    "Disabled posts hint must guide user to Konfigurer",
  );

  // Disabled -> shows opt-in hint in wall_tablet panel too
  const cardTab = new CardClass();
  cardTab.setConfig({ title: "Skole & Husk", layout: "wall_tablet" });
  cardTab.hass = makeHass(false);
  assert.ok(
    cardTab.shadowRoot.innerHTML.includes("posts-disabled-hint"),
    "wall_tablet Opslag panel must render posts-disabled-hint when posts_enabled is false",
  );

  // Enabled with 0 posts -> shows normal Stille indbakke empty state, not disabled hint
  cardStd.hass = makeHass(true);
  cardStd._tab = "posts";
  cardStd._render();
  assert.ok(
    !cardStd.shadowRoot.innerHTML.includes("posts-disabled-hint"),
    "Opslag tab must NOT show posts-disabled-hint when posts_enabled is true",
  );
  assert.ok(
    cardStd.shadowRoot.innerHTML.includes("Stille indbakke"),
    "Enabled empty Opslag tab must show Stille indbakke",
  );
}

// 16. source_unavailable: true banner + 0-entity unconfigured banner across all 3 layouts
{
  const unavailableHass = {
    themes: { darkMode: false },
    states: {
      "sensor.aula_smart_local_husk": {
        state: "1",
        attributes: {
          today: "2026-12-14",
          tomorrow: "2026-12-15",
          active_day: "2026-12-14",
          active_day_label: "I dag",
          source_unavailable: true,
          updated: "2026-12-14T07:45:00+01:00",
          children_status: [{ name: "Freja", institution_type: "school", presence_state: "Kommet/Til stede" }],
          items: [{ id: "u1", child: "Freja", date: "2026-12-14", type: "husk", title: "Idrætstøj", completed: false }],
          active_day_items: [{ id: "u1", child: "Freja", date: "2026-12-14", type: "husk", title: "Idrætstøj", completed: false }],
        },
      },
    },
  };
  for (const layout of ["standard", "compact", "wall_tablet"]) {
    const card = new CardClass();
    card.setConfig({ title: "Skole & Husk", layout, demo_children: 0 });
    card.hass = unavailableHass;
    const body = bodyOf(card.shadowRoot.innerHTML);
    assert.ok(
      body.includes('class="status-banner'),
      `source_unavailable: true must render status-banner in ${layout} layout`,
    );
    assert.ok(
      body.includes("Idrætstøj"),
      `source_unavailable: true must still display cached packing items in ${layout} layout`,
    );
  }

  // 0-entity / unconfigured hass -> renders status-banner and suppresses misleading "Alt er roligt"/"Weekend-ro" cheer
  for (const layout of ["standard", "compact", "wall_tablet"]) {
    const emptyCard = new CardClass();
    emptyCard.setConfig({ title: "Skole & Husk", layout, demo_children: 0 });
    emptyCard.hass = { themes: { darkMode: true }, states: {} };
    const emptyBody = bodyOf(emptyCard.shadowRoot.innerHTML);
    assert.ok(
      emptyBody.includes('class="status-banner'),
      `0-entity state must render status-banner in ${layout} layout`,
    );
    assert.ok(
      !emptyBody.includes("Alt er roligt"),
      `0-entity state must suppress misleading "Alt er roligt" in ${layout} layout`,
    );
    assert.ok(
      !emptyBody.includes("Weekend-ro"),
      `0-entity state must suppress misleading "Weekend-ro" in ${layout} layout`,
    );
  }
}

// 17. Hero "På skolen" highlights rendering in body (outside <style>) + open-schedule click + live sync-clock
{
  const card = new CardClass();
  card.setConfig({ title: "Skole & Husk", layout: "standard", demo_children: 0 });
  card.hass = {
    themes: { darkMode: false },
    states: {
      "sensor.aula_smart_local_husk": {
        state: "1",
        attributes: {
          today: "2026-12-14",
          tomorrow: "2026-12-15",
          active_day: "2026-12-14",
          active_day_label: "I dag",
          updated: "2026-12-14T08:15:00+01:00",
          children_status: [
            { name: "Freja", institution_type: "school", presence_state: "Kommet/Til stede" },
          ],
          active_lessons: {
            Freja: [
              { subject: "Idræt", start: "08:00", end: "09:30", note: "Hal 1" },
              { subject: "Svømning", start: "10:00", end: "11:30", note: "Svømmehal" },
              { subject: "Dansk", start: "12:00", end: "13:00" },
            ],
          },
          items: [
            { id: "h-hl", child: "Freja", date: "2026-12-14", type: "husk", title: "Husk idrætstøj", completed: false },
          ],
          active_day_items: [
            { id: "h-hl", child: "Freja", date: "2026-12-14", type: "husk", title: "Husk idrætstøj", completed: false },
          ],
        },
      },
    },
  };
  const body = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(body.includes('class="sync-clock"'), "Header must render live sync-clock when updated timestamp exists");
  assert.ok(body.includes('class="hero-highlights"'), "Hero card must render .hero-highlights in body (outside <style>)");
  assert.ok(body.includes("På skolen"), "Hero highlights missing 'På skolen' label in body");
  assert.ok(body.includes('class="hero-hl-chip"'), "Hero highlights missing .hero-hl-chip buttons");
  assert.ok(body.includes("Idræt") && body.includes("Svømning"), "Hero highlights must include special lessons Idræt & Svømning");
  assert.ok(body.includes('data-expanded="false"'), "Schedule should start collapsed before clicking highlight chip");

  const openSchedBtns = card.shadowRoot.querySelectorAll("[data-action='open-schedule']");
  assert.ok(openSchedBtns.length >= 1, "Hero highlight chip missing data-action='open-schedule'");
  openSchedBtns[0].click();
  assert.ok(
    bodyOf(card.shadowRoot.innerHTML).includes('data-expanded="true"'),
    "Clicking hero highlight chip must expand schedule drawer",
  );
}

// 18. WS error retry recovery + disconnectedCallback() timer cleanup
{
  let wsAttempts = 0;
  const callWS = (msg) => {
    if (msg.type === "aula_smart/get_rich_data") {
      wsAttempts += 1;
      if (wsAttempts === 1) return Promise.reject(new Error("temporary WS error"));
      return Promise.resolve({
        today: "2026-12-14",
        updated: "2026-12-14T09:00:00+01:00",
        birthdays: [{ date: "2026-12-15", name: "Lærke (8)", child: "Freja", days_until: 1 }],
        meetings: [],
        week_plans: {},
        week_schedules: {},
        sleep_by_child: {},
        dismissed_items: [],
      });
    }
    return Promise.resolve({ ok: true });
  };
  const husk = {
    state: "0",
    attributes: {
      today: "2026-12-14",
      active_day: "2026-12-14",
      active_day_label: "I dag",
      updated: "2026-12-14T09:00:00+01:00",
      children_status: [{ name: "Freja", institution_type: "school" }],
      items: [],
      active_day_items: [],
    },
  };
  const card = new CardClass();
  card.setConfig({ title: "Skole & Husk", layout: "standard", demo_children: 0 });
  card.hass = { callWS, states: { "sensor.aula_smart_local_husk": husk } };
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(wsAttempts, 1, "First WS attempt should have run");
  assert.equal(card._richFetchedKey, null, "Failed WS call must reset _richFetchedKey so retry can succeed");
  assert.ok(card._richRetryTimer !== null, "Failed WS call must schedule bounded retry timer");

  // Force retry now -> second attempt succeeds and renders birthday
  card._maybeFetchRichData(husk, true);
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(wsAttempts, 2, "Retry attempt should have run");
  const retryBmToggle = card.shadowRoot.querySelectorAll("[data-action='toggle-bm']")[0];
  assert.ok(retryBmToggle, "Recovered rich data must render Birthdays & Meetings strip toggle");
  retryBmToggle.click();
  assert.ok(card.shadowRoot.innerHTML.includes("Lærke (8)"), "Recovered rich data must render");

  // disconnectedCallback() clears all active timers cleanly
  card._toastTimer = setTimeout(() => {}, 60000);
  card._copiedTimer = setTimeout(() => {}, 60000);
  card._refreshTimer = setTimeout(() => {}, 60000);
  card._highlightTimer = setTimeout(() => {}, 60000);
  card._richRetryTimer = setTimeout(() => {}, 60000);
  card._demoSlipTimer = setTimeout(() => {}, 60000);
  card.disconnectedCallback();
  assert.equal(card._toastTimer, null, "disconnectedCallback must clear _toastTimer");
  assert.equal(card._copiedTimer, null, "disconnectedCallback must clear _copiedTimer");
  assert.equal(card._refreshTimer, null, "disconnectedCallback must clear _refreshTimer");
  assert.equal(card._highlightTimer, null, "disconnectedCallback must clear _highlightTimer");
  assert.equal(card._richRetryTimer, null, "disconnectedCallback must clear _richRetryTimer");
  assert.equal(card._demoSlipTimer, null, "disconnectedCallback must clear _demoSlipTimer");
}

// 19. Danish æ/ø/å To-Do slugging (Søren, Åse, Lærke) + prefix boundary safety (Bo vs Bodil)
{
  const card = new CardClass();
  card.setConfig({ title: "Skole & Husk", layout: "standard", demo_children: 0 });
  card.hass = {
    states: {
      "todo.aula_smart_local_pakkeliste_soren": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_ase": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_laerke": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_bodil": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_bo": { state: "1", attributes: {} },
    },
  };
  assert.equal(card._findTodoEntityId("Søren", false), "todo.aula_smart_local_pakkeliste_soren");
  assert.equal(card._findTodoEntityId("Åse", false), "todo.aula_smart_local_pakkeliste_ase");
  assert.equal(card._findTodoEntityId("Lærke", false), "todo.aula_smart_local_pakkeliste_laerke");
  assert.equal(card._findTodoEntityId("Bo", false), "todo.aula_smart_local_pakkeliste_bo");
  assert.equal(card._findTodoEntityId("Bodil", false), "todo.aula_smart_local_pakkeliste_bodil");
}

// 20. P2: safeSmsHref hardening & zero capture="environment" in card source
{
  assert.ok(
    !srcBuf.toString("utf8").includes('capture="environment"'),
    'aula-smart-card.js must NOT contain capture="environment"',
  );

  const card = new CardClass();
  card.setConfig({ title: "Skole & Husk", layout: "wall_tablet", demo_children: 0 });
  card.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: { today: "2026-12-14", active_day: "2026-12-14", items: [], active_day_items: [] },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "3",
        attributes: {
          items: [
            {
              id: "sms-good",
              child: "Freja",
              deadline: "2026-12-15",
              type: "svarfrist",
              stream: "parent_task",
              title: "Svar med sikker SMS",
              rsvp_phone: "+4520304050",
              sms_rsvp_href: "sms:+4520304050?body=Ja%20tak",
              completed: false,
            },
            {
              id: "sms-bad-body",
              child: "Freja",
              deadline: "2026-12-15",
              type: "svarfrist",
              stream: "parent_task",
              title: "Svar med ondsindet body",
              sms_rsvp_href: "sms:20304050?body=<script>alert(1)</script>",
              rsvp_phone: "20304050",
              completed: false,
            },
            {
              id: "sms-bad-short",
              child: "Freja",
              deadline: "2026-12-15",
              type: "svarfrist",
              stream: "parent_task",
              title: "Svar med ugyldigt nummer",
              sms_rsvp_href: "sms:12",
              rsvp_phone: "12",
              completed: false,
            },
          ],
        },
      },
    },
  };
  const body = bodyOf(card.shadowRoot.innerHTML);
  assert.ok(body.includes('href="sms:+4520304050?body=Ja%20tak"'), "Valid sms:+45... with safe body must be preserved");
  assert.ok(!body.includes("sms:20304050?body="), "SMS href with angle brackets in body must be rejected");
  assert.ok(body.includes('href="sms:20304050"'), "Rejected unsafe SMS href must fall back to clean rsvp_phone");
  assert.ok(!body.includes('href="sms:12"'), "Too-short SMS number (<4 digits) must be rejected");
}

// 19. Daycare mode, degraded banner, Scan seddel, and feedback links: engine_degraded banner, daycare-only mode + compact sleep chip,
//     Scan seddel mobilepay/rsvp/warning + sole child pre-select, feedback-link rel/URL,
//     and Ida vs Frida To-Do boundary.
{
  // 19a) engine_degraded banner
  const degCard = new CardClass();
  degCard.setConfig({ layout: "standard" });
  degCard.hass = {
    states: {
      "sensor.aula_smart_local_husk": {
        state: "1",
        attributes: {
          today: "2026-12-14",
          active_day: "2026-12-14",
          active_day_label: "I dag",
          engine_degraded: true,
          children_status: [{ name: "Freja", institution_type: "school", presence_state: "Kommet" }],
          items: [{ id: "d1", child: "Freja", date: "2026-12-14", type: "husk", title: "Madpakke", completed: false }],
          active_day_items: [{ id: "d1", child: "Freja", date: "2026-12-14", type: "husk", title: "Madpakke", completed: false }],
        },
      },
    },
  };
  const degBody = bodyOf(degCard.shadowRoot.innerHTML);
  assert.ok(
    degBody.includes("Lokal analyse-motor svarer ikke lige nu"),
    "engine_degraded: true must render degraded engine banner",
  );

  // 19b) Daycare-only mode (hidden empty Ugeplan tab + 'Dagtilbud & Husk' + compact 💤 sleep chip)
  const daycareStates = {
    "sensor.aula_smart_local_husk": {
      state: "1",
      attributes: {
        today: "2026-12-14",
        active_day: "2026-12-14",
        active_day_label: "I dag",
        children_status: [
          {
            name: "Nora",
            institution_type: "kindergarten",
            presence_state: "Kommet",
            sleep_today: "12:15–13:45 (1t 30m)",
          },
        ],
        items: [
          {
            id: "dc1",
            child: "Nora",
            date: "2026-12-14",
            type: "husk",
            title: "Ekstra sutsko",
            quote: "Husk ekstra sutsko til stuen",
            completed: false,
          },
        ],
        active_day_items: [
          {
            id: "dc1",
            child: "Nora",
            date: "2026-12-14",
            type: "husk",
            title: "Ekstra sutsko",
            quote: "Husk ekstra sutsko til stuen",
            completed: false,
          },
        ],
      },
    },
  };
  const dcStd = new CardClass();
  dcStd.setConfig({ layout: "standard" });
  dcStd.hass = { states: daycareStates };
  const dcStdBody = bodyOf(dcStd.shadowRoot.innerHTML);
  assert.ok(dcStdBody.includes("Dagtilbud &amp; Husk") || dcStdBody.includes("Dagtilbud & Husk"), "Daycare-only default title must be 'Dagtilbud & Husk'");
  assert.ok(!dcStdBody.includes('data-tab="weekplan"'), "Daycare-only mode with empty weekplan must hide Ugeplan tab");

  const dcCompact = new CardClass();
  dcCompact.setConfig({ layout: "compact" });
  dcCompact.hass = { states: daycareStates };
  const dcCompactBody = bodyOf(dcCompact.shadowRoot.innerHTML);
  assert.ok(
    dcCompactBody.includes('class="st-sleep"') && dcCompactBody.includes("💤"),
    "Compact layout must render 💤 sleep chip (.st-sleep) for daycare child",
  );

  // 19c) feedback-link in footer (standard & wall_tablet) AND expanded ⓘ quote drawer
  assert.ok(
    dcStdBody.includes('class="feedback-link"') &&
      dcStdBody.includes('href="https://github.com/DKAnord/aula-smart-ha/issues/new/choose"') &&
      dcStdBody.includes('rel="noopener noreferrer"'),
    "Standard footer must include safe feedback-link to DKAnord/aula-smart-ha/issues/new/choose",
  );
  const dcQuoteBtn = dcStd.shadowRoot.querySelectorAll("[data-action='quote']")[0];
  assert.ok(dcQuoteBtn, "Missing quote button on daycare item");
  dcQuoteBtn.click();
  const dcQuoteBody = bodyOf(dcStd.shadowRoot.innerHTML);
  const quoteDrawerIdx = dcQuoteBody.indexOf("Husk ekstra sutsko til stuen");
  const fbInDrawerIdx = dcQuoteBody.indexOf("https://github.com/DKAnord/aula-smart-ha/issues/new/choose", quoteDrawerIdx);
  assert.ok(quoteDrawerIdx > -1 && fbInDrawerIdx > quoteDrawerIdx, "Expanded ⓘ quote drawer must contain feedback-link");

  const tabletFb = new CardClass();
  tabletFb.setConfig({ layout: "wall_tablet", demo_children: 2 });
  const tabletFbBody = bodyOf(tabletFb.shadowRoot.innerHTML);
  assert.ok(
    tabletFbBody.includes('class="feedback-link"') &&
      tabletFbBody.includes('href="https://github.com/DKAnord/aula-smart-ha/issues/new/choose"') &&
      tabletFbBody.includes('rel="noopener noreferrer"'),
    "wall_tablet footer must include safe feedback-link",
  );

  // 19d) Scan seddel: uploads via authenticated HTTP multipart (fetchWithAuth), NOT WebSocket;
  //      preserves mobilepay_box / rsvp_phone / amount_dkk / sms_rsvp_href, renders extraction.warning,
  //      pre-selects sole child, shows 10 MB limit, and rejects >10 MB + HTTP 413 cleanly!
  const scanWsCalls = [];
  const scanFetchCalls = [];
  let nextUploadResp = {
    ok: true,
    status: 200,
    json: async () => ({
      ok: true,
      extraction: {
        method: "image_ocr",
        warning: "Sløret foto — tjek venligst dato og MobilePay-nummer",
      },
      draft_actions: [
        {
          title: "Betal 75 kr. til klassekassen",
          deadline: "2026-12-14",
          date: "2026-12-18",
          type: "betaling",
          mobilepay_box: "4455AB",
          amount_dkk: 75,
          rsvp_phone: "+4520304050",
          sms_rsvp_href: "sms:+4520304050?body=Ja",
        },
      ],
    }),
  };
  const scanCard = new CardClass();
  scanCard.setConfig({ layout: "standard" });
  scanCard.hass = {
    fetchWithAuth: (url, init) => {
      scanFetchCalls.push({ url, init });
      return Promise.resolve(nextUploadResp);
    },
    callWS: (msg) => {
      scanWsCalls.push(msg);
      if (msg.type === "aula_smart/get_rich_data") {
        return Promise.resolve({
          week_plans: {},
          week_schedules: {},
          birthdays: [],
          meetings: [],
          sleep_by_child: {},
          rsvp_contacts: {
            "rich-rsvp-1": {
              rsvp_phone: "+4520304050",
              sms_rsvp_href: "sms:+4520304050?body=Ja%20fra%20WS",
            },
            "rich-rsvp-bad": {
              rsvp_phone: "12",
              sms_rsvp_href: "javascript:alert(1)",
            },
          },
          mobilepay_contacts: {
            "rich-mp-1": "20304050",
          },
          dismissed_items: [],
        });
      }
      if (msg.type === "aula_smart/save_draft") {
        return Promise.resolve({ ok: true, saved_count: msg.items.length });
      }
      return Promise.resolve({ ok: true });
    },
    states: {
      "sensor.aula_smart_local_husk": {
        state: "0",
        attributes: {
          today: "2026-12-14",
          active_day: "2026-12-14",
          children_status: [{ name: "Freja", institution_type: "school", presence_state: "Kommet" }],
          items: [],
          active_day_items: [],
        },
      },
      "sensor.aula_smart_local_foraeldreopgaver": {
        state: "2",
        attributes: {
          items: [
            {
              id: "rich-rsvp-1",
              child: "Freja",
              deadline: "2026-12-15",
              type: "svarfrist",
              stream: "parent_task",
              title: "Svar via WS rich_data",
              completed: false,
            },
            {
              id: "rich-rsvp-bad",
              child: "Freja",
              deadline: "2026-12-16",
              type: "svarfrist",
              stream: "parent_task",
              title: "Ugyldig WS link",
              completed: false,
            },
            {
              id: "rich-mp-1",
              child: "Freja",
              deadline: "2026-12-17",
              type: "betaling",
              stream: "parent_task",
              title: "Klassekasse",
              mobilepay_box: null,
              amount_dkk: 65,
              completed: false,
            },
          ],
        },
      },
    },
  };
  await new Promise((r) => setTimeout(r, 10));
  scanCard._tab = "tasks";
  scanCard._render();
  const richBody = bodyOf(scanCard.shadowRoot.innerHTML);
  assert.ok(
    richBody.includes('href="sms:+4520304050?body=Ja%20fra%20WS"'),
    "SMS button must render from get_rich_data rsvp_contacts even when sensor attributes omit phone",
  );
  assert.ok(
    !richBody.includes("javascript:alert(1)") && !richBody.includes('href="sms:12"'),
    "Unsafe SMS link from rsvp_contacts must still be rejected",
  );
  assert.ok(
    richBody.includes('data-action="copy-mp" data-box="20304050"') &&
      richBody.includes("MobilePay 20304050 · 65 kr."),
    "MobilePay copy button must render from get_rich_data mobilepay_contacts even when sensor attribute omits phone",
  );
  const openScanBtn = scanCard.shadowRoot.querySelectorAll("[data-action='open-scanner']")[0];
  assert.ok(openScanBtn, "Missing open-scanner button");
  openScanBtn.click();
  const pickBody = bodyOf(scanCard.shadowRoot.innerHTML);
  assert.ok(pickBody.includes("maks 10 MB"), "Upload dropzone must state maks 10 MB");
  assert.ok(!pickBody.includes("7,5 MB") && !pickBody.includes("7.5 MB"), "Old 7.5 MB text must be removed");
  assert.strictEqual(scanCard._effectiveScannerChild(), "Freja", "Sole child must be pre-selected in Scan seddel");

  const sampleFile = new Blob([new Uint8Array(1024)], { type: "image/jpeg" });
  sampleFile.name = "seddel.jpg";
  await scanCard._handleSlipFile(sampleFile);

  assert.strictEqual(scanWsCalls.find((c) => c.type === "aula_smart/parse_upload"), undefined, "Upload must NOT use WebSocket");
  assert.strictEqual(scanFetchCalls.length, 1, "Upload must POST via hass.fetchWithAuth");
  assert.strictEqual(scanFetchCalls[0].url, "/api/aula_smart/parse_upload");
  assert.strictEqual(scanFetchCalls[0].init.method, "POST");
  assert.ok(scanFetchCalls[0].init.body instanceof FormData, "Upload body must be FormData");
  assert.strictEqual(scanFetchCalls[0].init.body.get("child"), "Freja", "FormData must include pre-selected sole child Freja");
  assert.strictEqual(scanFetchCalls[0].init.body.get("filename"), "seddel.jpg");
  assert.strictEqual(scanFetchCalls[0].init.body.get("mime_type"), "image/jpeg");
  assert.ok(scanFetchCalls[0].init.body.get("file"), "FormData must include file part");
  const scanReviewBody = bodyOf(scanCard.shadowRoot.innerHTML);
  assert.ok(
    scanReviewBody.includes('class="scanner-warn"') && scanReviewBody.includes("Sløret foto"),
    "Scan seddel review must render extraction.warning inside .scanner-warn",
  );
  assert.strictEqual(scanCard._scannerDrafts[0].mobilepay_box, "4455AB", "Draft must preserve mobilepay_box");
  assert.strictEqual(scanCard._scannerDrafts[0].rsvp_phone, "+4520304050", "Draft must preserve rsvp_phone");
  assert.strictEqual(scanCard._scannerDrafts[0].amount_dkk, 75, "Draft must preserve amount_dkk");
  assert.strictEqual(scanCard._scannerDrafts[0].child, "Freja", "Draft must default to pre-selected sole child");

  await scanCard._saveSlipDrafts();
  const saveDraftCall = scanWsCalls.find((c) => c.type === "aula_smart/save_draft");
  assert.ok(saveDraftCall && saveDraftCall.items.length === 1, "save_draft must be called with 1 item");
  assert.strictEqual(saveDraftCall.items[0].date, "2026-12-18");
  assert.strictEqual(saveDraftCall.items[0].deadline, "2026-12-14");
  assert.ok(scanReviewBody.includes('data-field="deadline"'), "Separate deadline must be editable");
  assert.strictEqual(saveDraftCall.items[0].mobilepay_box, "4455AB", "save_draft must preserve mobilepay_box");
  assert.strictEqual(saveDraftCall.items[0].rsvp_phone, "+4520304050", "save_draft must preserve rsvp_phone");
  assert.strictEqual(saveDraftCall.items[0].amount_dkk, 75, "save_draft must preserve amount_dkk");
  assert.strictEqual(saveDraftCall.items[0].sms_rsvp_href, "sms:+4520304050?body=Ja", "save_draft must preserve sms_rsvp_href");

  // Reject > 10 MB client-side without calling fetchWithAuth
  scanFetchCalls.length = 0;
  await scanCard._handleSlipFile({ name: "too-big.pdf", type: "application/pdf", size: 10 * 1024 * 1024 + 1 });
  assert.strictEqual(scanFetchCalls.length, 0, ">10 MB file must be rejected before HTTP upload");
  assert.strictEqual(scanCard._scannerStep, "error");
  assert.ok(scanCard._scannerError.includes("10 MB"), "Size error must reference 10 MB");

  // Handle HTTP 413 cleanly even with non-JSON body
  nextUploadResp = { ok: false, status: 413, json: async () => { throw new Error("not json"); } };
  await scanCard._handleSlipFile(sampleFile);
  assert.strictEqual(scanCard._scannerStep, "error");
  assert.ok(scanCard._scannerError.includes("10 MB"), "HTTP 413 must show 10 MB error");

  // 19e) Ida vs Frida To-Do boundary: Ida must NEVER match todo.aula_smart_local_pakkeliste_frida!
  const boundaryCard = new CardClass();
  boundaryCard.setConfig({ layout: "standard" });
  boundaryCard.hass = {
    states: {
      "todo.aula_smart_local_pakkeliste_frida": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste": { state: "2", attributes: {} },
    },
  };
  assert.strictEqual(
    boundaryCard._findTodoEntityId("Ida", false),
    "todo.aula_smart_local_pakkeliste",
    "Ida must NOT match todo.aula_smart_local_pakkeliste_frida (must fall back to family list)",
  );
  assert.strictEqual(
    boundaryCard._findTodoEntityId("Frida", false),
    "todo.aula_smart_local_pakkeliste_frida",
    "Frida must match todo.aula_smart_local_pakkeliste_frida",
  );
  boundaryCard.hass = {
    states: {
      "todo.aula_smart_local_pakkeliste_frida": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_ida": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste": { state: "2", attributes: {} },
    },
  };
  assert.strictEqual(
    boundaryCard._findTodoEntityId("Ida", false),
    "todo.aula_smart_local_pakkeliste_ida",
    "Ida must match exact todo.aula_smart_local_pakkeliste_ida when present",
  );
}

// 20) Hardening regression tests: contrast, box-sizing, unknown state, detach/reattach,
//     cache key + demo OCR draft clearing, scanner draft aria-labels, detached retry guard.
{
  // 20a) CSS hardening checks
  const styleCard = new CardClass();
  styleCard.setConfig({ layout: "standard", demo_children: 1 });
  const cssHtml = styleCard.shadowRoot.innerHTML;
  assert.ok(!/\.circ-meta\s*\{[^}]*opacity:\s*0\.9/.test(cssHtml), ".circ-meta must not apply opacity: 0.9");
  assert.ok(!/\.feedback-link\s*\{[^}]*opacity:\s*0\.85/.test(cssHtml), ".feedback-link must not apply opacity: 0.85");
  assert.ok(/\.cc-sleep\s*\{[^}]*box-sizing:\s*border-box/.test(cssHtml), ".cc-sleep must use box-sizing: border-box");
  assert.ok(/\.day-bar-count\s*\{[^}]*rgba\(0,\s*0,\s*0,\s*0\.24\)/.test(cssHtml), ".day-bar-count must use dark scrim for WCAG contrast");
  assert.ok(/@container\s*\(max-width:\s*340px\)/.test(cssHtml), "Must include narrow 340px container rule for .row/.quote-panel/.seg-toggle");
  assert.ok(/\.sch-row\.hl-gear\s+\.sch-row-note[\s\S]*color:\s*var\(--txt\)/.test(cssHtml), "Highlighted .sch-row-note must use var(--txt)");

  // 20b) state === "unknown" renders awaiting-data UI (not healthy/idle copy)
  const unkCard = new CardClass();
  unkCard.setConfig({ layout: "standard", husk_entity: "sensor.aula_smart_local_husk" });
  unkCard.hass = {
    states: {
      "sensor.aula_smart_local_husk": { state: "unknown", attributes: { items: [], today: "2026-12-19" } },
    },
  };
  const unkHtml = unkCard.shadowRoot.innerHTML;
  assert.ok(
    unkHtml.includes("Afventer synkronisering") || unkHtml.includes("Venter på data"),
    "state === 'unknown' must show awaiting-data state instead of idle copy",
  );

  // 20c) Detach resets transient flags (_refreshing, _copiedBox, _toast, _richLoading)
  const detCard = new CardClass();
  detCard.setConfig({ layout: "standard", demo_children: 1 });
  detCard._refreshing = true;
  detCard._copiedBox = "1234AB";
  detCard._toast = { text: "Gemt", undoId: "", tone: "ok" };
  detCard._richLoading = true;
  detCard._richFetchedKey = "auto::t1";
  detCard.disconnectedCallback();
  assert.strictEqual(detCard._refreshing, false, "disconnectedCallback must reset _refreshing");
  assert.strictEqual(detCard._copiedBox, "", "disconnectedCallback must reset _copiedBox");
  assert.strictEqual(detCard._toast, null, "disconnectedCallback must reset _toast");
  assert.strictEqual(detCard._richLoading, false, "disconnectedCallback must reset _richLoading");
  assert.strictEqual(detCard._richFetchedKey, null, "disconnectedCallback must clear optimistic _richFetchedKey when interrupted mid-flight");

  // 20d) _showToast is a no-op while detached
  detCard._showToast("Should not appear", { tone: "error" });
  assert.strictEqual(detCard._toast, null, "_showToast must ignore calls when detached");
  assert.strictEqual(detCard._toastTimer, null, "_showToast must not schedule timers when detached");

  // 20e) _maybeFetchRichData cache key includes husk_entity & setConfig clears stale demo drafts
  let wsFetches = 0;
  let rejectFetch = null;
  const swCard = new CardClass();
  swCard.setConfig({ layout: "standard", demo_children: 2 });
  swCard._scannerOpen = true;
  swCard._scannerStep = "review";
  swCard._scannerDrafts = [{ include: true, title: "Demo seddel", date: "2026-12-19", type: "husk", child: "Freja" }];
  swCard.shadowRoot.innerHTML = "";
  swCard._render();
  assert.ok(swCard.shadowRoot.innerHTML.includes('aria-label="Titel for punkt 1"'), "Draft title input must have aria-label");
  assert.ok(swCard.shadowRoot.innerHTML.includes('aria-label="Dato for punkt 1"'), "Draft date input must have aria-label");
  assert.ok(swCard.shadowRoot.innerHTML.includes('aria-label="Type for punkt 1"'), "Draft type select must have aria-label");
  assert.ok(swCard.shadowRoot.innerHTML.includes('aria-label="Barn for punkt 1"'), "Draft child select must have aria-label");

  swCard.hass = {
    states: {
      "sensor.husk_a": { state: "1", attributes: { updated: "2026-12-19T12:00:00", items: [] } },
      "sensor.husk_b": { state: "1", attributes: { updated: "2026-12-19T12:00:00", items: [] } },
    },
    callWS: () => {
      wsFetches += 1;
      return new Promise((_res, rej) => { rejectFetch = rej; });
    },
  };
  swCard.setConfig({ layout: "standard", demo_children: 0, husk_entity: "sensor.husk_a" });
  assert.strictEqual(swCard._scannerOpen, false, "Switching demo->live must close scanner modal");
  assert.strictEqual(swCard._scannerDrafts.length, 0, "Switching demo->live must clear stale demo OCR drafts");
  assert.strictEqual(wsFetches, 1, "Switching demo->live must immediately fetch rich data");
  assert.ok(String(swCard._richFetchedKey).startsWith("sensor.husk_a::"), "Rich cache key must include husk_entity");

  swCard.setConfig({ layout: "standard", demo_children: 0, husk_entity: "sensor.husk_b" });
  assert.strictEqual(wsFetches, 2, "Switching husk_entity with identical updated timestamp must refetch rich data");
  assert.ok(String(swCard._richFetchedKey).startsWith("sensor.husk_b::"), "Rich cache key must update to new husk_entity");

  // Detached scheduleRetry guard: rejecting old fetch after detach must not schedule retry timer
  swCard.disconnectedCallback();
  const prevRetryCount = swCard._richRetryCount;
  rejectFetch(new Error("late failure"));
  await new Promise((r) => setTimeout(r, 10));
  assert.strictEqual(swCard._richRetryCount, prevRetryCount, "Detached scheduleRetry must not mutate _richRetryCount");
  assert.strictEqual(swCard._richRetryTimer, null, "Detached scheduleRetry must not arm timer");

  // 20f) _findTodoEntityId prioritizes todo.aula_smart_local_* / todo.aula_smart_* over unrelated household lists
  //      and picks family *_pakkeliste instead of pakkeKeys[0] for shared (child === "") items
  const prioCard = new CardClass();
  prioCard.setConfig({ layout: "standard" });
  prioCard.hass = {
    states: {
      "todo.ferie_pakkeliste": { state: "3", attributes: {} },
      "todo.ferie_pakkeliste_emil": { state: "1", attributes: {} },
      "todo.hus_foraeldreopgaver": { state: "2", attributes: {} },
      "todo.aula_smart_pakkeliste": { state: "2", attributes: {} },
      "todo.aula_smart_pakkeliste_emil": { state: "1", attributes: {} },
      "todo.aula_smart_foraeldreopgaver": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste_emil": { state: "1", attributes: {} },
      "todo.aula_smart_local_pakkeliste": { state: "2", attributes: {} },
      "todo.aula_smart_local_foraeldreopgaver": { state: "1", attributes: {} },
    },
  };
  assert.strictEqual(
    prioCard._findTodoEntityId("", false),
    "todo.aula_smart_local_pakkeliste",
    "Shared item (child === '') must pick family todo.aula_smart_local_pakkeliste instead of pakkeKeys[0] or ferie_pakkeliste",
  );
  assert.strictEqual(
    prioCard._findTodoEntityId("Emil", false),
    "todo.aula_smart_local_pakkeliste_emil",
    "Child item must prioritize todo.aula_smart_local_pakkeliste_emil over ferie/aula_smart",
  );
  assert.strictEqual(
    prioCard._findTodoEntityId("Maja", false),
    "todo.aula_smart_local_pakkeliste",
    "Unmatched child must fall back to Aula family *_pakkeliste, never todo.ferie_pakkeliste",
  );
  assert.strictEqual(
    prioCard._findTodoEntityId("", true),
    "todo.aula_smart_local_foraeldreopgaver",
    "Parent task must prioritize todo.aula_smart_local_foraeldreopgaver",
  );

  // Also test todo.aula_smart_* tier when todo.aula_smart_local_* is absent
  prioCard.hass = {
    states: {
      "todo.ferie_pakkeliste": { state: "3", attributes: {} },
      "todo.aula_smart_pakkeliste_emil": { state: "1", attributes: {} },
      "todo.aula_smart_pakkeliste": { state: "2", attributes: {} },
      "todo.aula_smart_foraeldreopgaver": { state: "1", attributes: {} },
    },
  };
  assert.strictEqual(prioCard._findTodoEntityId("", false), "todo.aula_smart_pakkeliste");
  assert.strictEqual(prioCard._findTodoEntityId("Emil", false), "todo.aula_smart_pakkeliste_emil");
  assert.strictEqual(prioCard._findTodoEntityId("", true), "todo.aula_smart_foraeldreopgaver");

  // Optional entry_id card config forwards entry_id to WS commands
  const seenWs = [];
  const multiCard = new CardClass();
  multiCard.setConfig({ layout: "standard", entry_id: "entry_aula_2" });
  multiCard.hass = {
    states: {
      "sensor.aula_smart_local_husk": { state: "0", attributes: { updated: "2026-12-25T08:00:00", items: [] } },
    },
    callWS: (msg) => {
      seenWs.push(msg);
      return Promise.resolve({ ok: true });
    },
  };
  assert.strictEqual(seenWs.length, 1);
  assert.strictEqual(seenWs[0].entry_id, "entry_aula_2");
}

console.log("PASS: test_card_render.mjs (v0.6.0 Papir & Ler redesign, Hero highlights, live sync-clock, source_unavailable & engine_degraded & 0-entity banners, WS retry + disconnectedCallback, Danish æ/ø/å + Ida/Frida To-Do boundary, safeSmsHref hardening, daycare-only mode + compact sleep chip, Scan seddel mobilepay/rsvp/warning + sole child, collapsed _bmOpen default, feedback-link rel/URL, Ugens radar, dark/light mode, posts opt-in hint, WS hydration, Ugeplan + Tap-to-Source, Man-Fre schedule, birthdays/meetings, search, dismiss/undo, XSS & auto-height checks passed)");
