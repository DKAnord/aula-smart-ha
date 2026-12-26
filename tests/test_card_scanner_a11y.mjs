#!/usr/bin/env node
/**
 * Wave 13 keyboard accessibility tests for custom:aula-smart-card:
 * - Scanner modal Escape close + focus return to opener
 * - Scanner modal Tab / Shift+Tab focus trap
 * - Roving ArrowLeft / ArrowRight / Home / End + tabindex on role="tablist" tabs
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SRC_CARD = path.resolve(
  __dirname,
  "..",
  "custom_components",
  "aula_smart",
  "frontend",
  "aula-smart-card.js",
);

class FocusableShadowRoot {
  constructor() {
    this._html = "";
    this._cache = new Map();
    this.activeElement = null;
  }
  get innerHTML() {
    return this._html;
  }
  set innerHTML(val) {
    this._html = String(val ?? "");
    this._cache = new Map();
    this.activeElement = null;
  }
  querySelectorAll(selector) {
    if (this._cache.has(selector)) return this._cache.get(selector);
    const attrMatch = selector.match(/^\[([a-z0-9-]+)(?:=['"]([^'"]+)['"])?\]$/i);
    if (!attrMatch) return [];
    const [, attrName, attrVal] = attrMatch;
    const tagRe = /<([a-z0-9-]+)\b([^>]*)>/gi;
    const matches = [];
    const root = this;
    let m;
    while ((m = tagRe.exec(this._html)) !== null) {
      const attrsStr = m[2];
      const valRe = new RegExp(`\\b${attrName}=["']([^"']*)["']`, "i");
      const hit = attrsStr.match(valRe);
      if (!hit) continue;
      if (attrVal !== undefined && hit[1] !== attrVal) continue;
      const el = {
        tagName: m[1].toUpperCase(),
        _attrs: attrsStr,
        getAttribute(name) {
          const r = new RegExp(`\\b${name}=["']([^"']*)["']`, "i");
          const h = attrsStr.match(r);
          return h ? h[1] : null;
        },
        addEventListener(ev, fn) {
          this._handlers = this._handlers || {};
          this._handlers[ev] = this._handlers[ev] || [];
          this._handlers[ev].push(fn);
        },
        focus() {
          root.activeElement = this;
        },
        click() {
          for (const fn of this._handlers?.click || []) fn({});
        },
        dispatchKey(key, extra = {}) {
          let prevented = false;
          const ev = {
            key,
            shiftKey: Boolean(extra.shiftKey),
            target: extra.target || this,
            preventDefault() {
              prevented = true;
            },
            stopPropagation() {},
          };
          for (const fn of this._handlers?.keydown || []) fn(ev);
          return prevented;
        },
      };
      matches.push(el);
    }
    this._cache.set(selector, matches);
    return matches;
  }
}

class FakeHTMLElement {
  attachShadow() {
    this.shadowRoot = new FocusableShadowRoot();
    return this.shadowRoot;
  }
}

function createDemoCard() {
  const registry = new Map();
  const sandbox = {
    HTMLElement: FakeHTMLElement,
    customElements: {
      get: (n) => registry.get(n),
      define: (n, cls) => registry.set(n, cls),
    },
    window: {},
    navigator: { clipboard: { writeText: () => Promise.resolve() } },
    document: {},
    console: { info: () => {}, warn: console.warn, error: console.error },
    setTimeout,
    clearTimeout,
  };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(fs.readFileSync(SRC_CARD, "utf8"), sandbox, { filename: SRC_CARD });
  const CardClass = registry.get("aula-smart-card");
  assert.ok(CardClass);
  const card = new CardClass();
  card.setConfig({ demo_children: 3, show_slip_scanner: true });
  card.hass = { states: {}, themes: { darkMode: false } };
  return card;
}

// 1. Scanner modal: open focuses close button, Tab/Shift+Tab traps focus, Escape closes & restores focus
{
  const card = createDemoCard();
  const openers = card.shadowRoot.querySelectorAll("[data-action='open-scanner']");
  assert.ok(openers.length >= 1, "Expected open-scanner button");
  openers[0].click();

  const modals = card.shadowRoot.querySelectorAll("[data-scanner-modal]");
  assert.equal(modals.length, 1, "Expected scanner modal to render");
  assert.equal(
    card.shadowRoot.activeElement?.getAttribute("data-action"),
    "close-scanner",
    "Opening scanner modal should focus close-scanner button",
  );

  // Shift+Tab from first focusable (close-scanner) wraps to last focusable (scanner-demo-sample)
  const closeBtn = card.shadowRoot.querySelectorAll("[data-action='close-scanner']")[0];
  const preventedBack = modals[0].dispatchKey("Tab", { shiftKey: true, target: closeBtn });
  assert.equal(preventedBack, true, "Shift+Tab on first focusable must preventDefault");
  assert.equal(
    card.shadowRoot.activeElement?.getAttribute("data-action"),
    "scanner-demo-sample",
    "Shift+Tab must wrap to last scanner control",
  );

  // Tab from last focusable wraps back to first focusable (close-scanner)
  const lastBtn = card.shadowRoot.activeElement;
  const preventedFwd = modals[0].dispatchKey("Tab", { shiftKey: false, target: lastBtn });
  assert.equal(preventedFwd, true, "Tab on last focusable must preventDefault");
  assert.equal(
    card.shadowRoot.activeElement?.getAttribute("data-action"),
    "close-scanner",
    "Tab must wrap back to first scanner control",
  );

  // Escape closes modal and restores focus to open-scanner trigger
  const preventedEsc = modals[0].dispatchKey("Escape", { target: closeBtn });
  assert.equal(preventedEsc, true, "Escape must preventDefault");
  assert.equal(
    card.shadowRoot.querySelectorAll("[data-scanner-modal]").length,
    0,
    "Scanner modal must close on Escape",
  );
  assert.equal(
    card.shadowRoot.activeElement?.getAttribute("data-action"),
    "open-scanner",
    "Closing scanner modal on Escape must restore focus to opener",
  );
}

// 2. Roving tabindex + ArrowRight / ArrowLeft / End / Home across role="tablist" tabs
{
  const card = createDemoCard();
  let viewTabs = card.shadowRoot.querySelectorAll("[data-tab]");
  assert.ok(viewTabs.length >= 3, "Expected >=3 view tabs");
  assert.equal(viewTabs[0].getAttribute("tabindex"), "0");
  assert.equal(viewTabs[1].getAttribute("tabindex"), "-1");

  // ArrowRight moves active tab from index 0 ("active") -> index 1 ("week") and focuses it
  const preventedRight = viewTabs[0].dispatchKey("ArrowRight");
  assert.equal(preventedRight, true);
  viewTabs = card.shadowRoot.querySelectorAll("[data-tab]");
  assert.equal(viewTabs[1].getAttribute("aria-selected"), "true");
  assert.equal(viewTabs[1].getAttribute("tabindex"), "0");
  assert.equal(card.shadowRoot.activeElement?.getAttribute("data-tab"), "week");

  // End jumps to last tab, ArrowRight wraps around to index 0 ("active")
  const preventedEnd = viewTabs[1].dispatchKey("End");
  assert.equal(preventedEnd, true);
  viewTabs = card.shadowRoot.querySelectorAll("[data-tab]");
  const lastIdx = viewTabs.length - 1;
  assert.equal(viewTabs[lastIdx].getAttribute("aria-selected"), "true");

  viewTabs[lastIdx].dispatchKey("ArrowRight");
  viewTabs = card.shadowRoot.querySelectorAll("[data-tab]");
  assert.equal(viewTabs[0].getAttribute("aria-selected"), "true");
  assert.equal(card.shadowRoot.activeElement?.getAttribute("data-tab"), "active");

  // Filter-child tablist roving ArrowRight / Home
  let childTabs = card.shadowRoot.querySelectorAll("[data-action='filter-child']");
  assert.equal(childTabs.length, 4, "Alle + 3 demo children");
  assert.equal(childTabs[0].getAttribute("tabindex"), "0");
  childTabs[0].dispatchKey("ArrowRight");
  childTabs = card.shadowRoot.querySelectorAll("[data-action='filter-child']");
  assert.equal(childTabs[1].getAttribute("aria-selected"), "true");
  assert.equal(childTabs[1].getAttribute("tabindex"), "0");
  assert.equal(
    card.shadowRoot.activeElement?.getAttribute("data-child"),
    childTabs[1].getAttribute("data-child"),
  );
  childTabs[1].dispatchKey("Home");
  childTabs = card.shadowRoot.querySelectorAll("[data-action='filter-child']");
  assert.equal(childTabs[0].getAttribute("aria-selected"), "true");
}

console.log("PASS test_card_scanner_a11y.mjs (scanner focus trap + Escape + roving tablists)");
