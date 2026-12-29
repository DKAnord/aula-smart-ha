/**
 * Aula Smart Card v0.6.7 - bundled zero-config Lovelace card for DKAnord/aula-smart-ha.
 * Complete Local School & Daycare Experience in HA:
 * - Circadian header + smart weekend/next-school-day rollover + quick actions (🔍 📷 ↻)
 * - Adaptive zero-orphan 1–4+ child status strip + Daycare Sleep chip (💤)
 * - Parent-Task Spotlight + Booked Meeting Spotlight (🤝)
 * - Above-the-fold Tabs & Action List (3-way completion: pakket / udfoert / Set ✓)
 * - Ugeplan reader tab (Denne uge / Næste uge) + Tap-to-Source highlight
 * - Collapsible Schedule Strip with Dag | Uge (Man–Fre) toggle
 * - Upcoming Classmate Birthdays (🎂) & Booked Parent-Teacher Meetings (🤝)
 * - Dismiss Noise (Skjul) + 6s Undo Toast + Restore Hidden footer
 * - Local 2-step Paper Slip & PDF Scanner (OCR + skole-parser + editable draft review)
 * - Instant 0 ms local search across actions, posts, weekplans, schedule & birthdays
 * - 100% pick-and-choose Visual Card Editor (getConfigForm) & HA Sections auto-height
 */
const CARD_VERSION = "0.6.7";

const SVG_ICONS = {
  backpack: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6V5a3 3 0 0 1 6 0v1"/><rect x="5" y="6" width="14" height="15" rx="4"/><path d="M9 12h6"/><rect x="8.5" y="14.5" width="7" height="4" rx="1.2"/></svg>`,
  sun: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/></svg>`,
  moon: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>`,
  search: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`,
  camera: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 4h-5L7.5 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3.5z"/><circle cx="12" cy="13" r="3.2"/></svg>`,
  refresh: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>`,
  calendar: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="3"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>`,
  check: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>`,
  eye: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.6"/></svg>`,
  chevronRight: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>`,
  chevronDown: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>`,
  chevronUp: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6"/></svg>`,
  sparkles: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8-4.8-1.7 4.8-1.7z"/><path d="M19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/></svg>`,
};

function childDotVar(childName, allChildren = []) {
  const needle = String(childName || "").trim().toLowerCase();
  if (!needle) return "var(--child-1)";
  const idx = (allChildren || []).findIndex(
    (c) => String(c?.name || c || "").trim().toLowerCase() === needle,
  );
  if (idx >= 0) return `var(--child-${(idx % 4) + 1})`;
  let h = 0;
  for (let i = 0; i < needle.length; i += 1) h = (h * 31 + needle.charCodeAt(i)) >>> 0;
  return `var(--child-${(h % 4) + 1})`;
}

function formatSyncClock(updatedIso) {
  if (!updatedIso || typeof updatedIso !== "string") return "";
  const m = updatedIso.match(/T(\d{2}:\d{2})/);
  return m ? m[1] : "";
}

const TYPE_META = {
  husk: { icon: "🎒", label: "Husk" },
  tur: { icon: "🚌", label: "Tur" },
  foedselsdag: { icon: "🎂", label: "Fødselsdag" },
  betaling: { icon: "💳", label: "Betaling" },
  svarfrist: { icon: "📝", label: "Svarfrist" },
  aendring: { icon: "⚠️", label: "Ændring" },
};

const TYPE_ORDER = {
  aendring: 0,
  svarfrist: 1,
  betaling: 2,
  tur: 3,
  foedselsdag: 4,
  husk: 5,
};

const SLIP_TYPE_OPTIONS = [
  { value: "husk", label: "🎒 Husk / pakkeliste" },
  { value: "tur", label: "🚌 Tur / arrangement" },
  { value: "betaling", label: "💳 Betaling" },
  { value: "svarfrist", label: "📝 Svarfrist / tilmelding" },
  { value: "foedselsdag", label: "🎂 Fødselsdag" },
  { value: "aendring", label: "⚠️ Ændring" },
];

const BAG_EMOJI = [
  [/\b(?:svøm\w*|badetøj\w*|svømme\w*)\b/i, "🏊"],
  [/\b(?:bibliotek\w*|mini-?bib\w*|lånebøger\w*|læsebog\w*|bøger)\b/i, "📚"],
  [/\b(?:regntøj|termotøj|udetøj|flyverdragt|gummistøvler|vanter|ulddragt)\b/i, "🧥"],
  [/\b(?:madpakke|frokost|drikkedunk|guf|morgenmad)\b/i, "🍎"],
];

const SHORT_WEEKDAYS = ["Søn", "Man", "Tir", "Ons", "Tor", "Fre", "Lør"];
const FULL_WEEKDAYS = [
  "Søndag",
  "Mandag",
  "Tirsdag",
  "Onsdag",
  "Torsdag",
  "Fredag",
  "Lørdag",
];
const MON_FRI_ORDER = ["man", "tir", "ons", "tor", "fre"];

const INST_META = {
  school: { icon: "🏫", label: "Skole" },
  kindergarten: { icon: "🧸", label: "Børnehave" },
  nursery: { icon: "🧸", label: "Vuggestue" },
};

const CONFIG_LABELS = {
  title: "Korttitel",
  layout: "Layout",
  accent_theme: "Farvetema",
  child_filter: "Filtrer til ét barn (valgfri)",
  demo_children: "Demo-tilstand (0 = live data, 1–4 = demo-børn)",
  show_status_strip: "Vis børnestatus (kommet/SFO/hentet)",
  show_sleep_timeline: "Vis dagtilbud lur-chip (💤)",
  show_pack_progress: "Vis skoletaske-fremskridt",
  show_husk: "Vis huskeliste (I dag / I morgen / Kommende)",
  show_weekplan_tab: "Vis Ugeplan-fane (Denne uge / Næste uge)",
  show_parent_tasks: "Vis forældreopgaver",
  show_posts: "Vis opslag (Stille Indbakke)",
  show_schedule: "Vis skema (Dag & Uge Man–Fre)",
  show_birthdays_meetings: "Vis fødselsdage (🎂) & skole-hjem-samtaler (🤝)",
  show_slip_scanner: "Vis skoleseddel-scanner (📷 Scan / PDF)",
  show_search: "Vis lokal hurtigsøgning (🔍)",
  show_completed: "Vis afkrydsede punkter",
  show_refresh_button: "Vis opdater-knap (↻)",
  husk_entity: "Husk-sensor (auto-opdages hvis tom)",
  tasks_entity: "Forældreopgave-sensor (auto-opdages hvis tom)",
  posts_entity: "Opslag-sensor (auto-opdages hvis tom)",
  entry_id: "Integrations-ID / entry_id (valgfri ved flere instanser)",
};

const CONFIG_HELPERS = {
  child_filter: "Lad stå tom for hele familien, eller skriv f.eks. et barns navn.",
  demo_children: "Sæt til 1–4 for at afprøve layoutet med anonymiserede danske demodata.",
  husk_entity: "Standard: sensor.aula_smart_local_husk",
  tasks_entity: "Standard: sensor.aula_smart_local_foraeldreopgaver",
  posts_entity: "Standard: sensor.aula_smart_local_opslag",
  entry_id: "Lad stå tom medmindre du har flere Aula Smart (Local)-instanser.",
};

const DEFAULT_CONFIG = {
  title: "Skole & Husk",
  layout: "standard",
  accent_theme: "auto",
  child_filter: "",
  show_status_strip: true,
  show_sleep_timeline: true,
  show_pack_progress: true,
  show_husk: true,
  show_weekplan_tab: true,
  show_parent_tasks: true,
  show_posts: true,
  show_schedule: true,
  show_birthdays_meetings: true,
  show_slip_scanner: true,
  show_search: true,
  show_completed: true,
  show_refresh_button: true,
  demo_children: 0,
  husk_entity: "",
  tasks_entity: "",
  posts_entity: "",
  entry_id: "",
};

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const UPLOAD_API_PATH = "/api/aula_smart/parse_upload";

const FEEDBACK_ISSUES_URL =
  "https://github.com/DKAnord/aula-smart-ha/issues/new/choose";

const EXTRACTION_METHOD_LABELS = {
  image_ocr: "Billede (OCR)",
  pdf_text: "PDF-tekst",
  pdf_ocr: "PDF (OCR)",
};

function formatExtractionMethod(method) {
  const key = String(method || "").trim().toLowerCase();
  if (!key) return "";
  return EXTRACTION_METHOD_LABELS[key] || String(method).trim();
}

function childSlugVariants(name) {
  const raw = String(name || "").trim().toLowerCase();
  if (!raw) return [];
  const haSlug = raw
    .replace(/æ/g, "ae")
    .replace(/ø/g, "o")
    .replace(/å/g, "a")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  const dkSlug = raw
    .replace(/æ/g, "ae")
    .replace(/ø/g, "oe")
    .replace(/å/g, "aa")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  const simpleSlug = raw.replace(/\s+/g, "_");
  return [...new Set([raw, haSlug, dkSlug, simpleSlug].filter(Boolean))];
}

function childNamesMatch(a, b) {
  const sa = String(a || "").trim().toLowerCase();
  const sb = String(b || "").trim().toLowerCase();
  if (!sa || !sb) return false;
  if (sa === sb) return true;
  const va = childSlugVariants(sa);
  const vb = new Set(childSlugVariants(sb));
  return va.some((v) => vb.has(v));
}

function hasVisibleWeekplan(weekPlans, children) {
  if (!weekPlans || typeof weekPlans !== "object") return false;
  for (const c of children || []) {
    const plan = lookupCaseInsensitive(weekPlans, c?.name);
    if (
      plan &&
      (String(plan.current_html_clean || "").trim() ||
        String(plan.next_html_clean || "").trim())
    ) {
      return true;
    }
  }
  return false;
}

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function parseIsoParts(iso) {
  if (!iso || typeof iso !== "string" || iso.length < 10) return null;
  const parts = iso.slice(0, 10).split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const [y, m, d] = parts;
  return { y, m, d, dt: new Date(Date.UTC(y, m - 1, d)) };
}

function localTodayIso(now = new Date()) {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function addDaysIso(iso, delta) {
  const p = parseIsoParts(iso);
  if (!p) return iso || "";
  p.dt.setUTCDate(p.dt.getUTCDate() + delta);
  const y = p.dt.getUTCFullYear();
  const m = String(p.dt.getUTCMonth() + 1).padStart(2, "0");
  const d = String(p.dt.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function daysBetweenIso(fromIso, toIso) {
  const a = parseIsoParts(fromIso);
  const b = parseIsoParts(toIso);
  if (!a || !b) return null;
  return Math.round((b.dt.getTime() - a.dt.getTime()) / 86400000);
}

function formatDaysUntil(days) {
  if (days === null || days === undefined || Number.isNaN(Number(days))) return "";
  const n = Number(days);
  if (n <= 0) return "I dag";
  if (n === 1) return "I morgen";
  return `Om ${n} dage`;
}

function isWeekendIso(iso) {
  const p = parseIsoParts(iso);
  if (!p) return false;
  const dow = p.dt.getUTCDay();
  return dow === 0 || dow === 6;
}

function rollWeekendToMonday(iso) {
  const p = parseIsoParts(iso);
  if (!p) return iso || "";
  const dow = p.dt.getUTCDay();
  if (dow === 6) return addDaysIso(iso, 2);
  if (dow === 0) return addDaysIso(iso, 1);
  return iso.slice(0, 10);
}

function computeActiveDayIso(todayIso, showTomorrow) {
  if (!todayIso) return "";
  const raw = showTomorrow ? addDaysIso(todayIso, 1) : todayIso.slice(0, 10);
  return rollWeekendToMonday(raw);
}

function formatFullDayLabel(iso) {
  const p = parseIsoParts(iso);
  if (!p) return "";
  return `${FULL_WEEKDAYS[p.dt.getUTCDay()]} ${p.d}/${p.m}`;
}

function computeActiveDayLabel(todayIso, activeDayIso) {
  if (!activeDayIso) return "I dag";
  const a = activeDayIso.slice(0, 10);
  if (todayIso) {
    const t = todayIso.slice(0, 10);
    if (a === t) return "I dag";
    if (a === addDaysIso(t, 1)) return "I morgen";
  }
  return formatFullDayLabel(a) || a;
}

function isoWeekNumber(iso) {
  const p = parseIsoParts(iso);
  if (!p) return null;
  const d = new Date(Date.UTC(p.y, p.m - 1, p.d));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
}

function fmtShortDate(iso) {
  const p = parseIsoParts(iso);
  if (!p) return "";
  return `${SHORT_WEEKDAYS[p.dt.getUTCDay()]} ${p.d}/${p.m}`;
}

function getCircadianGreeting(todayIso, isWeekendRollover, now = new Date()) {
  const hour = now.getHours();
  if (isWeekendIso(todayIso) || (isWeekendRollover && hour >= 14)) {
    return { icon: "☀️", text: "Weekend-ro", isWeekend: true };
  }
  if (hour < 10) return { icon: "🌅", text: "Godmorgen", isWeekend: false };
  if (hour < 17) return { icon: "🌤️", text: "Eftermiddag", isWeekend: false };
  return { icon: "🌙", text: "Aften-tjek", isWeekend: false };
}

function shortenPickedUp(pickedUpShort, pickedUpBy) {
  const direct = String(pickedUpShort || "").trim();
  if (direct) return direct;
  const raw = String(pickedUpBy || "").trim();
  if (!raw) return "";
  const parenMatch = raw.match(/\(([^)]{1,14})\)/);
  if (parenMatch && parenMatch[1].trim()) {
    return parenMatch[1].trim();
  }
  const firstWord = raw.split(/\s+/)[0] || raw;
  return firstWord.length <= 16 ? firstWord : `${firstWord.slice(0, 15)}…`;
}

function formatSleepDuration(minutes) {
  const mins = Number(minutes);
  if (!Number.isFinite(mins) || mins <= 0) return "";
  const h = Math.floor(mins / 60);
  const m = Math.round(mins % 60);
  if (h > 0 && m > 0) return `${h}t ${m}m`;
  if (h > 0) return `${h}t`;
  return `${m}m`;
}

function formatSleepSummary(sleepToday, sleepEntries) {
  if (typeof sleepToday === "string" && sleepToday.trim()) {
    return sleepToday.trim();
  }
  if (!sleepEntries) return "";
  if (typeof sleepEntries === "string") return sleepEntries.trim();
  const list = Array.isArray(sleepEntries)
    ? sleepEntries
    : typeof sleepEntries === "object" && (sleepEntries.start || sleepEntries.end)
      ? [sleepEntries]
      : [];
  const parts = list
    .map((entry) => {
      if (!entry || typeof entry !== "object") return "";
      const start = String(entry.start || "").trim();
      const end = String(entry.end || "").trim();
      if (!start && !end) return "";
      if (start && !end) return `${start}–nu`;
      const range = start && end ? `${start}–${end}` : end;
      const dur = formatSleepDuration(entry.duration_min ?? entry.durationMin);
      return dur ? `${range} (${dur})` : range;
    })
    .filter(Boolean);
  return parts.join(", ");
}

function resolveCompletionKind(item) {
  const explicit = String(item?.completion_kind || item?.completionKind || "").toLowerCase();
  if (explicit === "pakket" || explicit === "udfoert" || explicit === "set") {
    return explicit;
  }
  if (item?.type === "aendring") return "set";
  if (
    item?.stream === "parent_task" ||
    item?.type === "betaling" ||
    item?.type === "svarfrist"
  ) {
    return "udfoert";
  }
  return "pakket";
}

function resolveItemIcon(item, kind) {
  const type = item?.type || "husk";
  if (type === "husk" || (kind === "pakket" && !TYPE_META[type])) {
    const txt = `${item?.title || ""} ${item?.quote || ""}`;
    for (const [re, emoji] of BAG_EMOJI) {
      if (re.test(txt)) return emoji;
    }
    return "🎒";
  }
  return (TYPE_META[type] || TYPE_META.husk).icon;
}

function parseItemTitleAndSource(item) {
  const raw = String(item?.title || "").trim();
  let sourceLabel = "";
  let title = raw;

  const suffixMatch = raw.match(/\s*\((?:fra\s+)?(skema|ugeplan)\)\s*$/i);
  if (suffixMatch) {
    const tag = suffixMatch[1].toLowerCase();
    sourceLabel = tag === "ugeplan" ? "Ugeplan" : "Skema";
    title = raw.slice(0, suffixMatch.index).trim();
  } else {
    const rawSource = String(item?.source || "").toLowerCase();
    if (rawSource === "timetable" || rawSource === "skema" || rawSource === "lesson") {
      sourceLabel = "Skema";
    } else if (rawSource === "ugeplan" || rawSource === "weekplan") {
      sourceLabel = "Ugeplan";
    } else if (rawSource === "manual" || rawSource === "ocr" || rawSource === "slip") {
      sourceLabel = "Seddel";
    }
  }

  return { title: title || raw, sourceLabel };
}

function isWeekplanSourceItem(item) {
  if (!item) return false;
  const src = String(item.source || "").toLowerCase();
  if (src === "prose" || src === "ugeplan" || src === "weekplan") return true;
  if (/\((?:fra\s+)?ugeplan\)/i.test(String(item.title || ""))) return true;
  return false;
}

function hasInlineDeadline(title) {
  return /\b(?:inden|senest)\b|\bd\.?\s*\d{1,2}\/\d{1,2}\b/i.test(String(title || ""));
}

function shortenTitle(title, maxLen = 22) {
  const clean =
    String(title || "")
      .trim()
      .replace(/\s*\((?:fra\s+)?(?:skema|ugeplan|aula)\)\s*$/i, "")
      .replace(/^(?:husk\s+at|husk|medbring|pak)\s+/i, "")
      .trim() || String(title || "").trim();
  if (!clean) return "";
  const cap = clean.charAt(0).toUpperCase() + clean.slice(1);
  if (cap.length <= maxLen) return cap;
  return `${cap.slice(0, maxLen - 1).replace(/[\s.,;:–-]+$/, "")}…`;
}

function safeSmsHref(href, phone) {
  const trimmed = typeof href === "string" ? href.trim() : "";
  if (
    trimmed &&
    /^sms:\+?[0-9]{4,16}(?:[?&]body=[^<>\r\n]{0,160})?$/i.test(trimmed)
  ) {
    return trimmed;
  }
  const clean = String(phone || "").replace(/[^0-9+]/g, "");
  return /^\+?[0-9]{4,16}$/.test(clean) ? `sms:${clean}` : "";
}

function presenceTone(stateText) {
  const s = String(stateText || "").toLowerCase();
  if (!s) return "neutral";
  if (s === "7" || s.includes("sfo") || s.includes("klub")) return "sfo";
  if (s.includes("ikke kommet") || s.includes("gået") || s.includes("hentet") || s.includes("sendt hjem")) {
    return "left";
  }
  if (s.includes("kommet") || s.includes("til stede") || s.includes("tjekket ind")) {
    return "present";
  }
  if (s.includes("syg") || s.includes("ferie") || s.includes("fravær") || s.includes("fri")) {
    return "away";
  }
  return "neutral";
}

function normalizePresence(raw) {
  const s = String(raw ?? "").trim();
  if (s === "7") return "SFO";
  return s || "Ingen status";
}

function classifyLesson(subject) {
  const s = String(subject || "").toLowerCase();
  if (/(idræt|idraet|gymnastik)/.test(s)) {
    return { cls: "hl-gear", icon: "🏃", isSpecial: true };
  }
  if (/(svøm|svoem)/.test(s)) {
    return { cls: "hl-swim", icon: "🏊", isSpecial: true };
  }
  if (/(bibliotek|læse|bøger)/.test(s)) {
    return { cls: "hl-lib", icon: "📚", isSpecial: true };
  }
  if (/(udeskole|skov|tur|natur|bål)/.test(s)) {
    return { cls: "hl-outdoor", icon: "🌲", isSpecial: true };
  }
  return { cls: "", icon: "", isSpecial: false };
}

function normalizeWeekSchedule(rawForChild) {
  if (!rawForChild) return [];
  const days = [];
  if (Array.isArray(rawForChild)) {
    for (const entry of rawForChild) {
      if (!entry || typeof entry !== "object") continue;
      const dateIso = String(entry.date || "").slice(0, 10);
      const label =
        entry.day_label ||
        entry.label ||
        (dateIso ? fmtShortDate(dateIso) : "") ||
        entry.short_day ||
        entry.weekday ||
        "";
      const lessons = Array.isArray(entry.lessons) ? entry.lessons : [];
      days.push({ key: dateIso || label, dateIso, label: String(label), lessons });
    }
  } else if (typeof rawForChild === "object") {
    for (const [key, val] of Object.entries(rawForChild)) {
      const lessons = Array.isArray(val)
        ? val
        : Array.isArray(val?.lessons)
          ? val.lessons
          : [];
      const p = parseIsoParts(key);
      const dateIso = p ? key.slice(0, 10) : String(val?.date || "").slice(0, 10);
      const label =
        val?.day_label ||
        val?.label ||
        (p ? fmtShortDate(dateIso) : key);
      days.push({ key, dateIso, label: String(label), lessons });
    }
  }

  // Sort Mon..Fri by ISO date if present, otherwise by Danish weekday order
  days.sort((a, b) => {
    if (a.dateIso && b.dateIso) return a.dateIso.localeCompare(b.dateIso);
    const ia = MON_FRI_ORDER.indexOf(a.label.slice(0, 3).toLowerCase());
    const ib = MON_FRI_ORDER.indexOf(b.label.slice(0, 3).toLowerCase());
    if (ia !== -1 && ib !== -1) return ia - ib;
    return a.key.localeCompare(b.key);
  });

  return days.map((d) => ({
    ...d,
    lessons: d.lessons
      .filter((l) => l && l.subject)
      .slice()
      .sort((a, b) => String(a.start || "").localeCompare(String(b.start || ""))),
  }));
}

function lookupCaseInsensitive(obj, key) {
  if (!obj || typeof obj !== "object" || !key) return undefined;
  if (key in obj) return obj[key];
  const lower = String(key).toLowerCase();
  for (const [k, v] of Object.entries(obj)) {
    if (k.toLowerCase() === lower) return v;
  }
  return undefined;
}

function highlightEscapedText(text, highlightQuote) {
  const raw = String(text ?? "");
  const q = String(highlightQuote || "").trim();
  if (!q || q.length < 4) return esc(raw);

  const lowerRaw = raw.toLowerCase();
  const candidates = [q];
  // Also try first sentence or clean 28-char core fragment for resilient Tap-to-Source
  const stripped = q.replace(/^["""']+|["""']+$/g, "").trim();
  if (stripped && stripped !== q) candidates.push(stripped);
  if (stripped.length > 36) {
    candidates.push(stripped.slice(0, 36).trim());
    const dashSplit = stripped.split(/[—–.!?]/).map((s) => s.trim()).filter((s) => s.length >= 16);
    for (const part of dashSplit) candidates.push(part);
  }

  for (const cand of candidates) {
    const idx = lowerRaw.indexOf(cand.toLowerCase());
    if (idx !== -1) {
      const before = raw.slice(0, idx);
      const match = raw.slice(idx, idx + cand.length);
      const after = raw.slice(idx + cand.length);
      return `${esc(before)}<mark class="wp-highlight">${esc(match)}</mark>${esc(after)}`;
    }
  }
  return esc(raw);
}

function renderWeekplanLines(rawText, highlightQuote) {
  const cleaned = String(rawText || "").replace(/\r\n?/g, "\n").trim();
  if (!cleaned) return "";
  const lines = cleaned.split("\n");
  const blocks = [];
  const headingRe =
    /^(?:mandag|tirsdag|onsdag|torsdag|fredag|dansk|matematik|engelsk|idræt|svømning|natur|musik|billedkunst|kristendom|generelt|uge\s+\d+|ugens\s+\w+|vigtigt|husk|info|besked)[\w\s/–-]{0,36}:?$/i;

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line === "---") {
      blocks.push(`<hr class="wp-divider" />`);
      continue;
    }
    const isHeading =
      (line.length <= 44 && (line.endsWith(":") || headingRe.test(line))) ||
      /^#{1,3}\s+/.test(line);
    const text = line.replace(/^#{1,3}\s+/, "");
    if (isHeading) {
      blocks.push(`<div class="wp-heading">${highlightEscapedText(text, highlightQuote)}</div>`);
    } else {
      blocks.push(`<p class="wp-para">${highlightEscapedText(text, highlightQuote)}</p>`);
    }
  }
  return blocks.join("");
}

function copyTextFallback(text) {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text).catch(() => legacyCopy(text));
  }
  return Promise.resolve(legacyCopy(text));
}

function legacyCopy(text) {
  if (typeof document === "undefined" || !document.body) return false;
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = typeof document.execCommand === "function" && document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch (_err) {
    return false;
  }
}

function buildDemoData(count, demoCompletedSet, demoDismissedSet = new Set(), demoSavedItems = []) {
  const n = Math.max(1, Math.min(4, Number(count) || 1));
  const today = "2026-12-08";
  const tomorrow = "2026-12-09";
  const isDone = (id, defaultDone = false) =>
    demoCompletedSet.has(id) ? !defaultDone : defaultDone;

  const allChildren = [
    {
      name: "Freja",
      institution_type: "school",
      presence_state: "SFO",
      check_in: "07:55",
      check_out: "",
      expected_in: "08:00",
      expected_out: "15:30",
      picked_up_by: "",
      picked_up_short: "",
      location: "SFO Blå stue",
      comment: "Husk ekstra vanter",
      sleep_today: null,
      show_tomorrow: true,
      flip_reason: "evening",
    },
    {
      name: "Noah",
      institution_type: "kindergarten",
      presence_state: "Gået",
      check_in: "07:50",
      check_out: "15:10",
      expected_in: "08:00",
      expected_out: "15:15",
      picked_up_by: "Sofie Hansen (Mor)",
      picked_up_short: "Mor",
      location: "Skovstuen",
      comment: "",
      sleep_today: "12:15–13:45 (1t 30m)",
      show_tomorrow: true,
      flip_reason: "picked_up",
    },
    {
      name: "Ida",
      institution_type: "school",
      presence_state: "Til stede",
      check_in: "08:02",
      check_out: "",
      expected_in: "08:00",
      expected_out: "14:45",
      picked_up_by: "",
      picked_up_short: "",
      location: "4.B",
      comment: "Går selv hjem 14:45",
      sleep_today: null,
      show_tomorrow: true,
      flip_reason: "evening",
    },
    {
      name: "Villads",
      institution_type: "nursery",
      presence_state: "Til stede",
      check_in: "08:10",
      check_out: "",
      expected_in: "08:15",
      expected_out: "15:00",
      picked_up_by: "",
      picked_up_short: "",
      location: "Mariehønen",
      comment: "",
      sleep_today: "12:15–13:50 (1t 35m)",
      show_tomorrow: true,
      flip_reason: "evening",
    },
  ];

  const children = allChildren.slice(0, n);
  const activeNames = new Set(children.map((c) => c.name));

  const allRawHusk = [
    {
      id: "demo-h1",
      child: "Freja",
      date: tomorrow,
      type: "husk",
      stream: "kid_packing",
      source: "prose",
      title: "Husk idrætstøj og indendørssko",
      time_place: "Hallerne 09:45",
      quote: "Onsdag har 2.A idræt i 2. modul — husk skiftetøj og sko uden sorte såler.",
      completed: isDone("demo-h1", true),
    },
    {
      id: "demo-h2",
      child: "Freja",
      date: tomorrow,
      type: "husk",
      stream: "kid_packing",
      source: "prose",
      title: "Aflevér biblioteksbøger",
      time_place: "PLC 11:30",
      quote: "Vi besøger skolebiblioteket onsdag middag. Husk lånte bøger i tasken.",
      completed: isDone("demo-h2", false),
    },
    {
      id: "demo-h3",
      child: "Noah",
      date: tomorrow,
      type: "tur",
      stream: "kid_packing",
      source: "prose",
      title: "Udeskole i skoven — varmt regntøj og drikkedunk",
      time_place: "Afgang kl. 09:15",
      quote: "Skovstuen tager på tur i skoven onsdag. Husk lag-på-lag, regntøj og ekstra sokker.",
      completed: isDone("demo-h3", true),
    },
    {
      id: "demo-h4",
      child: "Ida",
      date: tomorrow,
      type: "husk",
      stream: "kid_packing",
      source: "prose",
      title: "Svømmetøj, håndklæde og svømmebriller",
      time_place: "Svømmehallen 10:00",
      quote: "4.B har svømning onsdag kl. 10. Husk pose til vådt badetøj.",
      completed: isDone("demo-h4", false),
    },
    {
      id: "demo-h5",
      child: "Villads",
      date: tomorrow,
      type: "husk",
      stream: "kid_packing",
      source: "prose",
      title: "Ekstra sut og ulddragt til barnevogn",
      time_place: "Mariehønen",
      quote: "Det bliver koldt i morgen — tjek gerne om der ligger ekstra sut og tykke vanter i kassen.",
      completed: isDone("demo-h5", false),
    },
    {
      id: "demo-h6",
      child: "Freja",
      date: "2026-12-11",
      type: "foedselsdag",
      stream: "kid_packing",
      source: "prose",
      title: "Klassekammerats fødselsdag (deler boller ud)",
      time_place: "Fredag 11/12",
      quote: "Vi fejrer fødselsdag i 1. time fredag — ingen gave nødvendig.",
      completed: isDone("demo-h6", false),
    },
    {
      id: "demo-h7",
      child: n >= 3 ? "Ida" : "Freja",
      date: "2026-12-14",
      type: "aendring",
      stream: "kid_packing",
      source: "prose",
      completion_kind: "set",
      title: "Ingen idræt — fælles julearrangement i salen",
      time_place: "Fri kl. 12:30",
      quote: "Mandag er idræt aflyst pga. fælles julearrangement. Undervisningen slutter kl. 12:30.",
      completed: isDone("demo-h7", false),
    },
    ...demoSavedItems
      .filter((s) => s.stream !== "parent_task")
      .map((s) => ({ ...s, completed: isDone(s.id, false) })),
  ].filter((i) => !i.child || activeNames.has(i.child));

  const allRawTasks = [
    {
      id: "demo-p1",
      child: "Freja",
      deadline: "2026-12-11",
      type: "betaling",
      stream: "parent_task",
      source: "post",
      title: "Indbetal 65 kr. til klassekassen (juleklip)",
      mobilepay_box: "1234AB",
      amount_dkk: 65,
      quote: "Forældrerådet samler 65 kr. ind til materialer og æbleskiver på MobilePay Box 1234AB senest fredag.",
      completed: isDone("demo-p1", false),
    },
    {
      id: "demo-p2",
      child: n >= 2 ? "Noah" : "Freja",
      deadline: "2026-12-10",
      type: "svarfrist",
      stream: "parent_task",
      source: "message",
      title: "Tilmeld julefrokost i institutionen (SMS svar)",
      rsvp_phone: "12345678",
      sms_rsvp_href: "sms:12345678",
      quote: "Send venligst en SMS til 12345678 senest torsdag med antal deltagere.",
      completed: isDone("demo-p2", false),
    },
    {
      id: "demo-p3",
      child: "Ida",
      deadline: "2026-12-14",
      type: "svarfrist",
      stream: "parent_task",
      source: "post",
      title: "Book tid til skole-hjem-samtale i Aula",
      quote: "Tider til samtaler i uge 51 er nu åbne under Samtaler i Aula.",
      completed: isDone("demo-p3", true),
    },
    ...demoSavedItems
      .filter((s) => s.stream === "parent_task")
      .map((s) => ({ ...s, completed: isDone(s.id, false) })),
  ].filter((t) => !t.child || activeNames.has(t.child));

  const dismissed_items = [...allRawHusk, ...allRawTasks].filter((i) =>
    demoDismissedSet.has(i.id),
  );
  const rawHusk = allRawHusk.filter((i) => !demoDismissedSet.has(i.id));
  const rawTasks = allRawTasks.filter((t) => !demoDismissedSet.has(t.id));

  const rawPosts = [
    {
      id: "demo-post-1",
      kind: "post",
      child: "Freja",
      title: "Juleklippedag & materialeindsamling i 2.A",
      publishedAt: "2026-12-08T13:20:00",
      relevant: true,
      actionCount: 1,
      summary: "Klassekassen samler 65 kr. på MobilePay Box 1234AB inden fredag.",
    },
    {
      id: "demo-post-2",
      kind: "message",
      child: n >= 2 ? "Noah" : "Freja",
      title: "Skovtur i morgen — husk ekstra sokker",
      publishedAt: "2026-12-08T11:05:00",
      relevant: true,
      actionCount: 1,
      summary: "Afgang kl. 09:15. Regntøj og drikkedunk skal pakkes hjemmefra.",
    },
    {
      id: "demo-post-3",
      kind: "post",
      child: "Freja",
      title: "Referat fra skolebestyrelsesmøde november",
      publishedAt: "2026-12-07T16:10:00",
      relevant: false,
      actionCount: 0,
      summary: "Ren information: budgetstatus og planlægning af forårets trivselsdag.",
    },
    {
      id: "demo-post-4",
      kind: "post",
      child: n >= 3 ? "Ida" : "Freja",
      title: "Glemt tøj-kassen tømmes før juleferien",
      publishedAt: "2026-12-06T09:40:00",
      relevant: false,
      actionCount: 0,
      summary: "Kig forbi garderoben i løbet af december hvis I mangler jakker eller sko.",
    },
  ].filter((p) => !p.child || activeNames.has(p.child));

  const tomorrowLessons = {};
  const week_schedules = {};
  const week_plans = {};
  const sleep_by_child = {};

  if (activeNames.has("Freja")) {
    tomorrowLessons.Freja = [
      { subject: "Dansk", start: "08:00", end: "09:30" },
      { subject: "Idræt", start: "09:45", end: "11:15", note: "Hallerne" },
      { subject: "Bibliotek", start: "11:30", end: "12:15" },
      { subject: "Matematik", start: "12:15", end: "13:30" },
    ];
    week_schedules.Freja = {
      "2026-12-07": [
        { subject: "Dansk", start: "08:00", end: "09:30" },
        { subject: "Matematik", start: "09:45", end: "11:15" },
        { subject: "Musik", start: "11:45", end: "13:00" },
      ],
      "2026-12-08": [
        { subject: "Dansk", start: "08:00", end: "09:30" },
        { subject: "Natur/Tek", start: "09:45", end: "11:15" },
        { subject: "Billedkunst", start: "11:45", end: "13:15" },
      ],
      "2026-12-09": tomorrowLessons.Freja,
      "2026-12-10": [
        { subject: "Matematik", start: "08:00", end: "09:30" },
        { subject: "Engelsk", start: "09:45", end: "11:15" },
        { subject: "Dansk", start: "11:45", end: "13:00" },
      ],
      "2026-12-11": [
        { subject: "Dansk", start: "08:00", end: "09:30" },
        { subject: "Håndværk", start: "09:45", end: "11:15" },
        { subject: "SFO", start: "11:30", end: "13:00" },
      ],
    };
    week_plans.Freja = {
      current_week_label: "Uge 50",
      next_week_label: "Uge 51",
      current_html_clean: [
        "Generelt om ugen:",
        "Hej forældre i 2.A. Vi er gået i gang med juleværkstedet og øver nye læsehistorier.",
        "Onsdag:",
        "Onsdag har 2.A idræt i 2. modul — husk skiftetøj og sko uden sorte såler.",
        "Vi besøger skolebiblioteket onsdag middag. Husk lånte bøger i tasken.",
        "Fredag:",
        "Vi fejrer fødselsdag i 1. time fredag — ingen gave nødvendig.",
      ].join("\n"),
      next_html_clean: [
        "Generelt om uge 51:",
        "Sidste uge inden juleferien! Mandag mødes hele indskolingen i salen kl. 09:00.",
        "Mandag:",
        "Mandag er idræt aflyst pga. fælles julearrangement. Undervisningen slutter kl. 12:30.",
        "Onsdag:",
        "Juleafslutning med æbleskiver i klassen — almindelig skoletid.",
      ].join("\n"),
    };
  }
  if (activeNames.has("Noah")) {
    tomorrowLessons.Noah = [
      { subject: "Udeskole / Skovtur", start: "09:15", end: "12:30", note: "Regntøj" },
    ];
    week_schedules.Noah = {
      "2026-12-07": [{ subject: "Morgensamling", start: "09:00", end: "10:00" }],
      "2026-12-08": [{ subject: "Krea & juleklip", start: "09:30", end: "11:00" }],
      "2026-12-09": tomorrowLessons.Noah,
      "2026-12-10": [{ subject: "Rytmik", start: "09:30", end: "10:30" }],
      "2026-12-11": [{ subject: "Fredagsbagning", start: "09:15", end: "11:00" }],
    };
    week_plans.Noah = {
      current_week_label: "Uge 50",
      next_week_label: "Uge 51",
      current_html_clean: [
        "Skovstuen uge 50:",
        "Skovstuen tager på tur i skoven onsdag. Husk lag-på-lag, regntøj og ekstra sokker.",
        "Husk at tjekke skiftetøjskassen i garderoben inden fredag.",
      ].join("\n"),
      next_html_clean: [
        "Skovstuen uge 51:",
        "Vi bager pebernødder tirsdag og holder julehygge torsdag eftermiddag kl. 14:30.",
      ].join("\n"),
    };
    sleep_by_child.Noah = [{ start: "12:15", end: "13:45", duration_min: 90 }];
  }
  if (activeNames.has("Ida")) {
    tomorrowLessons.Ida = [
      { subject: "Engelsk", start: "08:00", end: "09:30" },
      { subject: "Svømning", start: "10:00", end: "11:30", note: "Svømmehal" },
      { subject: "Natur/Teknologi", start: "12:15", end: "14:00" },
    ];
    week_schedules.Ida = {
      "2026-12-07": [
        { subject: "Matematik", start: "08:00", end: "09:30" },
        { subject: "Dansk", start: "09:45", end: "11:30" },
        { subject: "Idræt", start: "12:15", end: "13:45" },
      ],
      "2026-12-08": [
        { subject: "Dansk", start: "08:00", end: "09:30" },
        { subject: "Engelsk", start: "09:45", end: "11:15" },
        { subject: "Bibliotek", start: "11:45", end: "12:30" },
      ],
      "2026-12-09": tomorrowLessons.Ida,
      "2026-12-10": [
        { subject: "Matematik", start: "08:00", end: "09:30" },
        { subject: "Historie", start: "09:45", end: "11:15" },
        { subject: "Musik", start: "12:00", end: "13:30" },
      ],
      "2026-12-11": [
        { subject: "Dansk", start: "08:00", end: "09:30" },
        { subject: "Håndværk", start: "09:45", end: "11:30" },
        { subject: "Klassens tid", start: "12:00", end: "13:00" },
      ],
    };
    week_plans.Ida = {
      current_week_label: "Uge 50",
      next_week_label: "Uge 51",
      current_html_clean: [
        "Ugens fokus i 4.B:",
        "Vi arbejder med nordiske sagn i dansk og brøker i matematik.",
        "Onsdag:",
        "4.B har svømning onsdag kl. 10. Husk pose til vådt badetøj.",
      ].join("\n"),
      next_html_clean: [
        "Uge 51 i 4.B:",
        "Mandag er idræt aflyst pga. fælles julearrangement. Undervisningen slutter kl. 12:30.",
      ].join("\n"),
    };
  }
  if (activeNames.has("Villads")) {
    tomorrowLessons.Villads = [
      { subject: "Rytmik & leg", start: "09:30", end: "10:30" },
    ];
    week_schedules.Villads = {
      "2026-12-07": [{ subject: "Legestue", start: "09:30", end: "10:30" }],
      "2026-12-08": [{ subject: "Sanseleg", start: "09:30", end: "10:30" }],
      "2026-12-09": tomorrowLessons.Villads,
      "2026-12-10": [{ subject: "Barnevognstur", start: "09:30", end: "10:45" }],
      "2026-12-11": [{ subject: "Fredagssang", start: "09:30", end: "10:15" }],
    };
    sleep_by_child.Villads = [{ start: "12:15", end: "13:50", duration_min: 95 }];
  }

  const birthdays = [
    { date: "2026-12-09", name: "Maja (2.A)", child: "Freja", days_until: 1 },
    { date: "2026-12-15", name: "Lukas (Skovstuen)", child: "Noah", days_until: 7 },
    { date: "2026-12-22", name: "Clara (4.B)", child: "Ida", days_until: 14 },
  ].filter((b) => activeNames.has(b.child));

  const meetings = [
    {
      date: "2026-12-16",
      start: "15:30",
      end: "15:50",
      summary: "Skole-hjem-samtale",
      location: "Lokale 14",
      child: "Freja",
      days_until: 8,
    },
  ].filter((m) => activeNames.has(m.child));

  return {
    today,
    tomorrow,
    active_day: tomorrow,
    active_day_label: "I morgen",
    is_weekend_rollover: false,
    parser_version: "demo",
    children_status: children,
    items: rawHusk,
    active_day_items: rawHusk.filter((i) => i.date === tomorrow),
    active_lessons: tomorrowLessons,
    today_lessons: tomorrowLessons,
    tomorrow_lessons: tomorrowLessons,
    tasks: rawTasks,
    posts: rawPosts,
    rich: {
      week_plans,
      week_schedules,
      birthdays,
      meetings,
      sleep_by_child,
      dismissed_items,
    },
  };
}

class AulaSmartCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { ...DEFAULT_CONFIG };
    this._hass = null;
    this._tab = "active"; // active | week | weekplan | tasks | posts
    this._selectedChild = ""; // "" = Alle
    this._expanded = new Set();
    this._showInfoPosts = false;
    this._copiedBox = "";
    this._copiedTimer = null;
    this._refreshing = false;
    this._refreshTimer = null;
    this._demoCompleted = new Set();
    this._demoDismissed = new Set();
    this._demoSavedItems = [];
    this._tabletWeekMode = false;
    this._tabletWeekplanOpen = false;
    this._compactTasksOpen = false;
    this._scheduleOpen = null; // null = auto (expanded in wall_tablet, collapsed in standard/compact)
    this._scheduleMode = "day"; // "day" | "week"
    this._weekplanPeriod = "current"; // "current" | "next"
    this._weekplanChild = "";
    this._highlightQuote = "";
    this._bmOpen = false;
    this._searchOpen = false;
    this._searchQuery = "";
    this._optimisticCompleted = new Map();
    this._optimisticDismissed = new Set();
    this._optimisticDismissedMap = new Map();
    this._optimisticRestored = new Set();
    this._showDismissed = false;
    this._radarOpen = false;
    this._toast = null;
    this._toastTimer = null;
    this._scannerOpen = false;
    this._scannerStep = "pick"; // pick | parsing | review | saving | error
    this._scannerChild = "";
    this._scannerChildTouched = false;
    this._scannerFileName = "";
    this._scannerDrafts = [];
    this._scannerError = "";
    this._scannerWarning = "";
    this._scannerSummary = "";
    this._showWeekplanEffective = true;
    this._richData = null;
    this._richLoading = false;
    this._richFetchedKey = null;
    this._richLastAttemptKey = null;
    this._richRetryCount = 0;
    this._richRetryUntil = 0;
    this._richRetryTimer = null;
    this._richGen = 0;
    this._hasSetConfig = false;
    this._highlightTimer = null;
    this._demoSlipTimer = null;
    this._disconnected = false;
    this._needsReconnectRender = false;
    this._renderedOnce = false;
    this._lastRefs = [undefined, undefined, undefined];
  }

  connectedCallback() {
    this._disconnected = false;
    if (this._needsReconnectRender && this._renderedOnce) {
      this._needsReconnectRender = false;
      this._render();
    }
  }

  disconnectedCallback() {
    this._disconnected = true;
    const hadTransientUi = Boolean(
      this._refreshing || this._copiedBox || this._toast || this._richLoading,
    );
    const wasRichLoading = this._richLoading;
    this._refreshing = false;
    this._copiedBox = "";
    this._toast = null;
    this._richLoading = false;
    this._richGen += 1;
    if (wasRichLoading) {
      this._richFetchedKey = null;
    }
    if (hadTransientUi) {
      this._needsReconnectRender = true;
    }
    for (const key of [
      "_toastTimer",
      "_copiedTimer",
      "_refreshTimer",
      "_highlightTimer",
      "_richRetryTimer",
      "_demoSlipTimer",
    ]) {
      if (this[key]) {
        clearTimeout(this[key]);
        this[key] = null;
      }
    }
  }

  static getStubConfig() {
    return {
      title: "Skole & Husk",
      layout: "standard",
      accent_theme: "auto",
      show_status_strip: true,
      show_sleep_timeline: true,
      show_pack_progress: true,
      show_husk: true,
      show_weekplan_tab: true,
      show_parent_tasks: true,
      show_posts: true,
      show_schedule: true,
      show_birthdays_meetings: true,
      show_slip_scanner: true,
      show_search: true,
      show_completed: true,
      show_refresh_button: true,
      demo_children: 0,
    };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            {
              name: "layout",
              selector: {
                select: {
                  mode: "dropdown",
                  options: [
                    { value: "standard", label: "Standard (Mobil & Desktop)" },
                    { value: "compact", label: "Kompakt (Daily Driver)" },
                    { value: "wall_tablet", label: "Vægtablet (2 kolonner)" },
                  ],
                },
              },
            },
            {
              name: "accent_theme",
              selector: {
                select: {
                  mode: "dropdown",
                  options: [
                    { value: "auto", label: "Papir & Ler (Auto lys/mørk)" },
                    { value: "nordic_pine", label: "Nordic Pine (Grøn)" },
                    { value: "ocean_slate", label: "Ocean Slate (Blå)" },
                    { value: "warm_clay", label: "Warm Clay (Terracotta)" },
                  ],
                },
              },
            },
          ],
        },
        { name: "child_filter", selector: { text: {} } },
        {
          name: "demo_children",
          selector: {
            number: { min: 0, max: 4, step: 1, mode: "slider" },
          },
        },
        {
          type: "expandable",
          name: "",
          title: "Sektioner & visning",
          schema: [
            { name: "show_status_strip", selector: { boolean: {} } },
            { name: "show_sleep_timeline", selector: { boolean: {} } },
            { name: "show_pack_progress", selector: { boolean: {} } },
            { name: "show_husk", selector: { boolean: {} } },
            { name: "show_weekplan_tab", selector: { boolean: {} } },
            { name: "show_parent_tasks", selector: { boolean: {} } },
            { name: "show_posts", selector: { boolean: {} } },
            { name: "show_schedule", selector: { boolean: {} } },
            { name: "show_birthdays_meetings", selector: { boolean: {} } },
            { name: "show_slip_scanner", selector: { boolean: {} } },
            { name: "show_search", selector: { boolean: {} } },
            { name: "show_completed", selector: { boolean: {} } },
            { name: "show_refresh_button", selector: { boolean: {} } },
          ],
        },
        {
          type: "expandable",
          name: "",
          title: "Avanceret: Entiteter (auto-opdages)",
          schema: [
            { name: "husk_entity", selector: { entity: { domain: "sensor" } } },
            { name: "tasks_entity", selector: { entity: { domain: "sensor" } } },
            { name: "posts_entity", selector: { entity: { domain: "sensor" } } },
          ],
        },
      ],
      computeLabel: (schema) => CONFIG_LABELS[schema.name] || schema.name,
      computeHelper: (schema) => CONFIG_HELPERS[schema.name] || undefined,
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Ugyldig kortkonfiguration");
    }
    const validLayouts = new Set(["standard", "compact", "wall_tablet"]);
    const validThemes = new Set(["auto", "nordic_pine", "ocean_slate", "warm_clay"]);
    const layout = validLayouts.has(config.layout) ? config.layout : "standard";
    const accent_theme = validThemes.has(config.accent_theme)
      ? config.accent_theme
      : "auto";
    const demoRaw = Number(config.demo_children ?? 0);
    const demo_children = Number.isFinite(demoRaw)
      ? Math.max(0, Math.min(4, Math.round(demoRaw)))
      : 0;

    const prevLayout = this._config?.layout;
    const prevEntity = String(this._config?.husk_entity || "");
    const prevEntryId = String(this._config?.entry_id || "");
    const prevDemo = this._config?.demo_children ?? 0;
    const prevChildFilter = String(this._config?.child_filter || "");
    const nextChildFilter = String(config.child_filter || "").trim();
    const nextEntryId = String(config.entry_id || "").trim();
    this._config = {
      ...DEFAULT_CONFIG,
      ...config,
      layout,
      accent_theme,
      demo_children,
      child_filter: nextChildFilter,
      entry_id: nextEntryId,
    };
    const nextEntity = String(this._config.husk_entity || "");
    const entityChanged =
      this._hasSetConfig && (prevEntity !== nextEntity || prevEntryId !== nextEntryId);
    const demoChanged = this._hasSetConfig && prevDemo !== demo_children;
    const filterChanged = this._hasSetConfig && prevChildFilter !== nextChildFilter;
    this._hasSetConfig = true;

    if (prevLayout && prevLayout !== layout) {
      this._scheduleOpen = null;
    }
    if (entityChanged || demoChanged || filterChanged) {
      this._scannerOpen = false;
      this._scannerStep = "pick";
      this._scannerDrafts = [];
      this._scannerFileName = "";
      this._scannerError = "";
      this._scannerWarning = "";
      this._scannerSummary = "";
      this._scannerChild = "";
      this._scannerChildTouched = false;
    }
    if (entityChanged || demoChanged) {
      this._searchOpen = false;
      this._searchQuery = "";
      this._selectedChild = "";
      this._expanded.clear();
      this._weekplanChild = "";
      this._highlightQuote = "";
      this._richData = null;
      this._richFetchedKey = null;
      this._richLastAttemptKey = null;
      this._richLoading = false;
      this._richRetryCount = 0;
      this._richRetryUntil = 0;
      this._richGen += 1;
      if (this._richRetryTimer) {
        clearTimeout(this._richRetryTimer);
        this._richRetryTimer = null;
      }
      this._optimisticCompleted.clear();
      this._optimisticDismissed.clear();
      this._optimisticDismissedMap.clear();
      this._optimisticRestored.clear();
      if (demoChanged) {
        this._toast = null;
        if (this._toastTimer) {
          clearTimeout(this._toastTimer);
          this._toastTimer = null;
        }
      }
    }
    this._ensureValidTab();
    this._render();
    if ((entityChanged || demoChanged) && this._hass && demo_children === 0) {
      this._maybeFetchRichData(this._findEntity(this._config.husk_entity, "_husk"), true);
    }
  }

  _isScheduleExpanded(layout) {
    if (typeof this._scheduleOpen === "boolean") {
      return this._scheduleOpen;
    }
    return layout === "wall_tablet";
  }

  _maybeFetchRichData(huskState, force = false) {
    if (this._disconnected) return;
    if (this._config.demo_children > 0) return;
    if (typeof this._hass?.callWS !== "function") return;
    if (this._richLoading) return;

    const entityKey = this._config.husk_entity || "__auto__";
    const updated = huskState?.attributes?.updated;
    const stamp = updated ? String(updated) : "__initial__";
    const key = this._config.entry_id
      ? `${entityKey}::${this._config.entry_id}::${stamp}`
      : `${entityKey}::${stamp}`;
    if (!force && this._richFetchedKey === key) return;
    if (
      !force &&
      this._richRetryUntil &&
      Date.now() < this._richRetryUntil &&
      this._richLastAttemptKey === key
    ) {
      return;
    }

    if (this._richRetryTimer) {
      clearTimeout(this._richRetryTimer);
      this._richRetryTimer = null;
    }

    const gen = ++this._richGen;
    this._richLastAttemptKey = key;
    this._richLoading = true;
    this._richFetchedKey = key;

    const scheduleRetry = () => {
      if (this._disconnected || gen !== this._richGen) return;
      this._richLoading = false;
      this._richFetchedKey = null;
      const delays = [5000, 15000, 30000];
      const backoffMs = delays[Math.min(this._richRetryCount, delays.length - 1)];
      this._richRetryCount += 1;
      this._richRetryUntil = Date.now() + backoffMs;
      if (this._richRetryTimer) {
        clearTimeout(this._richRetryTimer);
        this._richRetryTimer = null;
      }
      this._richRetryTimer = setTimeout(() => {
        this._richRetryTimer = null;
        if (this._disconnected || gen !== this._richGen || !this._hass) return;
        const latestHusk = this._findEntity(this._config.husk_entity, "_husk");
        this._maybeFetchRichData(latestHusk, true);
      }, backoffMs);
      if (typeof this._richRetryTimer?.unref === "function") {
        this._richRetryTimer.unref();
      }
    };

    try {
      const wsMsg = this._config.entry_id
        ? { type: "aula_smart/get_rich_data", entry_id: this._config.entry_id }
        : { type: "aula_smart/get_rich_data" };
      Promise.resolve(this._hass.callWS(wsMsg))
        .then((res) => {
          if (this._disconnected || gen !== this._richGen) return;
          this._richLoading = false;
          this._richRetryCount = 0;
          this._richRetryUntil = 0;
          if (res && typeof res === "object") {
            this._richData = res;
            const serverDismissedIds = new Set(
              (Array.isArray(res.dismissed_items) ? res.dismissed_items : [])
                .map((x) => x?.id)
                .filter(Boolean),
            );
            for (const id of [...this._optimisticDismissed]) {
              if (serverDismissedIds.has(id)) {
                this._optimisticDismissed.delete(id);
                this._optimisticDismissedMap.delete(id);
              }
            }
            for (const id of [...this._optimisticRestored]) {
              if (!serverDismissedIds.has(id)) {
                this._optimisticRestored.delete(id);
              }
            }
            this._render();
          }
        })
        .catch(() => {
          scheduleRetry();
        });
    } catch (_err) {
      scheduleRetry();
    }
  }

  set hass(hass) {
    this._hass = hass;
    const darkMode = hass?.themes?.darkMode;
    if (this._config.demo_children > 0 && this._renderedOnce) {
      if (this._lastDarkMode === darkMode) return;
      this._lastDarkMode = darkMode;
      this._render();
      return;
    }
    const huskState = this._findEntity(this._config.husk_entity, "_husk");
    const tasksState = this._findEntity(
      this._config.tasks_entity,
      "_foraeldreopgaver",
    );
    const postsState = this._findEntity(this._config.posts_entity, "_opslag");

    this._maybeFetchRichData(huskState);

    if (
      this._renderedOnce &&
      this._lastRefs[0] === huskState &&
      this._lastRefs[1] === tasksState &&
      this._lastRefs[2] === postsState &&
      this._lastDarkMode === darkMode
    ) {
      return;
    }
    this._lastRefs = [huskState, tasksState, postsState];
    this._lastDarkMode = darkMode;
    this._render();
  }

  getCardSize() {
    if (this._config.layout === "compact") return 3;
    if (this._config.layout === "wall_tablet") return 8;
    return 6;
  }

  /**
   * Omit `rows` completely so HA Sections auto-sizes card height and never
   * clips or overlaps adjacent sections on mobile or desktop.
   */
  getGridOptions() {
    if (this._config.layout === "compact") {
      return { columns: 12, min_columns: 4 };
    }
    if (this._config.layout === "wall_tablet") {
      return { columns: 24, min_columns: 12 };
    }
    return { columns: 12, min_columns: 6 };
  }

  _ensureValidTab(showWeekplan = this._config.show_weekplan_tab) {
    const enabled = this._enabledTabs(showWeekplan);
    if (!enabled.includes(this._tab) && enabled.length > 0) {
      this._tab = enabled[0];
    }
  }

  _enabledTabs(showWeekplan = this._config.show_weekplan_tab) {
    const tabs = [];
    if (this._config.show_husk) tabs.push("active", "week");
    if (showWeekplan) tabs.push("weekplan");
    if (this._config.show_parent_tasks) tabs.push("tasks");
    if (this._config.show_posts) tabs.push("posts");
    return tabs;
  }

  _scrollToSelector(selector) {
    const el = this.shadowRoot?.querySelector?.(selector);
    el?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }

  _findEntity(preferred, suffix) {
    const states = this._hass?.states;
    if (!states) return null;
    if (preferred && states[preferred]) {
      return states[preferred];
    }
    const localExact = states[`sensor.aula_smart_local${suffix}`];
    if (localExact) return localExact;
    const baseExact = states[`sensor.aula_smart${suffix}`];
    if (baseExact) return baseExact;
    const keys = Object.keys(states);
    const foundKey =
      keys.find((k) => k.startsWith("sensor.aula_smart") && k.endsWith(suffix)) ||
      keys.find((k) => k.startsWith("sensor.") && k.endsWith(suffix));
    return foundKey ? states[foundKey] : null;
  }

  _findTodoEntityId(child, isParentTask) {
    if (!this._hass?.states) return null;
    const keys = Object.keys(this._hass.states).filter((k) =>
      k.startsWith("todo."),
    );
    const localKeys = keys.filter((k) => k.startsWith("todo.aula_smart_local_"));
    const aulaKeys = keys.filter(
      (k) =>
        k.startsWith("todo.aula_smart_") &&
        !k.startsWith("todo.aula_smart_local_"),
    );
    const otherKeys = keys.filter((k) => !k.startsWith("todo.aula_smart_"));

    if (isParentTask) {
      const hasAulaParent =
        localKeys.find((k) => k.includes("foraeldreopgaver")) ||
        aulaKeys.find((k) => k.includes("foraeldreopgaver"));
      if (hasAulaParent) return hasAulaParent;
      if (localKeys.length > 0 || aulaKeys.length > 0) return null;
      return otherKeys.find((k) => k.includes("foraeldreopgaver")) || null;
    }

    const raw = String(child || "").trim().toLowerCase();
    // Primary: match Home Assistant slugify (æ->ae, ø->o, å->a) before NFD diacritic stripping
    const haSlug = raw
      .replace(/æ/g, "ae")
      .replace(/ø/g, "o")
      .replace(/å/g, "a")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
    // Fallback: traditional Danish transliteration (æ->ae, ø->oe, å->aa)
    const dkSlug = raw
      .replace(/æ/g, "ae")
      .replace(/ø/g, "oe")
      .replace(/å/g, "aa")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
    const simpleSlug = raw.replace(/\s+/g, "_");

    const localPakke = localKeys.filter((k) => k.includes("pakkeliste"));
    const aulaPakke = aulaKeys.filter((k) => k.includes("pakkeliste"));
    const otherPakke = otherKeys.filter((k) => k.includes("pakkeliste"));
    const tiers =
      localPakke.length > 0 || aulaPakke.length > 0
        ? [localPakke, aulaPakke]
        : [otherPakke];
    const findFamilyList = () => {
      for (const tier of tiers) {
        const fam = tier.find(
          (k) => k === "todo.pakkeliste" || k.endsWith("_pakkeliste"),
        );
        if (fam) return fam;
      }
      return null;
    };

    const candidates = [...new Set([haSlug, dkSlug, simpleSlug].filter(Boolean))];
    if (candidates.length === 0) {
      return findFamilyList();
    }
    for (const tier of tiers) {
      for (const cand of candidates) {
        const exactBoundary =
          tier.find((k) => k.endsWith(`_pakkeliste_${cand}`)) ||
          tier.find((k) => k.endsWith(`_${cand}`));
        if (exactBoundary) return exactBoundary;
      }
    }
    return findFamilyList();
  }

  _showToast(text, opts = {}) {
    if (this._disconnected) return;
    this._toast = { text, undoId: opts.undoId || "", tone: opts.tone || "default" };
    this._render();
    if (this._toastTimer) clearTimeout(this._toastTimer);
    const ms = opts.durationMs ?? (opts.undoId ? 6000 : 4000);
    this._toastTimer = setTimeout(() => {
      this._toastTimer = null;
      if (this._disconnected) return;
      this._toast = null;
      this._render();
    }, ms);
  }

  _toggleTodo(item) {
    if (!item?.id) return;
    if (this._config.demo_children > 0) {
      if (this._demoCompleted.has(item.id)) this._demoCompleted.delete(item.id);
      else this._demoCompleted.add(item.id);
      this._render();
      return;
    }
    if (!this._hass) return;
    const isParent = item.stream === "parent_task";
    const todoEntity = this._findTodoEntityId(item.child, isParent);
    if (!todoEntity) {
      this._showToast("Kunne ikke finde pakkeliste i Home Assistant", {
        tone: "error",
      });
      return;
    }
    const nextCompleted = !item.completed;
    this._optimisticCompleted.set(item.id, nextCompleted);
    this._render();

    try {
      Promise.resolve(
        this._hass.callService("todo", "update_item", {
          entity_id: todoEntity,
          item: item.id,
          status: nextCompleted ? "completed" : "needs_action",
        }),
      ).catch(() => {
        if (this._disconnected) return;
        this._optimisticCompleted.delete(item.id);
        this._showToast("Kunne ikke opdatere punktet", { tone: "error" });
      });
    } catch (_err) {
      this._optimisticCompleted.delete(item.id);
      this._showToast("Kunne ikke opdatere punktet", { tone: "error" });
    }
  }

  _dismissItem(item) {
    if (!item?.id) return;
    const id = item.id;
    this._expanded.delete(id);

    if (this._config.demo_children > 0) {
      this._demoDismissed.add(id);
      this._showToast("Punkt skjult", { undoId: id, durationMs: 6000 });
      return;
    }

    this._optimisticRestored.delete(id);
    this._optimisticDismissed.add(id);
    this._optimisticDismissedMap.set(id, item);
    this._showToast("Punkt skjult", { undoId: id, durationMs: 6000 });

    if (typeof this._hass?.callWS === "function") {
      Promise.resolve(
        this._hass.callWS({
          type: "aula_smart/dismiss_action",
          action_id: id,
          dismissed: true,
          ...(this._config.entry_id ? { entry_id: this._config.entry_id } : {}),
        }),
      )
        .then(() => {
          if (this._disconnected) return;
          const huskState = this._findEntity(this._config.husk_entity, "_husk");
          this._maybeFetchRichData(huskState, true);
        })
        .catch(() => {
          if (this._disconnected) return;
          this._optimisticDismissed.delete(id);
          this._optimisticDismissedMap.delete(id);
          this._showToast("Kunne ikke skjule punktet", { tone: "error" });
        });
    }
  }

  _restoreItem(actionId) {
    if (!actionId) return;
    if (this._toast?.undoId === actionId) {
      this._toast = null;
      if (this._toastTimer) clearTimeout(this._toastTimer);
    }

    if (this._config.demo_children > 0) {
      this._demoDismissed.delete(actionId);
      this._showToast("Punkt gendannet ✓", { durationMs: 3000 });
      return;
    }

    this._optimisticDismissed.delete(actionId);
    this._optimisticDismissedMap.delete(actionId);
    this._optimisticRestored.add(actionId);
    this._showToast("Punkt gendannet ✓", { durationMs: 3000 });

    if (typeof this._hass?.callWS === "function") {
      Promise.resolve(
        this._hass.callWS({
          type: "aula_smart/dismiss_action",
          action_id: actionId,
          dismissed: false,
          ...(this._config.entry_id ? { entry_id: this._config.entry_id } : {}),
        }),
      )
        .then(() => {
          if (this._disconnected) return;
          const huskState = this._findEntity(this._config.husk_entity, "_husk");
          this._maybeFetchRichData(huskState, true);
        })
        .catch(() => {
          if (this._disconnected) return;
          this._optimisticRestored.delete(actionId);
          this._showToast("Kunne ikke gendanne punktet", { tone: "error" });
        });
    }
  }

  _openInWeekplan(item, richData, focus) {
    if (!item) return;
    const childName = item.child || "";
    const quote = item.quote || item.title || "";
    const plans = richData?.week_plans || {};
    const plan = childName ? lookupCaseInsensitive(plans, childName) : null;

    let period = "current";
    if (plan) {
      const qLow = quote.toLowerCase().slice(0, 32);
      const curLow = String(plan.current_html_clean || "").toLowerCase();
      const nxtLow = String(plan.next_html_clean || "").toLowerCase();
      if (qLow && !curLow.includes(qLow) && nxtLow.includes(qLow)) {
        period = "next";
      } else if (item.date && focus?.today) {
        const curWk = isoWeekNumber(focus.today);
        const itemWk = isoWeekNumber(item.date);
        if (curWk && itemWk && itemWk !== curWk) period = "next";
      }
    }

    this._weekplanChild = childName;
    this._weekplanPeriod = period;
    this._highlightQuote = quote;
    if (this._config.layout === "wall_tablet") {
      this._tabletWeekplanOpen = true;
    } else {
      this._tab = "weekplan";
    }
    this._render();
    this._scrollToSelector("mark.wp-highlight");
  }

  _effectiveScannerChild(allChildren = this._lastChildrenOrder || []) {
    if (this._scannerChildTouched) return this._scannerChild;
    if (this._scannerChild) return this._scannerChild;
    if (Array.isArray(allChildren) && allChildren.length === 1 && allChildren[0]?.name) {
      return allChildren[0].name;
    }
    return "";
  }

  async _handleSlipFile(file) {
    if (!file) return;
    if (file.size > MAX_UPLOAD_BYTES) {
      this._scannerStep = "error";
      this._scannerError = "Filen er for stor (maks 10 MB). Prøv et mindre billede eller PDF.";
      this._scannerWarning = "";
      this._render();
      return;
    }

    const effectiveChild = this._effectiveScannerChild();
    this._scannerFileName = file.name || "seddel";
    this._scannerStep = "parsing";
    this._scannerError = "";
    this._scannerWarning = "";
    this._render();

    if (this._config.demo_children > 0) {
      if (this._demoSlipTimer) clearTimeout(this._demoSlipTimer);
      this._demoSlipTimer = setTimeout(() => {
        this._demoSlipTimer = null;
        if (this._disconnected) return;
        this._loadDemoSlipDraft();
      }, 350);
      return;
    }

    if (typeof this._hass?.fetchWithAuth !== "function") {
      this._scannerStep = "error";
      this._scannerError = "HTTP-forbindelse til Home Assistant er ikke tilgængelig.";
      this._render();
      return;
    }

    const startDemo = this._config.demo_children;
    try {
      const formData = new FormData();
      if (this._config.entry_id) {
        formData.append("entry_id", this._config.entry_id);
      }
      if (effectiveChild) {
        formData.append("child", effectiveChild);
      }
      formData.append("filename", this._scannerFileName);
      formData.append("mime_type", file.type || "application/octet-stream");
      formData.append("file", file, this._scannerFileName);

      const resp = await this._hass.fetchWithAuth(UPLOAD_API_PATH, {
        method: "POST",
        body: formData,
      });
      if (this._disconnected || startDemo !== this._config.demo_children) return;
      let res = null;
      try {
        res = await resp.json();
      } catch (_jsonErr) {
        res = null;
      }
      if (!resp.ok || !res || res.ok === false) {
        if (resp.status === 413) {
          throw new Error("Filen er for stor (maks 10 MB). Prøv et mindre billede eller PDF.");
        }
        throw new Error(
          res?.error ||
            res?.message ||
            `Kunne ikke læse sedlen lokalt (HTTP ${resp.status}).`,
        );
      }

      const rawDrafts = Array.isArray(res.draft_actions)
        ? res.draft_actions
        : Array.isArray(res.items)
          ? res.items
          : [];

      const rawSummary = String(res.extraction?.summary || "").trim();
      const methodLabel = formatExtractionMethod(res.extraction?.method);
      this._scannerSummary =
        (rawSummary ? formatExtractionMethod(rawSummary) : "") || methodLabel || "";
      this._scannerWarning = String(res.extraction?.warning || "").trim();
      this._scannerDrafts = rawDrafts.map((d) => {
        const rawAmt = d.amount_dkk ?? d.amountDkk;
        const amountDkk =
          rawAmt !== null &&
          rawAmt !== undefined &&
          rawAmt !== "" &&
          Number.isFinite(Number(rawAmt))
            ? Number(rawAmt)
            : undefined;
        const mobilepayBox = String(d.mobilepay_box || d.mobilePayBox || "").trim();
        const rsvpPhone = String(d.rsvp_phone || d.rsvpPhone || "").trim();
        const smsRsvpHref = String(d.sms_rsvp_href || d.smsRsvpHref || "").trim();
        return {
          include: true,
          title: String(d.title || "").trim(),
          date: String(d.date || d.deadline || "").slice(0, 10),
          deadline:
            d.date &&
            d.deadline &&
            String(d.date).slice(0, 10) !== String(d.deadline).slice(0, 10)
              ? String(d.deadline).slice(0, 10)
              : undefined,
          type: TYPE_META[d.type] ? d.type : "husk",
          child: String(d.child || effectiveChild || ""),
          time_place: String(d.time_place || d.timePlace || ""),
          quote: String(d.quote || ""),
          mobilepay_box: mobilepayBox || undefined,
          amount_dkk: amountDkk,
          rsvp_phone: rsvpPhone || undefined,
          sms_rsvp_href: smsRsvpHref || undefined,
          stream:
            d.stream ||
            (d.type === "betaling" || d.type === "svarfrist"
              ? "parent_task"
              : "kid_packing"),
        };
      });

      if (this._scannerDrafts.length === 0) {
        this._scannerDrafts.push({
          include: true,
          title: "",
          date: localTodayIso(),
          type: "husk",
          child: effectiveChild || "",
          time_place: "",
          quote: "",
          stream: "kid_packing",
        });
      }

      this._scannerStep = "review";
      this._render();
    } catch (err) {
      if (this._disconnected || startDemo !== this._config.demo_children) return;
      this._scannerStep = "error";
      this._scannerError = String(err?.message || err || "Ukendt fejl under lokal analyse.");
      this._render();
    }
  }

  _loadDemoSlipDraft() {
    const effectiveChild = this._effectiveScannerChild();
    this._scannerFileName = "juleafslutning_seddel.jpg";
    this._scannerSummary = "Lokal OCR + skole-parser (demo)";
    this._scannerWarning = "";
    this._scannerDrafts = [
      {
        include: true,
        title: "Nissehue og ekstra drikkedunk til juleløb",
        date: "2026-12-11",
        type: "husk",
        child: effectiveChild || "Freja",
        time_place: "Skolegården 10:00",
        quote: "Fredag holder vi juleløb kl. 10 — husk nissehue og drikkedunk.",
        stream: "kid_packing",
      },
      {
        include: true,
        title: "Tilmelding til fællesspisning",
        date: "2026-12-14",
        type: "svarfrist",
        child: effectiveChild || "Freja",
        time_place: "",
        quote: "Giv besked om antal deltagere senest mandag d. 14/12.",
        stream: "parent_task",
      },
    ];
    this._scannerStep = "review";
    this._render();
  }

  async _saveSlipDrafts() {
    const effectiveChild = this._effectiveScannerChild();
    const selected = this._scannerDrafts
      .filter((d) => d.include && String(d.title || "").trim())
      .map((d) => {
        const isParent = d.type === "betaling" || d.type === "svarfrist";
        const rawAmt = d.amount_dkk ?? d.amountDkk;
        const amountDkk =
          rawAmt !== null &&
          rawAmt !== undefined &&
          rawAmt !== "" &&
          Number.isFinite(Number(rawAmt))
            ? Number(rawAmt)
            : undefined;
        const mobilepayBox = String(d.mobilepay_box || d.mobilePayBox || "").trim();
        const rsvpPhone = String(d.rsvp_phone || d.rsvpPhone || "").trim();
        const smsRsvpHref = String(d.sms_rsvp_href || d.smsRsvpHref || "").trim();
        return {
          title: String(d.title).trim(),
          date: d.date || undefined,
          deadline: d.deadline || (isParent ? d.date || undefined : undefined),
          type: d.type || "husk",
          child: d.child || effectiveChild || "",
          time_place: d.time_place || undefined,
          quote: d.quote || undefined,
          mobilepay_box: mobilepayBox || undefined,
          amount_dkk: amountDkk,
          rsvp_phone: rsvpPhone || undefined,
          sms_rsvp_href: smsRsvpHref || undefined,
          stream: isParent ? "parent_task" : "kid_packing",
          source: "ocr",
        };
      });

    if (selected.length === 0) {
      this._scannerError = "Vælg mindst ét punkt med en titel før du gemmer.";
      this._render();
      return;
    }

    if (this._config.demo_children > 0) {
      const nowStamp = Date.now();
      selected.forEach((item, idx) => {
        this._demoSavedItems.push({
          ...item,
          id: `demo-slip-${nowStamp}-${idx}`,
        });
      });
      this._scannerOpen = false;
      this._scannerStep = "pick";
      this._scannerDrafts = [];
      this._scannerWarning = "";
      this._showToast("Gemt til overblik ✓", { tone: "ok" });
      return;
    }

    if (typeof this._hass?.callWS !== "function") {
      this._scannerStep = "error";
      this._scannerError = "WebSocket-forbindelse mangler.";
      this._render();
      return;
    }

    const startDemo = this._config.demo_children;
    this._scannerStep = "saving";
    this._render();

    try {
      const res = await this._hass.callWS({
        type: "aula_smart/save_draft",
        title: this._scannerFileName || "Skoleseddel",
        child: effectiveChild || undefined,
        is_ocr: true,
        items: selected,
        ...(this._config.entry_id ? { entry_id: this._config.entry_id } : {}),
      });
      if (this._disconnected || startDemo !== this._config.demo_children) return;
      if (res && res.ok === false) {
        throw new Error(res.error || "Kunne ikke gemme punkterne.");
      }
      this._scannerOpen = false;
      this._scannerStep = "pick";
      this._scannerDrafts = [];
      this._scannerWarning = "";
      this._richFetchedKey = null;
      const huskState = this._findEntity(this._config.husk_entity, "_husk");
      this._maybeFetchRichData(huskState, true);
      this._showToast("Gemt til overblik ✓", { tone: "ok" });
    } catch (err) {
      if (this._disconnected || startDemo !== this._config.demo_children) return;
      this._scannerStep = "review";
      this._scannerError = String(err?.message || err || "Kunne ikke gemme punkterne.");
      this._render();
    }
  }

  _triggerRefresh() {
    if (this._refreshing) return;
    this._refreshing = true;
    this._render();
    if (this._config.demo_children === 0 && this._hass?.callService) {
      try {
        this._hass.callService("aula_smart", "refresh", {});
      } catch (_err) {
        // Ignore if service is temporarily unavailable
      }
    }
    if (this._refreshTimer) clearTimeout(this._refreshTimer);
    this._refreshTimer = setTimeout(() => {
      this._refreshTimer = null;
      if (this._disconnected) return;
      this._refreshing = false;
      const huskState = this._findEntity(this._config.husk_entity, "_husk");
      this._maybeFetchRichData(huskState, true);
      this._render();
    }, 1100);
  }

  _copyMobilePay(box) {
    if (!box) return;
    copyTextFallback(box);
    this._copiedBox = box;
    this._render();
    if (this._copiedTimer) clearTimeout(this._copiedTimer);
    this._copiedTimer = setTimeout(() => {
      this._copiedTimer = null;
      if (this._disconnected) return;
      this._copiedBox = "";
      this._render();
    }, 2000);
  }

  _resolveData() {
    if (this._config.demo_children > 0) {
      return {
        isDemo: true,
        has_entities: true,
        husk_unavailable: false,
        source_unavailable: false,
        engine_degraded: false,
        updated: "",
        posts_enabled: true,
        ...buildDemoData(
          this._config.demo_children,
          this._demoCompleted,
          this._demoDismissed,
          this._demoSavedItems,
        ),
      };
    }

    const huskState = this._findEntity(this._config.husk_entity, "_husk");
    const tasksState = this._findEntity(
      this._config.tasks_entity,
      "_foraeldreopgaver",
    );
    const postsState = this._findEntity(this._config.posts_entity, "_opslag");
    this._lastRefs = [huskState, tasksState, postsState];

    const has_entities = Boolean(huskState || tasksState || postsState);
    const husk_unavailable =
      huskState?.state === "unavailable" || huskState?.state === "unknown";
    const hAttrs = huskState?.attributes || {};
    const source_unavailable = Boolean(hAttrs.source_unavailable);
    const engine_degraded = Boolean(hAttrs.engine_degraded);
    const tAttrs = tasksState?.attributes || {};
    const pAttrs = postsState?.attributes || {};
    const rich = this._richData || {};

    const rsvpContacts =
      rich.rsvp_contacts && typeof rich.rsvp_contacts === "object"
        ? rich.rsvp_contacts
        : {};
    const mobilepayContacts =
      rich.mobilepay_contacts && typeof rich.mobilepay_contacts === "object"
        ? rich.mobilepay_contacts
        : {};
    const notDismissed = (item) =>
      item && (!item.id || !this._optimisticDismissed.has(item.id));
    const applyOptimisticCompleted = (item) => {
      if (!item?.id || !this._optimisticCompleted.has(item.id)) return item;
      const target = this._optimisticCompleted.get(item.id);
      if (Boolean(item.completed) === target) {
        this._optimisticCompleted.delete(item.id);
        return item;
      }
      return { ...item, completed: target };
    };
    const enrichItem = (rawItem) => {
      const item = applyOptimisticCompleted(rawItem);
      const contact = item?.id ? rsvpContacts[item.id] : null;
      const richMp =
        item?.id && typeof mobilepayContacts[item.id] === "string"
          ? mobilepayContacts[item.id].trim()
          : "";
      const hasContact = contact && typeof contact === "object";
      const addMp = !item?.mobilepay_box && Boolean(richMp);
      if (!hasContact && !addMp) return item;
      return {
        ...item,
        ...(addMp ? { mobilepay_box: richMp } : {}),
        ...(hasContact && contact.rsvp_phone ? { rsvp_phone: contact.rsvp_phone } : {}),
        ...(hasContact && contact.sms_rsvp_href ? { sms_rsvp_href: contact.sms_rsvp_href } : {}),
      };
    };

    const items = (Array.isArray(hAttrs.items) ? hAttrs.items : [])
      .filter(notDismissed)
      .map(enrichItem);
    const todayItems = Array.isArray(hAttrs.today_items)
      ? hAttrs.today_items.filter(notDismissed).map(enrichItem)
      : null;
    const tomorrowItems = Array.isArray(hAttrs.tomorrow_items)
      ? hAttrs.tomorrow_items.filter(notDismissed).map(enrichItem)
      : null;
    const activeItems = (
      Array.isArray(hAttrs.active_day_items)
        ? hAttrs.active_day_items
        : Array.isArray(hAttrs.active_items)
          ? hAttrs.active_items
          : []
    )
      .filter(notDismissed)
      .map(enrichItem);
    const tasks = (Array.isArray(tAttrs.items) ? tAttrs.items : [])
      .filter(notDismissed)
      .map(enrichItem);
    const posts = Array.isArray(pAttrs.items) && pAttrs.items.length > 0
      ? pAttrs.items
      : Array.isArray(rich.posts)
        ? rich.posts
        : [];

    // Merge server dismissed_items with optimistic local dismiss/restore sets
    const dismissedById = new Map();
    for (const item of Array.isArray(rich.dismissed_items) ? rich.dismissed_items : []) {
      if (item?.id && !this._optimisticRestored.has(item.id)) {
        dismissedById.set(item.id, item);
      }
    }
    for (const [id, item] of this._optimisticDismissedMap.entries()) {
      if (this._optimisticDismissed.has(id) && !dismissedById.has(id)) {
        dismissedById.set(id, item);
      }
    }

    // Merge children_status (preferred) with fallback to children (or per-child sensor)
    let rawChildren = [];
    if (Array.isArray(hAttrs.children_status) && hAttrs.children_status.length > 0) {
      rawChildren = hAttrs.children_status;
    } else if (Array.isArray(hAttrs.children) && hAttrs.children.length > 0) {
      rawChildren = hAttrs.children;
    } else if (hAttrs.child) {
      rawChildren = [
        {
          name: hAttrs.child,
          show_tomorrow: Boolean(hAttrs.show_tomorrow),
          flip_reason: hAttrs.flip_reason || "today",
        },
      ];
    } else {
      const seen = new Set();
      for (const item of [...items, ...tasks]) {
        if (item.child && !seen.has(item.child)) {
          seen.add(item.child);
          rawChildren.push({ name: item.child });
        }
      }
    }

    const sleepByChild = rich.sleep_by_child || {};
    const children_status = rawChildren
      .filter((c) => c && c.name)
      .map((c) => ({
        name: String(c.name),
        institution_type: c.institution_type || c.institutionType || "school",
        presence_state: c.presence_state ?? c.presenceState ?? "",
        check_in: c.check_in ?? c.checkIn ?? "",
        check_out: c.check_out ?? c.checkOut ?? "",
        expected_in: c.expected_in ?? c.expectedIn ?? "",
        expected_out: c.expected_out ?? c.expectedOut ?? "",
        picked_up_by: c.picked_up_by ?? c.pickedUpBy ?? "",
        picked_up_short: c.picked_up_short ?? c.pickedUpShort ?? "",
        location: c.location || "",
        comment: c.comment || "",
        sleep_today: formatSleepSummary(
          c.sleep_today ?? c.sleepToday,
          lookupCaseInsensitive(sleepByChild, c.name),
        ),
        show_tomorrow: Boolean(c.show_tomorrow ?? c.showTomorrow ?? false),
        flip_reason: c.flip_reason ?? c.flipReason ?? "today",
        active_lessons: Array.isArray(c.active_lessons) ? c.active_lessons : null,
        today_lessons: Array.isArray(c.today_lessons) ? c.today_lessons : null,
        tomorrow_lessons: Array.isArray(c.tomorrow_lessons) ? c.tomorrow_lessons : null,
      }));

    return {
      isDemo: false,
      has_entities,
      husk_unavailable,
      source_unavailable,
      engine_degraded,
      updated: hAttrs.updated || rich.updated || "",
      today: hAttrs.today || rich.today || "",
      tomorrow: hAttrs.tomorrow || "",
      active_day: hAttrs.active_day || hAttrs.active_date || rich.active_day || "",
      active_day_label: hAttrs.active_day_label || rich.active_day_label || "",
      is_weekend_rollover:
        typeof hAttrs.is_weekend_rollover === "boolean"
          ? hAttrs.is_weekend_rollover
          : null,
      parser_version: hAttrs.parser_version || "",
      children_status,
      items,
      today_items: todayItems,
      tomorrow_items: tomorrowItems,
      active_day_items: activeItems,
      active_lessons: hAttrs.active_lessons || null,
      today_lessons: hAttrs.today_lessons || null,
      tomorrow_lessons: hAttrs.tomorrow_lessons || null,
      tasks,
      posts,
      posts_enabled: typeof pAttrs.posts_enabled === "boolean" ? pAttrs.posts_enabled : true,
      rich: {
        week_plans: rich.week_plans || {},
        week_schedules: rich.week_schedules || {},
        birthdays: Array.isArray(rich.birthdays) ? rich.birthdays : [],
        meetings: Array.isArray(rich.meetings) ? rich.meetings : [],
        sleep_by_child: sleepByChild,
        dismissed_items: [...dismissedById.values()],
      },
    };
  }

  _resolveActiveFocus(data, filteredChildren) {
    const today = data.today || localTodayIso();
    const tomorrow = data.tomorrow || addDaysIso(today, 1);

    let showTomorrow = false;
    if (filteredChildren.length === 1) {
      showTomorrow = Boolean(filteredChildren[0].show_tomorrow);
    } else if (data.active_day) {
      showTomorrow = data.active_day > today;
    } else if (filteredChildren.length > 0) {
      showTomorrow = filteredChildren.some((c) => c.show_tomorrow);
    }

    let activeDay = "";
    let rolledClientSide = false;

    if (filteredChildren.length === 1) {
      activeDay = computeActiveDayIso(today, showTomorrow);
      if (data.active_day && activeDay !== data.active_day) {
        rolledClientSide = true;
      }
    } else if (data.active_day) {
      if (isWeekendIso(data.active_day)) {
        activeDay = rollWeekendToMonday(data.active_day);
        rolledClientSide = true;
      } else {
        activeDay = data.active_day.slice(0, 10);
      }
    } else {
      activeDay = computeActiveDayIso(today, showTomorrow);
      rolledClientSide = isWeekendIso(showTomorrow ? tomorrow : today);
    }

    const rawTarget = showTomorrow ? tomorrow : today;
    const clientWeekendRollover =
      isWeekendIso(today) ||
      isWeekendIso(rawTarget) ||
      (Boolean(activeDay) && Boolean(tomorrow) && activeDay > tomorrow);

    const isWeekendRollover =
      !rolledClientSide && typeof data.is_weekend_rollover === "boolean"
        ? data.is_weekend_rollover || clientWeekendRollover
        : clientWeekendRollover;

    const activeLabel =
      !rolledClientSide &&
      data.active_day_label &&
      activeDay === (data.active_day || "").slice(0, 10)
        ? data.active_day_label
        : computeActiveDayLabel(today, activeDay);

    return {
      today,
      tomorrow,
      activeDay,
      activeLabel,
      isTomorrow: activeDay === tomorrow,
      isFuture: Boolean(activeDay && today && activeDay > today),
      isWeekendRollover,
      rolledClientSide,
    };
  }

  _extractLessons(data, activeChildren, focus) {
    const allowedNames = new Set(activeChildren.map((c) => c.name.toLowerCase()));
    const readFromSource = (source) => {
      const result = [];
      if (Array.isArray(source)) {
        const fallbackChild = activeChildren.length === 1 ? activeChildren[0].name : "";
        for (const lesson of source) {
          if (!lesson || !lesson.subject) continue;
          const cName = lesson.child || fallbackChild;
          if (allowedNames.size > 0 && cName && !allowedNames.has(cName.toLowerCase())) {
            continue;
          }
          result.push({ ...lesson, child: cName });
        }
        return result;
      }
      if (source && typeof source === "object") {
        for (const [childName, list] of Object.entries(source)) {
          if (!Array.isArray(list)) continue;
          if (allowedNames.size > 0 && !allowedNames.has(childName.toLowerCase())) {
            continue;
          }
          for (const lesson of list) {
            if (lesson && lesson.subject) {
              result.push({ ...lesson, child: childName });
            }
          }
        }
      }
      return result;
    };

    if (!focus.rolledClientSide && data.active_lessons) {
      const activeRes = readFromSource(data.active_lessons);
      if (activeRes.length > 0) return activeRes;
    }

    const preferredField = focus.isFuture ? "tomorrow_lessons" : "today_lessons";
    const fieldRes = readFromSource(data[preferredField]);
    if (fieldRes.length > 0) return fieldRes;

    const nestedOut = [];
    for (const c of activeChildren) {
      const nested =
        (!focus.rolledClientSide && Array.isArray(c.active_lessons) && c.active_lessons.length > 0
          ? c.active_lessons
          : c[preferredField]) || [];
      if (Array.isArray(nested)) {
        for (const lesson of nested) {
          if (lesson && lesson.subject) {
            nestedOut.push({ ...lesson, child: c.name });
          }
        }
      }
    }
    return nestedOut;
  }

  _renderStatusBanner(data) {
    if (data.isDemo) return "";
    const isUnconfigured = !data.has_entities || data.husk_unavailable;
    const isSourceUnavailable = Boolean(data.source_unavailable);
    const isEngineDegraded = Boolean(data.engine_degraded);
    if (!isUnconfigured && !isSourceUnavailable && !isEngineDegraded) return "";

    const tone = isUnconfigured ? "warn" : "degraded";
    const msg = isUnconfigured
      ? "Venter på data fra Aula Smart (Local) - tjek at integrationen er sat op og kører."
      : isSourceUnavailable
        ? "Aula svarer ikke lige nu - viser sidst kendte data."
        : "Lokal analyse-motor svarer ikke lige nu - viser sidst kendte data.";
    return `
      <div class="status-banner tone-${tone}" role="status" aria-live="polite">
        <span class="status-banner-dot" aria-hidden="true"></span>
        <span class="status-banner-text">${esc(msg)}</span>
      </div>
    `;
  }

  _renderCircadianHeader(data, focus, statusBadge, actionBtns, isCompact, isUnconfigured = false, isDaycareOnly = false) {
    const greet = isUnconfigured
      ? { icon: "", text: "Afventer data", isWeekend: false }
      : getCircadianGreeting(focus.today, focus.isWeekendRollover);
    const dateStr = fmtShortDate(focus.today);
    const wk = isoWeekNumber(focus.today);
    const syncClock = formatSyncClock(data.updated);
    const metaParts = [dateStr, wk ? `Uge ${wk}` : ""].filter(Boolean).join(" · ");
    const isFutureFocus = Boolean(focus.activeDay && focus.activeDay > focus.today);
    const focusIcon = isFutureFocus ? SVG_ICONS.moon : SVG_ICONS.sun;
    const displayTitle =
      isDaycareOnly &&
      (!this._config.title || this._config.title === DEFAULT_CONFIG.title)
        ? "Dagtilbud & Husk"
        : this._config.title;

    if (isCompact) {
      return `
        <div class="circ-head compact">
          <div class="head">
            <div class="head-left">
              <span class="brand-mark compact">${SVG_ICONS.backpack}</span>
              <div class="head-title-col">
                <div class="head-title-row">
                  <h2>${esc(displayTitle)}</h2>
                  ${syncClock ? `<span class="sync-clock"><span class="live-dot"></span>${esc(syncClock)}</span>` : ""}
                  ${data.isDemo ? statusBadge : ""}
                </div>
                <div class="circ-kicker-row">
                  <span class="circ-greet ${greet.isWeekend ? "is-weekend" : ""}">${esc(greet.text)}</span>
                  ${metaParts ? `<span class="circ-meta">${esc(metaParts)}</span>` : ""}
                </div>
              </div>
            </div>
            <div class="head-right">
              <span class="pill accent focus-pill">Fokus: ${esc(focus.activeLabel)} ${focusIcon}</span>
              ${actionBtns}
            </div>
          </div>
        </div>
      `;
    }

    return `
      <div class="circ-head">
        <div class="head">
          <div class="head-left">
            <span class="brand-mark">${SVG_ICONS.backpack}</span>
            <div class="head-title-col">
              <div class="head-title-row">
                <h2>${esc(displayTitle)}</h2>
                ${syncClock ? `<span class="sync-clock"><span class="live-dot"></span>${esc(syncClock)}</span>` : ""}
                ${data.isDemo ? statusBadge : ""}
              </div>
              <div class="circ-kicker-row">
                <span class="circ-greet ${greet.isWeekend ? "is-weekend" : ""}">${esc(greet.text)}</span>
                ${metaParts ? `<span class="circ-meta">${esc(metaParts)}</span>` : ""}
                ${!isUnconfigured && focus.isWeekendRollover && !greet.isWeekend ? `<span class="pill weekend">Weekend-ro</span>` : ""}
              </div>
            </div>
          </div>
          <div class="head-right">
            ${actionBtns}
          </div>
        </div>
      </div>
    `;
  }

  _renderSearchBar() {
    if (!this._config.show_search || !this._searchOpen) return "";
    const q = this._searchQuery;
    return `
      <div class="search-bar">
        <span class="search-ico" aria-hidden="true">🔍</span>
        <input
          type="search"
          class="search-input"
          data-action="search-input"
          placeholder="Søg i pakkeliste, ugeplan, skema, fødselsdage…"
          value="${esc(q)}"
          aria-label="Søg lokalt på tværs af Aula"
        />
        ${
          q
            ? `<button type="button" class="search-clear" data-action="clear-search" aria-label="Ryd søgning">✕</button>`
            : ""
        }
      </div>
    `;
  }

  _renderSearchResults(query, ctx) {
    const q = query.trim().toLowerCase();
    if (!q) return "";
    const { allHusk, allTasks, allPosts, birthdays, meetings, weekPlans, weekSchedules, showChildChip } = ctx;

    const matchStr = (...parts) =>
      parts.some((p) => String(p || "").toLowerCase().includes(q));

    const hitHusk = allHusk.filter((i) =>
      matchStr(i.title, i.quote, i.time_place, i.child, i.type),
    );
    const hitTasks = allTasks.filter((t) =>
      matchStr(t.title, t.quote, t.mobilepay_box, t.child, t.type),
    );
    const hitPosts = allPosts.filter((p) =>
      matchStr(p.title, p.summary, p.child),
    );
    const hitBirthdays = birthdays.filter((b) => matchStr(b.name, b.child, b.date));
    const hitMeetings = meetings.filter((m) =>
      matchStr(m.summary, m.location, m.child, m.date),
    );

    const hitWeekplans = [];
    for (const [childName, plan] of Object.entries(weekPlans || {})) {
      if (!plan) continue;
      for (const [period, field, labelField] of [
        ["current", "current_html_clean", "current_week_label"],
        ["next", "next_html_clean", "next_week_label"],
      ]) {
        const text = String(plan[field] || "");
        const idx = text.toLowerCase().indexOf(q);
        if (idx !== -1) {
          const start = Math.max(0, idx - 36);
          const end = Math.min(text.length, idx + q.length + 76);
          const snippet = `${start > 0 ? "…" : ""}${text.slice(start, end).replace(/\s+/g, " ")}${end < text.length ? "…" : ""}`;
          hitWeekplans.push({
            child: childName,
            period,
            weekLabel: plan[labelField] || (period === "current" ? "Denne uge" : "Næste uge"),
            snippet,
          });
        }
      }
    }

    const hitSchedule = [];
    for (const [childName, rawSch] of Object.entries(weekSchedules || {})) {
      const days = normalizeWeekSchedule(rawSch);
      for (const day of days) {
        for (const l of day.lessons) {
          if (matchStr(l.subject, l.note, day.label, childName)) {
            hitSchedule.push({ child: childName, dayLabel: day.label, lesson: l });
          }
        }
      }
    }

    const totalHits =
      hitHusk.length +
      hitTasks.length +
      hitPosts.length +
      hitWeekplans.length +
      hitSchedule.length +
      hitBirthdays.length +
      hitMeetings.length;

    const sections = [];
    if (hitHusk.length > 0) {
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">🎒 Huskeliste (${hitHusk.length})</div>
          <div class="list">${hitHusk.slice(0, 8).map((i) => this._renderItem(i, showChildChip)).join("")}</div>
        </div>
      `);
    }
    if (hitTasks.length > 0) {
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">📝 Forældreopgaver (${hitTasks.length})</div>
          <div class="list">${hitTasks.slice(0, 6).map((t) => this._renderItem(t, showChildChip)).join("")}</div>
        </div>
      `);
    }
    if (hitWeekplans.length > 0) {
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">📖 Ugeplaner (${hitWeekplans.length})</div>
          <div class="sr-cards">
            ${hitWeekplans
              .map(
                (w) => `
                  <button type="button" class="sr-wp-card" data-action="search-jump-wp" data-child="${esc(w.child)}" data-period="${esc(w.period)}">
                    <div class="sr-wp-top">
                      <span class="chip child">${esc(w.child)}</span>
                      <span class="sr-wp-wk">${esc(w.weekLabel)}</span>
                    </div>
                    <div class="sr-wp-snip">${highlightEscapedText(w.snippet, query)}</div>
                  </button>
                `,
              )
              .join("")}
          </div>
        </div>
      `);
    }
    if (hitSchedule.length > 0) {
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">📅 Skema (${hitSchedule.length})</div>
          <div class="sch-rows">
            ${hitSchedule
              .slice(0, 8)
              .map((h) => {
                const { cls, icon } = classifyLesson(h.lesson.subject);
                const tStr = h.lesson.start && h.lesson.end ? `${h.lesson.start}–${h.lesson.end}` : h.lesson.start || "";
                return `
                  <div class="sch-row ${cls}">
                    <span class="sch-row-time">${esc(h.dayLabel)}${tStr ? ` · ${esc(tStr)}` : ""}</span>
                    <span class="sch-row-subj">${icon ? `<span class="sch-ico">${icon}</span>` : ""}${esc(h.lesson.subject)}</span>
                    ${showChildChip ? `<span class="sch-row-note">${esc(h.child)}</span>` : ""}
                  </div>
                `;
              })
              .join("")}
          </div>
        </div>
      `);
    }
    if (hitBirthdays.length > 0 || hitMeetings.length > 0) {
      const bmRows = [
        ...hitMeetings.map(
          (m) => `<div class="bm-row"><span class="bm-ico">🤝</span><span class="bm-text">${esc(m.summary || "Samtale")}${m.child ? ` · ${esc(m.child)}` : ""}</span><span class="bm-pill">${esc(fmtShortDate(m.date))}${m.start ? ` ${esc(m.start)}` : ""}</span></div>`,
        ),
        ...hitBirthdays.map(
          (b) => `<div class="bm-row"><span class="bm-ico">🎂</span><span class="bm-text">${esc(b.name)}${b.child ? ` (${esc(b.child)})` : ""}</span><span class="bm-pill">${esc(fmtShortDate(b.date))}</span></div>`,
        ),
      ];
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">🎂 Fødselsdage & 🤝 Samtaler (${bmRows.length})</div>
          <div class="bm-list">${bmRows.join("")}</div>
        </div>
      `);
    }
    if (hitPosts.length > 0) {
      sections.push(`
        <div class="sr-section">
          <div class="sr-head">📬 Opslag (${hitPosts.length})</div>
          <div class="post-list">
            ${hitPosts
              .slice(0, 5)
              .map(
                (p) => `
                  <div class="post-card ${p.relevant ? "relevant" : "info-only"}">
                    <div class="post-head"><span class="post-title">${esc(p.title)}</span></div>
                    ${p.summary ? `<div class="post-summary">${esc(p.summary)}</div>` : ""}
                  </div>
                `,
              )
              .join("")}
          </div>
        </div>
      `);
    }

    return `
      <div class="search-results">
        <div class="sr-bar">
          <span class="sr-count">${totalHits} ${totalHits === 1 ? "resultat" : "resultater"} for "${esc(query.trim())}"</span>
          <button type="button" class="mini-switch" data-action="clear-search">Luk søgning</button>
        </div>
        ${
          sections.length > 0
            ? sections.join("")
            : `<div class="empty">Ingen match for "${esc(query.trim())}"</div>`
        }
      </div>
    `;
  }

  _renderStatusStrip(allChildren, activeFilterName, isCompact, sleepByChild = {}) {
    if (!this._config.show_status_strip || allChildren.length === 0) return "";
    const countClass =
      allChildren.length === 1
        ? "count-1"
        : allChildren.length === 2
          ? "count-2"
          : allChildren.length === 3
            ? "count-3"
            : "count-many";
    const clickable = allChildren.length > 1 && !this._config.child_filter;

    const cards = allChildren
      .map((c) => {
        const instKey = String(c.institution_type || "school").toLowerCase();
        const inst = INST_META[instKey] || INST_META.school;
        const pLabel = normalizePresence(c.presence_state);
        const tone = presenceTone(pLabel);
        const isSelected =
          clickable &&
          activeFilterName &&
          childNamesMatch(c.name, activeFilterName);

        const shortBy = shortenPickedUp(c.picked_up_short, c.picked_up_by);
        const isNoisyDefaultIn =
          pLabel.toLowerCase().includes("ikke kommet") &&
          !c.check_in &&
          !c.check_out &&
          !c.expected_out &&
          (!c.expected_in || c.expected_in === "05:00" || c.expected_in === "00:00");
        let timeLine = "";
        if (c.check_out) {
          timeLine = `Ud ${c.check_out}${shortBy ? ` · ${shortBy}` : ""}`;
        } else if (c.check_in && c.expected_out) {
          timeLine = `Ind ${c.check_in} · Ud ~${c.expected_out}${shortBy ? ` · ${shortBy}` : ""}`;
        } else if (c.check_in) {
          timeLine = `Ind ${c.check_in}${shortBy ? ` · ${shortBy}` : ""}`;
        } else if (!isNoisyDefaultIn && (c.expected_in || c.expected_out)) {
          timeLine = `${c.expected_in || "?"}–${c.expected_out || "?"}${shortBy ? ` · ${shortBy}` : ""}`;
        } else if (shortBy) {
          timeLine = `Hentes: ${shortBy}`;
        }

        const extraBits = [c.location, c.comment].filter(Boolean).join(" · ");
        const sleepText = this._config.show_sleep_timeline
          ? formatSleepSummary(c.sleep_today, lookupCaseInsensitive(sleepByChild, c.name))
          : "";

        const dotColor = childDotVar(c.name, allChildren);
        if (isCompact) {
          const compactTime = c.check_out
            ? `${c.check_out}${shortBy ? ` · ${shortBy}` : ""}`
            : c.expected_out
              ? `~${c.expected_out}`
              : "";
          return `
            <div class="status-pill ${tone} ${isSelected ? "selected" : ""}"
                 ${clickable ? `data-action="select-child" data-child="${esc(c.name)}" role="button" tabindex="0"` : ""}>
              <span class="child-dot" style="background:${dotColor}"></span>
              <span class="st-name">${esc(c.name)}</span>
              <span class="st-state">${esc(pLabel)}</span>
              ${compactTime ? `<span class="st-time">${esc(compactTime)}</span>` : ""}
              ${sleepText ? `<span class="st-sleep" title="Lur i dag">💤 ${esc(sleepText)}</span>` : ""}
            </div>
          `;
        }

        return `
          <div class="child-card ${tone} ${isSelected ? "selected" : ""} ${clickable ? "clickable" : ""}"
               ${clickable ? `data-action="select-child" data-child="${esc(c.name)}" role="button" tabindex="0"` : ""}>
            <div class="cc-top">
              <div class="cc-name-wrap">
                <span class="child-dot" style="background:${dotColor}"></span>
                <span class="cc-name">${esc(c.name)}</span>
                <span class="cc-inst" title="${esc(inst.label)}">${inst.icon}</span>
              </div>
              <span class="presence-badge ${tone}"><span class="dot"></span>${esc(pLabel)}</span>
            </div>
            ${timeLine ? `<div class="cc-time">${esc(timeLine)}</div>` : ""}
            ${extraBits ? `<div class="cc-meta">${esc(extraBits)}</div>` : ""}
            ${sleepText ? `<div class="cc-sleep" title="Lur i dag">💤 ${esc(sleepText)}</div>` : ""}
          </div>
        `;
      })
      .join("");

    if (isCompact) {
      return `<div class="compact-status-strip">${cards}</div>`;
    }
    return `<div class="children-grid ${countClass}">${cards}</div>`;
  }

  _renderChildFilterPills(allChildren, activeFilterName, focus = null) {
    const isFutureFocus = Boolean(focus && focus.activeDay && focus.activeDay > focus.today);
    const focusChip = focus
      ? `<span class="pill accent focus-pill">Fokus: ${esc(focus.activeLabel)} ${isFutureFocus ? SVG_ICONS.moon : SVG_ICONS.sun}</span>`
      : "";
    if (this._config.child_filter || allChildren.length <= 1) {
      return focusChip ? `<div class="focus-only-row">${focusChip}</div>` : "";
    }
    const pills = [
      `<button type="button" class="filter-pill all-pill ${!activeFilterName ? "active" : ""}" role="tab" aria-selected="${!activeFilterName ? "true" : "false"}" tabindex="${!activeFilterName ? "0" : "-1"}" data-action="filter-child" data-child="">Alle</button>`,
      ...allChildren.map((c) => {
        const isAct =
          activeFilterName &&
          childNamesMatch(c.name, activeFilterName);
        const dotColor = childDotVar(c.name, allChildren);
        return `<button type="button" class="filter-pill ${isAct ? "active" : ""}" role="tab" aria-selected="${isAct ? "true" : "false"}" tabindex="${isAct ? "0" : "-1"}" data-action="filter-child" data-child="${esc(c.name)}"><span class="child-dot" style="background:${dotColor}"></span><span>${esc(c.name)}</span></button>`;
      }),
    ];
    return `
      <div class="filter-focus-row">
        <div class="filter-bar" role="tablist" aria-label="Filtrer efter barn">${pills.join("")}</div>
        ${focusChip}
      </div>
    `;
  }

  _renderPackProgress(activeItems, activeLabel, isWeekendRollover, isDaycareOnly = false) {
    if (!this._config.show_pack_progress) return "";
    const total = activeItems.length;
    const done = activeItems.filter((i) => i.completed).length;
    const pct = total === 0 ? 100 : Math.round((done / total) * 100);
    const allReady = pct === 100;
    const lowerFriendly =
      activeLabel === "I dag" || activeLabel === "I morgen"
        ? activeLabel.toLowerCase()
        : activeLabel;

    let statusText = "";
    if (total === 0) {
      statusText = isWeekendRollover
        ? `☀️ Alt roligt til ${activeLabel}`
        : `✓ Intet at pakke ${lowerFriendly}`;
    } else if (allReady) {
      statusText = `✓ Klar til ${lowerFriendly}!`;
    } else {
      statusText = `${done}/${total} pakket`;
    }

    const packLabel = isDaycareOnly ? "Rygsæk" : "Skoletaske";

    return `
      <div class="pack-box ${allReady ? "ready" : ""}">
        <div class="pack-top">
          <span class="pack-title">🎒 ${packLabel} · ${esc(activeLabel)}</span>
          <span class="pack-stat">${esc(statusText)}</span>
        </div>
        <div class="pack-track" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
          <div class="pack-fill" style="width:${pct}%"></div>
        </div>
      </div>
    `;
  }

  _renderTaskSpotlight(allTasks, openTasks) {
    if (!this._config.show_parent_tasks || openTasks <= 0 || this._tab === "tasks") {
      return "";
    }
    const openSorted = allTasks
      .filter((t) => !t.completed)
      .slice()
      .sort((a, b) =>
        (a.deadline || a.date || "9999-12-31").localeCompare(
          b.deadline || b.date || "9999-12-31",
        ),
      );
    const nextTask = openSorted[0];
    if (!nextTask) return "";

    const { title: cleanTaskTitle } = parseItemTitleAndSource(nextTask);
    const appendDeadline =
      Boolean(nextTask.deadline) && !hasInlineDeadline(cleanTaskTitle);
    const shortTaskTitle = shortenTitle(cleanTaskTitle, appendDeadline ? 36 : 56);
    const childPrefix = nextTask.child ? `${nextTask.child}: ` : "";
    const deadlineText = appendDeadline
      ? ` · inden ${fmtShortDate(nextTask.deadline)}`
      : "";
    const countLabel =
      openTasks === 1 ? "1 forældreopgave" : `${openTasks} forældreopgaver`;

    return `
      <button type="button" class="task-spotlight" data-action="goto-tasks">
        <span class="spot-dot" aria-hidden="true"></span>
        <span class="spot-body">
          <span class="spot-count">${esc(countLabel)}</span>
          <span class="spot-sep">·</span>
          <span class="spot-next">Næste: ${childPrefix ? `<span class="spot-child">${esc(childPrefix)}</span>` : ""}${esc(shortTaskTitle)}${deadlineText ? `<span class="spot-deadline">${esc(deadlineText)}</span>` : ""}</span>
        </span>
        <span class="spot-arrow" aria-hidden="true">${SVG_ICONS.chevronRight}</span>
      </button>
    `;
  }

  _renderMeetingSpotlight(meetings, focus) {
    if (!this._config.show_birthdays_meetings || !Array.isArray(meetings) || meetings.length === 0) {
      return "";
    }
    const soon = meetings
      .map((m) => {
        const d =
          m.days_until !== undefined && m.days_until !== null
            ? Number(m.days_until)
            : daysBetweenIso(focus.today, m.date);
        return { ...m, _days: d };
      })
      .filter((m) => m._days !== null && m._days >= 0 && m._days <= 14)
      .sort((a, b) => (a._days - b._days) || String(a.start || "").localeCompare(String(b.start || "")));

    if (soon.length === 0) return "";
    const m = soon[0];
    const dateLabel = fmtShortDate(m.date) || m.date || "";
    const daysBadge = formatDaysUntil(m._days);
    const parts = [m.child, `${dateLabel}${m.start ? ` ${m.start}` : ""}`].filter(Boolean).join(" · ");

    return `
      <button type="button" class="meeting-spotlight" data-action="focus-meetings">
        <span class="spot-ico" aria-hidden="true">🤝</span>
        <span class="spot-body meeting-body">
          <span class="meeting-title">Samtale</span>
          <span class="spot-sep">·</span>
          <span class="spot-next">${esc(parts)}${m.location ? ` · ${esc(m.location)}` : ""}</span>
        </span>
        ${daysBadge ? `<span class="meeting-days">${esc(daysBadge)}</span>` : ""}
      </button>
    `;
  }

  _renderRadarChips(allHusk, allTasks, focus, openTasks, meetings = []) {
    const chips = [];
    const candidates = allHusk
      .filter((i) => !i.completed && (!i.date || i.date >= focus.today))
      .slice()
      .sort((a, b) => {
        const pa = TYPE_ORDER[a.type] ?? 9;
        const pb = TYPE_ORDER[b.type] ?? 9;
        const da = a.date || "9999-12-31";
        const db = b.date || "9999-12-31";
        return pa - pb || da.localeCompare(db);
      });

    const maxItemChips = openTasks > 0 && this._config.show_parent_tasks ? 3 : 4;
    for (const item of candidates) {
      if (chips.length >= maxItemChips) break;
      const kind = resolveCompletionKind(item);
      const ico = resolveItemIcon(item, kind);
      const label = shortenTitle(item.title, 20);
      if (!label) continue;
      const typeCls = esc(item.type || "husk");
      chips.push(
        `<span class="radar-chip type-${typeCls}">${ico} ${esc(label)}</span>`,
      );
    }

    if (
      this._config.show_birthdays_meetings &&
      chips.length < maxItemChips &&
      Array.isArray(meetings) &&
      meetings.length > 0
    ) {
      const m = meetings[0];
      const d =
        m.days_until !== undefined && m.days_until !== null
          ? Number(m.days_until)
          : daysBetweenIso(focus.today, m.date);
      if (d !== null && d >= 0 && d <= 14) {
        chips.push(
          `<span class="radar-chip type-svarfrist">🤝 Samtale ${esc(fmtShortDate(m.date))}</span>`,
        );
      }
    }

    if (openTasks > 0 && this._config.show_parent_tasks) {
      chips.push(
        `<button type="button" class="radar-chip type-svarfrist radar-btn" data-action="toggle-compact-tasks">📝 ${openTasks} forældre</button>`,
      );
    }

    if (chips.length === 0) return "";
    return `
      <div class="radar-strip" aria-label="Ugens radar">
        ${chips.slice(0, 4).join("")}
      </div>
    `;
  }

  _renderScheduleStrip(
    lessons,
    activeLabel,
    showChildPrefix,
    layout = "standard",
    weekSchedules = {},
    visibleChildren = [],
  ) {
    if (!this._config.show_schedule) return "";

    // Filter weekSchedules to visible children
    const allowedNames = new Set(visibleChildren.map((c) => c.name.toLowerCase()));
    const filteredWeekEntries = [];
    for (const [childName, rawSch] of Object.entries(weekSchedules || {})) {
      if (allowedNames.size > 0 && !allowedNames.has(childName.toLowerCase())) continue;
      const norm = normalizeWeekSchedule(rawSch);
      if (norm.some((d) => d.lessons.length > 0)) {
        filteredWeekEntries.push([childName, norm]);
      }
    }

    if (lessons.length === 0 && filteredWeekEntries.length === 0) return "";
    const isExpanded = this._isScheduleExpanded(layout);
    const hasWeekView = filteredWeekEntries.length > 0 && layout !== "compact";
    const activeMode = hasWeekView && this._scheduleMode === "week" ? "week" : "day";

    // Group day lessons by child preserving order
    const byChild = new Map();
    for (const l of lessons) {
      const key = String(l.child || "");
      if (!byChild.has(key)) byChild.set(key, []);
      byChild.get(key).push(l);
    }
    const grouped = [...byChild.entries()].map(([childName, list]) => {
      const sorted = list.slice().sort((a, b) => {
        const sa = String(a.start || "");
        const sb = String(b.start || "");
        if (!sa || !sb) return 0;
        return sa.localeCompare(sb);
      });
      return [childName, sorted];
    });

    const summaryParts = grouped
      .map(([childName, list]) => {
        const starts = list.map((l) => l.start).filter(Boolean).sort();
        const ends = list.map((l) => l.end).filter(Boolean).sort();
        const minStart = starts[0] || "";
        const maxEnd = ends.length > 0 ? ends[ends.length - 1] : "";
        const range =
          minStart && maxEnd ? `${minStart}–${maxEnd}` : minStart || maxEnd;

        const seen = new Set();
        const gearSubjs = [];
        const otherSubjs = [];
        for (const l of list) {
          const subj = String(l.subject || "").trim();
          if (!subj || seen.has(subj.toLowerCase())) continue;
          seen.add(subj.toLowerCase());
          if (classifyLesson(subj).cls) gearSubjs.push(subj);
          else otherSubjs.push(subj);
        }
        const maxSubj = grouped.length > 1 ? 2 : 3;
        const preview = [...gearSubjs, ...otherSubjs].slice(0, maxSubj);
        const subjStr = preview.length > 0 ? `(${preview.join(", ")})` : "";
        const body = [range, subjStr].filter(Boolean).join(" ");
        if (!body) return "";
        return showChildPrefix && childName ? `${childName}: ${body}` : body;
      })
      .filter(Boolean);

    const summaryText = summaryParts.join(" · ");

    let expandedHtml = "";
    if (isExpanded) {
      const modeToggleHtml = hasWeekView
        ? `
          <div class="sch-mode-bar">
            <div class="seg-toggle" role="tablist" aria-label="Skemavisning">
              <button type="button" class="seg-btn ${activeMode === "day" ? "active" : ""}" role="tab" aria-selected="${activeMode === "day" ? "true" : "false"}" tabindex="${activeMode === "day" ? "0" : "-1"}" data-action="schedule-mode" data-mode="day">Dag</button>
              <button type="button" class="seg-btn ${activeMode === "week" ? "active" : ""}" role="tab" aria-selected="${activeMode === "week" ? "true" : "false"}" tabindex="${activeMode === "week" ? "0" : "-1"}" data-action="schedule-mode" data-mode="week">Uge (Man–Fre)</button>
            </div>
          </div>
        `
        : "";

      if (activeMode === "week") {
        const weekHtml = filteredWeekEntries
          .map(([childName, days]) => {
            const colsHtml = days
              .map((d) => {
                const dayLessonsHtml =
                  d.lessons.length > 0
                    ? d.lessons
                        .map((l) => {
                          const { icon, isSpecial } = classifyLesson(l.subject);
                          const timeShort = l.start || "";
                          return `
                            <div class="wsch-lesson ${isSpecial ? "is-special" : ""}">
                              ${timeShort ? `<span class="wsch-time">${esc(timeShort)}</span>` : ""}
                              <span class="wsch-subj">${icon ? `<span class="sch-ico">${icon}</span>` : ""}${esc(l.subject)}</span>
                            </div>
                          `;
                        })
                        .join("")
                    : `<div class="wsch-empty">–</div>`;
                return `
                  <div class="wsch-day">
                    <div class="wsch-day-head">${esc(d.label)}</div>
                    <div class="wsch-day-list">${dayLessonsHtml}</div>
                  </div>
                `;
              })
              .join("");

            return `
              <div class="sch-group">
                ${showChildPrefix && childName ? `<div class="sch-group-head">${esc(childName)}</div>` : ""}
                <div class="week-schedule-grid">${colsHtml}</div>
              </div>
            `;
          })
          .join("");
        expandedHtml = `<div class="schedule-body">${modeToggleHtml}${weekHtml}</div>`;
      } else {
        const groupsHtml =
          grouped.length > 0
            ? grouped
                .map(([childName, list]) => {
                  const rowsHtml = list
                    .map((l) => {
                      const { cls, icon } = classifyLesson(l.subject);
                      const timeStr =
                        l.start && l.end
                          ? `${l.start}–${l.end}`
                          : l.start || l.end || "";
                      return `
                        <div class="sch-row ${cls}">
                          ${timeStr ? `<span class="sch-row-time">${esc(timeStr)}</span>` : ""}
                          <span class="sch-row-subj">${icon ? `<span class="sch-ico">${icon}</span>` : ""}${esc(l.subject)}</span>
                          ${l.note ? `<span class="sch-row-note">${esc(l.note)}</span>` : ""}
                        </div>
                      `;
                    })
                    .join("");
                  return `
                    <div class="sch-group">
                      ${showChildPrefix && childName ? `<div class="sch-group-head">${esc(childName)}</div>` : ""}
                      <div class="sch-rows">${rowsHtml}</div>
                    </div>
                  `;
                })
                .join("")
            : `<div class="empty">Ingen lektioner registreret for ${esc(activeLabel)}</div>`;

        expandedHtml = `<div class="schedule-body">${modeToggleHtml}${groupsHtml}</div>`;
      }
    }

    return `
      <div class="schedule-wrap schedule-strip ${isExpanded ? "expanded" : "collapsed"}" data-expanded="${isExpanded ? "true" : "false"}">
        <button type="button" class="schedule-toggle" data-action="toggle-schedule" aria-expanded="${isExpanded ? "true" : "false"}">
          <span class="sch-toggle-text">
            <span class="sch-toggle-head">${SVG_ICONS.calendar}<span>Skema · ${esc(activeLabel)}</span></span>${summaryText ? `<span class="sch-toggle-sep"> · </span><span class="sch-toggle-summary">${esc(summaryText)}</span>` : ""}
          </span>
          <span class="sch-chevron" aria-hidden="true">${isExpanded ? "▴" : "▾"}</span>
        </button>
        ${expandedHtml}
      </div>
    `;
  }

  _renderBirthdaysMeetingsStrip(birthdays, meetings, focus, showChildChip) {
    if (!this._config.show_birthdays_meetings) return "";

    const normBirthdays = (Array.isArray(birthdays) ? birthdays : [])
      .map((b) => {
        const d =
          b.days_until !== undefined && b.days_until !== null
            ? Number(b.days_until)
            : daysBetweenIso(focus.today, b.date);
        return { ...b, _days: d };
      })
      .filter((b) => b._days === null || (b._days >= 0 && b._days <= 35))
      .sort((a, b) => (a._days ?? 999) - (b._days ?? 999));

    const normMeetings = (Array.isArray(meetings) ? meetings : [])
      .map((m) => {
        const d =
          m.days_until !== undefined && m.days_until !== null
            ? Number(m.days_until)
            : daysBetweenIso(focus.today, m.date);
        return { ...m, _days: d };
      })
      .filter((m) => m._days === null || m._days >= 0)
      .sort((a, b) => (a._days ?? 999) - (b._days ?? 999));

    if (normBirthdays.length === 0 && normMeetings.length === 0) return "";

    const headBits = [];
    if (normBirthdays.length > 0) {
      headBits.push(`🎂 ${normBirthdays.length} fødselsdag${normBirthdays.length === 1 ? "" : "e"}`);
    }
    if (normMeetings.length > 0) {
      headBits.push(`🤝 ${normMeetings.length} samtale${normMeetings.length === 1 ? "" : "r"}`);
    }

    const isOpen = this._bmOpen;
    let bodyHtml = "";
    if (isOpen) {
      const meetingRows = normMeetings.map((m) => {
        const dateTxt = fmtShortDate(m.date) || m.date || "";
        const timeTxt = m.start && m.end ? `${m.start}–${m.end}` : m.start || "";
        const daysLabel = formatDaysUntil(m._days);
        return `
          <div class="bm-row is-meeting">
            <span class="bm-ico" aria-hidden="true">🤝</span>
            <div class="bm-main">
              <div class="bm-title">${esc(m.summary || "Skole-hjem-samtale")}${showChildChip && m.child ? ` <span class="chip child">${esc(m.child)}</span>` : ""}</div>
              <div class="bm-sub">${esc([dateTxt, timeTxt, m.location].filter(Boolean).join(" · "))}</div>
            </div>
            ${daysLabel ? `<span class="bm-pill ${m._days <= 1 ? "urgent" : "meeting"}">${esc(daysLabel)}</span>` : ""}
          </div>
        `;
      });

      const bdayRows = normBirthdays.map((b) => {
        const dateTxt = fmtShortDate(b.date) || b.date || "";
        const daysLabel = formatDaysUntil(b._days);
        return `
          <div class="bm-row is-bday">
            <span class="bm-ico" aria-hidden="true">🎂</span>
            <div class="bm-main">
              <div class="bm-title">${esc(b.name)}${showChildChip && b.child ? ` <span class="chip child">${esc(b.child)}</span>` : ""}</div>
              <div class="bm-sub">${esc(dateTxt)}</div>
            </div>
            ${daysLabel ? `<span class="bm-pill ${b._days <= 1 ? "urgent" : ""}">${esc(daysLabel)}</span>` : ""}
          </div>
        `;
      });

      bodyHtml = `<div class="bm-body"><div class="bm-list">${[...meetingRows, ...bdayRows].join("")}</div></div>`;
    }

    const totalBmCount = normBirthdays.length + normMeetings.length;

    return `
      <div class="bm-strip ${isOpen ? "expanded" : "collapsed"}" data-expanded="${isOpen ? "true" : "false"}">
        <button type="button" class="bm-toggle" data-action="toggle-bm" aria-expanded="${isOpen ? "true" : "false"}">
          <span class="bm-toggle-head">${esc(headBits.join(" · "))}</span>
          <span class="bm-toggle-right">
            <span class="bm-count-pill">${totalBmCount}</span>
            <span class="sch-chevron" aria-hidden="true">${isOpen ? "▴" : "▾"}</span>
          </span>
        </button>
        ${bodyHtml}
      </div>
    `;
  }

  _renderWeekplanSection(weekPlans, allChildren, activeFilterName) {
    const planEntries = [];
    const childOrder = allChildren.map((c) => c.name);
    const seen = new Set();

    for (const cName of childOrder) {
      const plan = lookupCaseInsensitive(weekPlans, cName);
      if (plan && (plan.current_html_clean || plan.next_html_clean)) {
        planEntries.push([cName, plan]);
        seen.add(cName.toLowerCase());
      }
    }
    for (const [k, plan] of Object.entries(weekPlans || {})) {
      if (seen.has(k.toLowerCase())) continue;
      if (plan && (plan.current_html_clean || plan.next_html_clean)) {
        planEntries.push([k, plan]);
      }
    }

    const filteredEntries = activeFilterName
      ? planEntries.filter(([name]) => childNamesMatch(name, activeFilterName))
      : planEntries;

    if (filteredEntries.length === 0) {
      return `<div class="empty">Ingen ugeplan fundet for valgte børn endnu.</div>`;
    }

    let selectedEntry = filteredEntries[0];
    if (this._weekplanChild) {
      const found = filteredEntries.find(
        ([name]) => name.toLowerCase() === this._weekplanChild.toLowerCase(),
      );
      if (found) selectedEntry = found;
    }

    const [childName, plan] = selectedEntry;
    const period = this._weekplanPeriod === "next" ? "next" : "current";
    const curLabel = plan.current_week_label ? `Denne uge (${plan.current_week_label})` : "Denne uge";
    const nxtLabel = plan.next_week_label ? `Næste uge (${plan.next_week_label})` : "Næste uge";
    const rawBody =
      period === "next" ? plan.next_html_clean : plan.current_html_clean;

    const childSelectorHtml =
      filteredEntries.length > 1
        ? `
          <div class="wp-child-pills">
            ${filteredEntries
              .map(
                ([name]) =>
                  `<button type="button" class="filter-pill ${name.toLowerCase() === childName.toLowerCase() ? "active" : ""}" data-action="weekplan-child" data-child="${esc(name)}">${esc(name)}</button>`,
              )
              .join("")}
          </div>
        `
        : "";

    const highlightBanner = this._highlightQuote
      ? `
        <div class="wp-hl-banner">
          <span>🔎 Fremhævet kilde i ugeplanen</span>
          <button type="button" class="mini-switch" data-action="clear-wp-highlight">Ryd</button>
        </div>
      `
      : "";

    const bodyContent = rawBody
      ? `<div class="wp-letter">${renderWeekplanLines(rawBody, this._highlightQuote)}</div>`
      : `<div class="empty">Ingen ugeplan udgivet for ${esc(period === "next" ? nxtLabel : curLabel)}.</div>`;

    return `
      <div class="weekplan-wrap">
        <div class="wp-controls">
          <div class="seg-toggle" role="tablist" aria-label="Vælg uge">
            <button type="button" class="seg-btn ${period === "current" ? "active" : ""}" role="tab" aria-selected="${period === "current" ? "true" : "false"}" tabindex="${period === "current" ? "0" : "-1"}" data-action="weekplan-period" data-period="current">${esc(curLabel)}</button>
            <button type="button" class="seg-btn ${period === "next" ? "active" : ""}" role="tab" aria-selected="${period === "next" ? "true" : "false"}" tabindex="${period === "next" ? "0" : "-1"}" data-action="weekplan-period" data-period="next">${esc(nxtLabel)}</button>
          </div>
          ${childSelectorHtml}
        </div>
        ${highlightBanner}
        ${bodyContent}
      </div>
    `;
  }

  _renderItem(item, showChildChip, opts = {}) {
    const kind = resolveCompletionKind(item);
    const ico = resolveItemIcon(item, kind);
    const { title: displayTitle, sourceLabel } = parseItemTitleAndSource(item);
    const typeCls = esc(item.type || "husk");
    const isExp = this._expanded.has(item.id);
    const allKids = this._lastChildrenOrder || [];
    const childColor = item.child ? childDotVar(item.child, allKids) : "var(--child-1)";
    const dateBadge = item.deadline
      ? `Frist ${fmtShortDate(item.deadline)}`
      : !opts.hideDateChip
        ? fmtShortDate(item.date)
        : "";
    const chips = [];

    if (dateBadge) {
      const deadlineCls = item.deadline ? "deadline" : "date";
      chips.push(`<span class="chip ${deadlineCls}">${esc(dateBadge)}</span>`);
    }
    if (item.time_place) {
      chips.push(`<span class="chip">${esc(item.time_place)}</span>`);
    }
    if (item.mobilepay_box) {
      const copied = this._copiedBox === item.mobilepay_box;
      const amt = item.amount_dkk ? ` · ${item.amount_dkk} kr.` : "";
      const label = copied
        ? "Kopieret ✓"
        : `💳 MobilePay ${item.mobilepay_box}${amt}`;
      chips.push(
        `<button type="button" class="chip pay copy-btn ${copied ? "copied" : ""}" data-action="copy-mp" data-box="${esc(item.mobilepay_box)}" title="Kopiér MobilePay Box">${esc(label)}</button>`,
      );
    } else if (item.amount_dkk) {
      chips.push(`<span class="chip pay">${esc(item.amount_dkk)} kr.</span>`);
    }
    if (item.rsvp_phone || item.sms_rsvp_href) {
      const href = safeSmsHref(item.sms_rsvp_href, item.rsvp_phone);
      if (href) {
        const labelPhone =
          item.rsvp_phone || href.replace(/^sms:/i, "").split(/[?&]/)[0];
        chips.push(
          `<a class="chip link" href="${esc(href)}">💬 SMS ${esc(labelPhone)}</a>`,
        );
      }
    }
    if (sourceLabel) {
      chips.push(`<span class="chip source">${esc(sourceLabel)}</span>`);
    }

    const childBadgeHtml =
      showChildChip && item.child
        ? `<span class="child-pill-tag"><span class="child-dot" style="background:${childColor}"></span><span>${esc(item.child)}</span></span>`
        : "";

    const actionControl =
      kind === "set"
        ? `<button type="button" class="set-pill ${item.completed ? "acked" : ""}" data-action="toggle" data-id="${esc(item.id)}" aria-label="Markér som set" aria-pressed="${item.completed ? "true" : "false"}">${SVG_ICONS.eye}<span>Set ✓</span></button>`
        : `<button type="button" class="check action-pill ${kind === "udfoert" ? "task-check" : "pack-check"} ${item.completed ? "checked" : ""}" data-action="toggle" data-id="${esc(item.id)}" aria-label="${kind === "udfoert" ? "Markér udført" : "Markér pakket"}" aria-pressed="${item.completed ? "true" : "false"}">${SVG_ICONS.check}<span>${kind === "udfoert" ? "Udført" : "Pakket"}</span></button>`;

    const quoteControl = item.id
      ? `<button type="button" class="quote-btn ${isExp ? "active" : ""}" data-action="quote" data-id="${esc(item.id)}" title="${item.quote ? "Vis kilde og handlinger" : "Handlinger"}" aria-expanded="${isExp ? "true" : "false"}">${isExp ? SVG_ICONS.chevronDown : SVG_ICONS.chevronRight}</button>`
      : "";

    const canTapToSource =
      this._showWeekplanEffective &&
      this._config.layout !== "compact" &&
      isWeekplanSourceItem(item);

    const expandedPanel = isExp
      ? `
        <div class="quote-panel">
          ${item.quote ? `<div class="quote">"${esc(item.quote)}"</div>` : ""}
          <div class="quote-actions">
            ${
              canTapToSource
                ? `<button type="button" class="quote-action-btn primary" data-action="open-in-weekplan" data-id="${esc(item.id)}">Åbn i ugeplan →</button>`
                : ""
            }
            <button type="button" class="quote-action-btn muted" data-action="dismiss-item" data-id="${esc(item.id)}">Skjul punkt</button>
          </div>
          <a class="feedback-link quote-feedback-link" href="${FEEDBACK_ISSUES_URL}" target="_blank" rel="noopener noreferrer">Mangler noget eller forkert dato? Send anonymiseret feedback ↗</a>
        </div>
      `
      : "";

    return `
      <div class="row type-${typeCls} kind-${kind} ${item.completed ? "done" : ""}" data-id="${esc(item.id)}">
        <div class="body">
          <div class="title-line">
            ${childBadgeHtml}
            <span class="ico">${ico}</span>
            <span class="title">${esc(displayTitle)}</span>
          </div>
          ${chips.length > 0 ? `<div class="chips">${chips.join("")}</div>` : ""}
          ${expandedPanel}
        </div>
        <div class="row-actions">${quoteControl}${actionControl}</div>
      </div>
    `;
  }

  _renderDayGroupedTimeline(items, showChildChip, isUnconfigured = false) {
    if (!items || items.length === 0) {
      if (isUnconfigured) {
        return `<div class="empty">Ingen data modtaget endnu.</div>`;
      }
      return `<div class="empty">Alt er roligt — ingen kommende punkter lige nu ✓</div>`;
    }

    const sorted = items.slice().sort((a, b) => {
      const da = a.date || a.deadline || "9999-12-31";
      const db = b.date || b.deadline || "9999-12-31";
      const dCmp = da.localeCompare(db);
      if (dCmp !== 0) return dCmp;
      return (TYPE_ORDER[a.type] ?? 9) - (TYPE_ORDER[b.type] ?? 9);
    });

    const buckets = new Map();
    for (const item of sorted) {
      const key = (item.date || item.deadline || "").slice(0, 10) || "no-date";
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(item);
    }

    const groupsHtml = [...buckets.entries()]
      .map(([key, bucketItems]) => {
        const label =
          key === "no-date"
            ? "Uden fast dato"
            : formatFullDayLabel(key) || key;
        const rowsHtml = bucketItems
          .map((item) =>
            this._renderItem(item, showChildChip, {
              hideDateChip: key !== "no-date",
            }),
          )
          .join("");
        return `
          <div class="day-group" data-day="${esc(key)}">
            <div class="day-bar">
              <span class="day-bar-label">📅 ${esc(label)}</span>
              <span class="day-bar-count">${bucketItems.length}</span>
            </div>
            <div class="day-group-list">${rowsHtml}</div>
          </div>
        `;
      })
      .join("");

    return `<div class="timeline-groups">${groupsHtml}</div>`;
  }

  _renderPostsSection(posts, showChildChip, postsEnabled = true, isUnconfigured = false) {
    if (isUnconfigured && posts.length === 0) {
      return `
        <div class="posts-wrap">
          <div class="empty">Ingen data modtaget endnu.</div>
        </div>
      `;
    }
    if (postsEnabled === false && posts.length === 0) {
      return `
        <div class="posts-wrap">
          <div class="empty posts-disabled-hint">
            <div>Opslag og beskeder er slået fra som standard.</div>
            <div class="empty-sub">En administrator kan slå dem til under <strong>Indstillinger → Enheder og tjenester → Aula Smart (Local) → Konfigurer</strong>.</div>
          </div>
        </div>
      `;
    }

    const relevant = posts.filter((p) => p.relevant);
    const infoOnly = posts.filter((p) => !p.relevant);
    const visible = this._showInfoPosts ? [...relevant, ...infoOnly] : relevant;

    const cards = visible
      .map((p) => {
        const kindLabel = p.kind === "message" ? "Besked" : "Opslag";
        const dateTxt = fmtShortDate(p.publishedAt);
        const badge = p.relevant
          ? p.actionCount > 0
            ? `<span class="post-badge rel">${esc(p.actionCount)} handling${p.actionCount > 1 ? "er" : ""}</span>`
            : `<span class="post-badge rel">Relevant</span>`
          : `<span class="post-badge info">Ren info</span>`;
        return `
          <div class="post-card ${p.relevant ? "relevant" : "info-only"}">
            <div class="post-head">
              <span class="post-title">${esc(p.title)}</span>
              ${badge}
            </div>
            ${p.summary ? `<div class="post-summary">${esc(p.summary)}</div>` : ""}
            <div class="post-meta">
              <span>${esc(kindLabel)}</span>
              ${showChildChip && p.child ? `<span>· ${esc(p.child)}</span>` : ""}
              ${dateTxt ? `<span>· ${esc(dateTxt)}</span>` : ""}
            </div>
          </div>
        `;
      })
      .join("");

    const toggleBtn =
      infoOnly.length > 0
        ? `<button type="button" class="info-toggle" data-action="toggle-info-posts">${
            this._showInfoPosts
              ? `Skjul ren info (${infoOnly.length})`
              : `Vis ren info (${infoOnly.length})`
          }</button>`
        : "";

    return `
      <div class="posts-wrap">
        ${
          visible.length > 0
            ? `<div class="post-list">${cards}</div>`
            : `<div class="empty">Stille indbakke — ingen handlingskrævende opslag ✓</div>`
        }
        ${toggleBtn}
      </div>
    `;
  }

  _renderDismissedFooter(dismissedItems) {
    if (!Array.isArray(dismissedItems) || dismissedItems.length === 0) return "";
    const rows = this._showDismissed
      ? `
        <div class="dismissed-list">
          ${dismissedItems
            .map(
              (item) => `
                <div class="dismissed-row">
                  <div class="dismissed-info">
                    ${item.child ? `<span class="chip child">${esc(item.child)}</span>` : ""}
                    <span class="dismissed-title">${esc(item.title || item.id)}</span>
                  </div>
                  <button type="button" class="mini-switch restore-btn" data-action="restore-item" data-id="${esc(item.id)}">Gendan</button>
                </div>
              `,
            )
            .join("")}
        </div>
      `
      : "";

    return `
      <div class="dismissed-footer">
        <button type="button" class="dismissed-toggle" data-action="toggle-dismissed" aria-expanded="${this._showDismissed ? "true" : "false"}">
          Skjulte punkter (${dismissedItems.length}) ${this._showDismissed ? "▴" : "▾"}
        </button>
        ${rows}
      </div>
    `;
  }

  _renderSlipScannerModal(allChildren, isDaycareOnly = false) {
    if (!this._config.show_slip_scanner || !this._scannerOpen) return "";
    const selectedScannerChild = this._effectiveScannerChild(allChildren);
    const childOptions = [
      `<option value="" ${!selectedScannerChild ? "selected" : ""}>Alle / auto-opdag</option>`,
      ...allChildren.map(
        (c) =>
          `<option value="${esc(c.name)}" ${childNamesMatch(selectedScannerChild, c.name) ? "selected" : ""}>${esc(c.name)}</option>`,
      ),
    ].join("");
    const modalHeading = isDaycareOnly
      ? "📷 Scan seddel"
      : "📷 Scan / Upload skoleseddel & PDF";
    const modalAria = isDaycareOnly
      ? "Scan seddel"
      : "Scan eller upload skoleseddel";

    let contentHtml = "";
    if (this._scannerStep === "parsing") {
      contentHtml = `
        <div class="scanner-loading">
          <div class="scanner-spinner" aria-hidden="true">⏳</div>
          <div class="scanner-loading-title">Analyserer lokalt (OCR + lokal parser)...</div>
          <div class="scanner-loading-sub">${esc(this._scannerFileName)} · Ingen data sendes til skyen.</div>
        </div>
      `;
    } else if (this._scannerStep === "saving") {
      contentHtml = `
        <div class="scanner-loading">
          <div class="scanner-spinner" aria-hidden="true">💾</div>
          <div class="scanner-loading-title">Gemmer til overblik...</div>
        </div>
      `;
    } else if (this._scannerStep === "review") {
      const draftCards = this._scannerDrafts
        .map((d, idx) => {
          const typeOpts = SLIP_TYPE_OPTIONS.map(
            (opt) =>
              `<option value="${opt.value}" ${d.type === opt.value ? "selected" : ""}>${esc(opt.label)}</option>`,
          ).join("");
          const cOpts = [
            `<option value="">Barn (valgfri)</option>`,
            ...allChildren.map(
              (c) =>
                `<option value="${esc(c.name)}" ${childNamesMatch(d.child, c.name) ? "selected" : ""}>${esc(c.name)}</option>`,
            ),
          ].join("");
          const metaChips = [];
          const mpBox = d.mobilepay_box || d.mobilePayBox;
          const amtDkk = d.amount_dkk ?? d.amountDkk;
          const rsvpPh = d.rsvp_phone || d.rsvpPhone;
          if (mpBox) {
            metaChips.push(
              `<span class="chip pay">💳 MobilePay ${esc(mpBox)}${amtDkk ? ` · ${esc(amtDkk)} kr.` : ""}</span>`,
            );
          } else if (amtDkk) {
            metaChips.push(`<span class="chip pay">${esc(amtDkk)} kr.</span>`);
          }
          if (rsvpPh) {
            metaChips.push(`<span class="chip link">💬 SMS ${esc(rsvpPh)}</span>`);
          }
          return `
            <div class="draft-card ${d.include ? "" : "excluded"}">
              <div class="draft-top">
                <label class="draft-check-label">
                  <input type="checkbox" data-action="draft-toggle" data-idx="${idx}" ${d.include ? "checked" : ""} />
                  <span>Medtag punkt</span>
                </label>
                <span class="draft-num">#${idx + 1}</span>
              </div>
              <input type="text" class="draft-input" data-action="draft-field" data-field="title" data-idx="${idx}" aria-label="Titel for punkt ${idx + 1}" value="${esc(d.title)}" placeholder="Titel f.eks. Husk regntøj til skovtur" />
              <div class="draft-grid">
                <input type="date" class="draft-input" data-action="draft-field" data-field="date" data-idx="${idx}" aria-label="Dato for punkt ${idx + 1}" value="${esc(d.date)}" />
                <select class="draft-input" data-action="draft-field" data-field="type" data-idx="${idx}" aria-label="Type for punkt ${idx + 1}">${typeOpts}</select>
                <select class="draft-input" data-action="draft-field" data-field="child" data-idx="${idx}" aria-label="Barn for punkt ${idx + 1}">${cOpts}</select>
              </div>
              ${d.deadline !== undefined ? `<label>Frist <input type="date" class="draft-input" data-action="draft-field" data-field="deadline" data-idx="${idx}" aria-label="Frist for punkt ${idx + 1}" value="${esc(d.deadline)}" /></label>` : ""}
              ${metaChips.length > 0 ? `<div class="chips">${metaChips.join("")}</div>` : ""}
              ${d.quote ? `<div class="draft-quote">"${esc(d.quote)}"</div>` : ""}
            </div>
          `;
        })
        .join("");

      const selectedCount = this._scannerDrafts.filter((d) => d.include).length;
      contentHtml = `
        <div class="scanner-review">
          <div class="scanner-meta">
            <span>📄 ${esc(this._scannerFileName)}</span>
            ${this._scannerSummary ? `<span class="pill">${esc(this._scannerSummary)}</span>` : ""}
          </div>
          ${this._scannerWarning ? `<div class="scanner-warn" role="alert">⚠️ ${esc(this._scannerWarning)}</div>` : ""}
          ${this._scannerError ? `<div class="scanner-err">${esc(this._scannerError)}</div>` : ""}
          <div class="draft-list">${draftCards}</div>
          <div class="scanner-actions">
            <button type="button" class="scanner-btn secondary" data-action="scanner-add-row">+ Tilføj punkt</button>
            <button type="button" class="scanner-btn secondary" data-action="scanner-reset">Tilbage</button>
            <button type="button" class="scanner-btn primary" data-action="save-draft">Gem til overblik (${selectedCount})</button>
          </div>
        </div>
      `;
    } else if (this._scannerStep === "error") {
      contentHtml = `
        <div class="scanner-error-box">
          <div class="scanner-err">${esc(this._scannerError || "Der opstod en fejl.")}</div>
          <div class="scanner-actions">
            <button type="button" class="scanner-btn secondary" data-action="scanner-reset">Prøv igen</button>
          </div>
        </div>
      `;
    } else {
      contentHtml = `
        <div class="scanner-pick">
          <p class="scanner-desc">Tag et foto af en papirseddel eller vælg en PDF. Tekst udtrækkes og gennemgås 100% lokalt før noget gemmes.</p>
          <div class="scanner-field">
            <label class="scanner-label" for="aula-scanner-child">Barn (valgfri)</label>
            <select id="aula-scanner-child" class="draft-input" data-action="scanner-child">${childOptions}</select>
          </div>
          <label class="upload-dropzone">
            <input type="file" accept="image/*,application/pdf" data-action="scanner-file" />
            <span class="upload-ico" aria-hidden="true">📷</span>
            <span class="upload-cta">Vælg foto eller PDF</span>
            <span class="upload-hint">JPG, PNG eller PDF · maks 10 MB</span>
          </label>
          ${
            this._config.demo_children > 0
              ? `<button type="button" class="scanner-btn secondary full-w" data-action="scanner-demo-sample">✨ Prøv med demo-seddel</button>`
              : ""
          }
        </div>
      `;
    }

    return `
      <div class="scanner-modal" data-scanner-modal="true" role="dialog" aria-modal="true" aria-label="${esc(modalAria)}" tabindex="-1">
        <div class="scanner-head">
          <span class="scanner-title">${esc(modalHeading)}</span>
          <button type="button" class="icon-btn" data-action="close-scanner" aria-label="Luk scanner">✕</button>
        </div>
        ${contentHtml}
      </div>
    `;
  }

  _renderHeroFocusCard(activeItemsRaw, activeItemsDisplay, focus, lessons, showChildChip, isUnconfigured = false, isDaycareOnly = false) {
    const activeLabel = focus.activeLabel;
    const isFuture = Boolean(focus.activeDay && focus.activeDay > focus.today);
    const isTom = Boolean(focus.activeDay && focus.activeDay === focus.tomorrow);
    const modeIcon = isFuture ? SVG_ICONS.moon : SVG_ICONS.sun;
    const phaseText = isUnconfigured
      ? "Afventer synkronisering"
      : focus.isWeekendRollover
        ? isDaycareOnly
          ? `Forbered næste dag · ${activeLabel}`
          : `Forbered næste skoledag · ${activeLabel}`
        : isTom
          ? isDaycareOnly
            ? "Forbered næste dag"
            : "Forbered i morgen"
          : isFuture
            ? `Forbered · ${activeLabel}`
            : isDaycareOnly
              ? "I dag i dagtilbud"
              : "I dag i skolen";

    const pendingCount = activeItemsRaw.filter((i) => !i.completed).length;
    const suffix = !isFuture
      ? "i dag"
      : isTom
        ? "i morgen"
        : isDaycareOnly
          ? "til næste dag"
          : "til næste skoledag";
    const headline =
      isUnconfigured && activeItemsRaw.length === 0
        ? "Ingen data endnu"
        : pendingCount > 0
          ? `${pendingCount} ${pendingCount === 1 ? "vigtig" : "vigtige"} ${suffix}`
          : activeItemsRaw.length > 0
            ? `Alt er pakket ${suffix}`
            : focus.isWeekendRollover
              ? `Weekend-ro til ${activeLabel}`
              : `Alt er roligt ${suffix}`;

    const specialHighlights = [];
    const seenSubj = new Set();
    const pushLesson = (childName, l) => {
      if (!l || !l.subject) return;
      const { cls } = classifyLesson(l.subject);
      if (!cls) return;
      const cName = String(childName || l.child || "");
      const key = `${cName.toLowerCase()}|${String(l.subject).toLowerCase()}`;
      if (seenSubj.has(key)) return;
      seenSubj.add(key);
      specialHighlights.push({
        child: cName,
        subject: l.subject,
        time: l.start || "",
      });
    };
    if (Array.isArray(lessons)) {
      for (const l of lessons) pushLesson(l?.child, l);
    } else if (lessons && typeof lessons === "object") {
      for (const [childName, list] of Object.entries(lessons)) {
        if (!Array.isArray(list)) continue;
        for (const l of list) pushLesson(childName, l);
      }
    }

    const highlightsHtml =
      specialHighlights.length > 0
        ? `
          <div class="hero-highlights">
            <div class="hero-hl-label">${SVG_ICONS.sparkles}<span>${isDaycareOnly ? "I dagtilbud" : "På skolen"} · ${esc(activeLabel)}</span></div>
            <div class="hero-hl-pills">
              ${specialHighlights
                .slice(0, 4)
                .map(
                  (h) => `
                    <button type="button" class="hero-hl-chip" data-action="open-schedule">
                      ${showChildChip && h.child ? `<span class="hl-child">${esc(h.child)}:</span> ` : ""}${esc(h.subject)}${h.time ? ` <span class="hl-time">${esc(h.time)}</span>` : ""} ${SVG_ICONS.chevronRight}
                    </button>
                  `,
                )
                .join("")}
            </div>
          </div>
        `
        : "";

    const rowsHtml =
      activeItemsDisplay.length > 0
        ? `<div class="list hero-list">${activeItemsDisplay
            .map((i) => this._renderItem(i, showChildChip, { hideDateChip: true }))
            .join("")}</div>`
        : isUnconfigured
          ? ""
          : `<div class="empty hero-empty">${
              focus.isWeekendRollover
                ? `Weekend-ro - intet at pakke til ${esc(activeLabel)} endnu`
                : `Alt er roligt til ${esc(activeLabel)} ✓`
            }</div>`;

    const packProgressHtml =
      isUnconfigured && activeItemsRaw.length === 0
        ? ""
        : this._renderPackProgress(
            activeItemsRaw,
            activeLabel,
            focus.isWeekendRollover,
            isDaycareOnly,
          );

    return `
      <section class="hero-card">
        <div class="hero-phase">${modeIcon}<span>${esc(phaseText)}</span></div>
        <h3 class="hero-headline">${esc(headline)}</h3>
        ${packProgressHtml}
        ${rowsHtml}
        ${highlightsHtml}
      </section>
    `;
  }

  _renderUgensRadarCard(allHusk, allTasks, focus, showChildChip) {
    if (!this._config.show_husk && !this._config.show_parent_tasks) return "";
    const activeDay = focus.activeDay || focus.today;
    const futureHusk = (allHusk || []).filter((i) => {
      const d = (i.date || "").slice(0, 10);
      return d && d > activeDay;
    });
    const futureTasks = (allTasks || []).filter((t) => {
      if (t.completed) return false;
      const d = (t.deadline || t.date || "").slice(0, 10);
      return !d || d > activeDay;
    });

    const combined = [];
    const seen = new Set();
    for (const item of [...futureTasks, ...futureHusk]) {
      if (item?.id && !seen.has(item.id)) {
        seen.add(item.id);
        combined.push(item);
      }
    }
    if (combined.length === 0) return "";

    const packCount = futureHusk.filter((i) => !i.completed && resolveCompletionKind(i) === "pakket").length;
    const otherCount = combined.length - packCount;
    const summaryLabel =
      otherCount > 0 && packCount > 0
        ? `${otherCount} på vej · +${packCount} pak`
        : otherCount > 0
          ? `${otherCount} på vej`
          : `+${packCount} pak`;
    const isOpen = this._radarOpen;

    return `
      <section class="radar-card ${isOpen ? "expanded" : "collapsed"}">
        <button type="button" class="radar-card-toggle" data-action="toggle-radar" aria-expanded="${isOpen ? "true" : "false"}">
          <span class="radar-card-title">${SVG_ICONS.calendar}<span>Ugens radar</span></span>
          <span class="radar-card-pill"><span>${esc(summaryLabel)}</span>${isOpen ? SVG_ICONS.chevronUp : SVG_ICONS.chevronDown}</span>
        </button>
        ${
          isOpen
            ? `<div class="radar-card-body">${this._renderDayGroupedTimeline(combined, showChildChip)}</div>`
            : ""
        }
      </section>
    `;
  }

  _renderBottomQuickBar(dismissedFooterHtml, isCompact) {
    if (isCompact) return "";
    const scanCta = this._config.show_slip_scanner
      ? `<button type="button" class="scan-cta-btn ${this._scannerOpen ? "active" : ""}" data-action="open-scanner">${SVG_ICONS.camera}<span>Scan seddel</span></button>`
      : "";
    const ctaRow =
      dismissedFooterHtml || scanCta
        ? `
          <div class="bottom-cta-row">
            <div class="bottom-cta-left">${dismissedFooterHtml}</div>
            ${scanCta}
          </div>
        `
        : "";
    const feedbackFooter = `
      <div class="card-footer-feedback">
        <a class="feedback-link" href="${FEEDBACK_ISSUES_URL}" target="_blank" rel="noopener noreferrer">Mangler noget (fx Meebook/ugeplan)? Giv feedback ↗</a>
      </div>
    `;
    return `${ctaRow}${feedbackFooter}`;
  }

  _renderToast() {
    if (!this._toast) return "";
    return `
      <div class="toast-bar tone-${esc(this._toast.tone || "default")}" role="status" aria-live="polite">
        <span class="toast-text">${esc(this._toast.text)}</span>
        ${
          this._toast.undoId
            ? `<button type="button" class="toast-undo" data-action="undo-dismiss" data-id="${esc(this._toast.undoId)}">Fortryd</button>`
            : ""
        }
      </div>
    `;
  }

  _styles() {
    return `
      <style>
        :host { display: block; container-type: inline-size; }
        ha-card { display: block; height: auto; overflow: hidden; box-sizing: border-box; }
        .card-root {
          --font-display: "Lora", "Iowan Old Style", "Palatino Linotype", Georgia, serif;
          --font-body: "DM Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;

          /* Papir & Ler — Warm Light Default */
          --canvas: #F8F5EE;
          --card-bg: #FFFEFB;
          --surface: #F0EAE0;
          --line: #E6DFD3;
          --txt: #211D1A;
          --muted: #6E655D;
          --subtle: #70675E;

          --brand: #2C2621;
          --brand-ink: #FFFEFB;
          --brand-tint: #EFE9DF;
          --brand-border: #DDD4C6;

          --accent: #2E5E4E;
          --accent-fg: #21483B;
          --accent-soft: #E8F1ED;
          --accent-border: #CDE0D8;
          --accent-text: #FFFFFF;

          --ok: #2E5E4E;
          --ok-fg: #21483B;
          --ok-soft: #E8F1ED;
          --ok-border: #CDE0D8;

          --clay: #A64B22;
          --clay-fg: #954520;
          --clay-soft: #FCF0E9;
          --clay-border: #EDD2C2;

          --warn: #966520;
          --warn-fg: #754D15;
          --warn-soft: #FAF2E4;
          --warn-border: #E8D6B5;

          --indigo: #4E677A;
          --indigo-fg: #394E5E;
          --indigo-soft: rgba(78, 103, 122, 0.12);

          --child-1: #2E5E4E;
          --child-2: #BC5D30;
          --child-3: #966520;
          --child-4: #4E677A;

          --hero-bg: linear-gradient(180deg, #F5F0E6 0%, #FFFEFB 100%);
          --hero-border: #E3DACB;
          --hero-chip-bg: rgba(255, 254, 251, 0.88);
          --hero-chip-border: #E3DACB;
          --card-shadow: 0 2px 8px rgba(33, 29, 26, 0.04);
          --fab-shadow: 0 8px 20px -6px rgba(44, 38, 33, 0.28);

          font-family: var(--font-body);
          background: var(--canvas);
          border: 1px solid var(--line);
          border-radius: 22px;
          padding: 16px;
          color: var(--txt);
          height: auto;
          overflow: clip;
          position: relative;
          box-sizing: border-box;
        }

        /* Papir & Ler — Warm Espresso Dark Mode */
        .card-root[data-mode="dark"] {
          color-scheme: dark;
          --canvas: #141210;
          --card-bg: #1E1B18;
          --surface: #26221E;
          --line: #2E2924;
          --txt: #F4EFE7;
          --muted: #A3998E;
          --subtle: #93897F;

          --brand: #E4DACB;
          --brand-ink: #181512;
          --brand-tint: rgba(228, 218, 203, 0.12);
          --brand-border: rgba(228, 218, 203, 0.22);

          --accent: #3A7562;
          --accent-fg: #A2D3C2;
          --accent-soft: rgba(120, 184, 162, 0.16);
          --accent-border: rgba(120, 184, 162, 0.28);
          --accent-text: #F4FAF7;

          --ok: #78B8A2;
          --ok-fg: #A2D3C2;
          --ok-soft: rgba(120, 184, 162, 0.16);
          --ok-border: rgba(120, 184, 162, 0.28);

          --clay: #E5926A;
          --clay-fg: #F0B496;
          --clay-soft: rgba(229, 146, 106, 0.15);
          --clay-border: rgba(229, 146, 106, 0.28);

          --warn: #DDB168;
          --warn-fg: #ECCB91;
          --warn-soft: rgba(221, 177, 104, 0.15);
          --warn-border: rgba(221, 177, 104, 0.28);

          --indigo: #8FB0C7;
          --indigo-fg: #B3CBE0;
          --indigo-soft: rgba(143, 176, 199, 0.15);

          --child-1: #78B8A2;
          --child-2: #E5926A;
          --child-3: #DDB168;
          --child-4: #8FB0C7;

          --hero-bg: linear-gradient(160deg, #231F1B 0%, #1C1916 100%);
          --hero-border: #322C26;
          --hero-chip-bg: rgba(255, 248, 238, 0.05);
          --hero-chip-border: rgba(228, 218, 203, 0.14);
          --card-shadow: 0 4px 16px rgba(0, 0, 0, 0.24);
          --fab-shadow: 0 10px 24px -6px rgba(0, 0, 0, 0.52);
        }

        @media (prefers-color-scheme: dark) {
          .card-root[data-mode="auto"] {
            color-scheme: dark;
            --canvas: #141210;
            --card-bg: #1E1B18;
            --surface: #26221E;
            --line: #2E2924;
            --txt: #F4EFE7;
            --muted: #A3998E;
            --subtle: #93897F;
            --brand: #E4DACB;
            --brand-ink: #181512;
            --brand-tint: rgba(228, 218, 203, 0.12);
            --brand-border: rgba(228, 218, 203, 0.22);
            --accent: #3A7562;
            --accent-fg: #A2D3C2;
            --accent-soft: rgba(120, 184, 162, 0.16);
            --accent-border: rgba(120, 184, 162, 0.28);
            --accent-text: #F4FAF7;
            --ok: #78B8A2;
            --ok-fg: #A2D3C2;
            --ok-soft: rgba(120, 184, 162, 0.16);
            --ok-border: rgba(120, 184, 162, 0.28);
            --clay: #E5926A;
            --clay-fg: #F0B496;
            --clay-soft: rgba(229, 146, 106, 0.15);
            --clay-border: rgba(229, 146, 106, 0.28);
            --warn: #DDB168;
            --warn-fg: #ECCB91;
            --warn-soft: rgba(221, 177, 104, 0.15);
            --warn-border: rgba(221, 177, 104, 0.28);
            --indigo: #8FB0C7;
            --indigo-fg: #B3CBE0;
            --indigo-soft: rgba(143, 176, 199, 0.15);
            --child-1: #78B8A2;
            --child-2: #E5926A;
            --child-3: #DDB168;
            --child-4: #8FB0C7;
            --hero-bg: linear-gradient(160deg, #231F1B 0%, #1C1916 100%);
            --hero-border: #322C26;
            --hero-chip-bg: rgba(255, 248, 238, 0.05);
            --hero-chip-border: rgba(228, 218, 203, 0.14);
            --card-shadow: 0 4px 16px rgba(0, 0, 0, 0.24);
            --fab-shadow: 0 10px 24px -6px rgba(0, 0, 0, 0.52);
          }
        }

        .card-root[data-theme="nordic_pine"] {
          --accent: #2E5E4E;
          --accent-fg: color-mix(in srgb, #3A7562 72%, var(--txt));
          --accent-soft: rgba(58, 117, 98, 0.16);
          --accent-border: rgba(58, 117, 98, 0.34);
          --accent-text: #F4FAF7;
        }
        .card-root[data-theme="ocean_slate"] {
          --accent: #395D7A;
          --accent-fg: color-mix(in srgb, #6B9AC2 72%, var(--txt));
          --accent-soft: rgba(57, 93, 122, 0.16);
          --accent-border: rgba(107, 154, 194, 0.34);
          --accent-text: #F5F9FC;
        }
        .card-root[data-theme="warm_clay"] {
          --accent: #A64B22;
          --accent-fg: color-mix(in srgb, #E5926A 74%, var(--txt));
          --accent-soft: rgba(229, 146, 106, 0.16);
          --accent-border: rgba(229, 146, 106, 0.34);
          --accent-text: #FFF8F4;
        }

        .svg-ico { width: 16px; height: 16px; flex-shrink: 0; display: inline-block; }
        .child-dot { width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; display: inline-block; }

        /* Accessible Keyboard Focus Ring */
        button:focus-visible,
        a:focus-visible,
        [role="button"]:focus-visible,
        input:focus-visible,
        select:focus-visible {
          outline: 2px solid var(--accent);
          outline-offset: 2px;
        }

        /* Degraded / Onboarding Status Banner */
        .status-banner {
          display: flex; align-items: center; gap: 9px; margin-bottom: 10px;
          padding: 9px 12px; border-radius: 14px; font-size: 0.79rem; font-weight: 550;
          line-height: 1.38; border: 1px solid var(--warn-border);
          background: var(--warn-soft); color: var(--warn-fg);
        }
        .status-banner.tone-degraded {
          border-color: var(--clay-border); background: var(--clay-soft); color: var(--clay-fg);
        }
        .status-banner-dot {
          width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; background: var(--warn);
        }
        .status-banner.tone-degraded .status-banner-dot { background: var(--clay); }
        .status-banner-text { flex: 1; min-width: 0; }

        /* Top Header - Papir & Ler Rhythm */
        .circ-head { margin-bottom: 12px; }
        .circ-head.compact { margin-bottom: 9px; }
        .head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
        .head-left { display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1 1 auto; }
        .brand-mark {
          width: 38px; height: 38px; border-radius: 12px; flex-shrink: 0;
          background: var(--brand); color: var(--brand-ink);
          display: inline-flex; align-items: center; justify-content: center;
          box-shadow: var(--card-shadow);
        }
        .brand-mark .svg-ico { width: 20px; height: 20px; }
        .brand-mark.compact { width: 32px; height: 32px; border-radius: 10px; }
        .brand-mark.compact .svg-ico { width: 17px; height: 17px; }
        .head-title-col { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .head-title-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 0; }
        .head h2 {
          margin: 0; font-family: var(--font-display); font-size: 1.24rem; font-weight: 600;
          letter-spacing: -0.015em; color: var(--txt); line-height: 1.15;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }
        .sync-clock {
          display: inline-flex; align-items: center; gap: 4px;
          font-size: 0.74rem; font-weight: 500; color: var(--muted); font-variant-numeric: tabular-nums;
        }
        .live-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); display: inline-block; }
        .circ-kicker-row {
          display: flex; align-items: center; flex-wrap: nowrap; gap: 5px;
          font-size: 0.69rem; color: var(--muted); white-space: nowrap; overflow: hidden;
          text-overflow: ellipsis;
        }
        @container (max-width: 400px) {
          .icon-btn, .refresh-btn { width: 32px; height: 32px; border-radius: 10px; }
          .brand-mark { width: 34px; height: 34px; border-radius: 10px; }
          .head h2 { font-size: 1.14rem; }
        }
        .circ-greet { font-weight: 550; color: var(--muted); }
        .circ-greet.is-weekend {
          background: var(--warn-soft); color: var(--warn-fg); border: 1px solid var(--warn-border);
          padding: 1px 8px; border-radius: 999px; font-weight: 600;
        }
        .circ-meta { font-variant-numeric: tabular-nums; }
        .head-right { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
        .pill {
          display: inline-flex; align-items: center; gap: 5px;
          font-size: 0.72rem; font-weight: 550; color: var(--muted);
          background: var(--card-bg); border: 1px solid var(--line);
          padding: 4px 10px; border-radius: 999px; white-space: nowrap;
        }
        .pill .svg-ico { width: 13px; height: 13px; color: var(--muted); }
        .pill.accent {
          background: var(--card-bg); border-color: var(--line); color: var(--txt); font-weight: 600;
        }
        .pill.focus-pill { padding: 5px 11px; font-size: 0.75rem; }
        .pill.weekend { background: var(--warn-soft); border-color: var(--warn-border); color: var(--warn-fg); font-weight: 600; }
        .pill.demo { background: var(--clay-soft); border-color: var(--clay-border); color: var(--clay-fg); font-weight: 600; padding: 2px 8px; font-size: 0.68rem; }

        .icon-btn, .refresh-btn {
          width: 36px; height: 36px; border-radius: 11px; border: 1px solid var(--line);
          background: var(--card-bg); color: var(--muted); cursor: pointer;
          display: inline-flex; align-items: center; justify-content: center;
          transition: transform 0.15s ease, border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
          padding: 0; flex-shrink: 0;
        }
        .icon-btn .svg-ico, .refresh-btn .svg-ico { width: 17px; height: 17px; }
        .icon-btn:hover, .refresh-btn:hover { color: var(--txt); border-color: var(--brand-border); background: var(--surface); }
        .icon-btn.active { background: var(--brand); border-color: var(--brand); color: var(--brand-ink); }
        .refresh-btn.spinning .svg-ico { animation: spin 0.9s linear infinite; }
        .refresh-btn.spinning { color: var(--ok-fg); border-color: var(--ok-border); }
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }

        /* Child Filter Pills + Focus Pill Row */
        .filter-focus-row {
          display: flex; align-items: center; justify-content: space-between;
          flex-wrap: wrap; gap: 7px; margin-bottom: 13px;
        }
        .focus-only-row { display: flex; justify-content: flex-end; margin-bottom: 11px; }
        .filter-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
        .filter-pill {
          display: inline-flex; align-items: center; gap: 6px;
          border: 1px solid var(--line); background: var(--card-bg); color: var(--muted);
          border-radius: 999px; padding: 6px 12px; font-size: 0.78rem; font-weight: 600;
          cursor: pointer; font-family: inherit; transition: all 0.15s ease;
        }
        .filter-pill:hover { color: var(--txt); border-color: var(--brand-border); }
        .filter-pill.active {
          background: var(--brand); border-color: var(--brand); color: var(--brand-ink); font-weight: 650;
        }

        /* Hero Focus Card - Papir & Ler Centerpiece */
        .hero-card {
          background: var(--hero-bg); border: 1px solid var(--hero-border);
          border-radius: 22px; padding: 16px; margin-bottom: 12px;
          box-shadow: var(--card-shadow);
        }
        .hero-phase {
          display: inline-flex; align-items: center; gap: 6px;
          font-size: 0.78rem; font-weight: 600; color: var(--muted);
          letter-spacing: 0.01em; margin-bottom: 5px;
        }
        .hero-phase .svg-ico { width: 14px; height: 14px; color: var(--brand); opacity: 0.85; }
        .hero-headline {
          margin: 0 0 11px; font-family: var(--font-display); font-size: 1.44rem;
          font-weight: 500; line-height: 1.18; letter-spacing: -0.014em; color: var(--txt);
          font-variant-numeric: tabular-nums;
        }
        .hero-card .pack-box {
          background: transparent; border: none; padding: 0; margin: 0 0 12px;
        }
        .hero-card .pack-top { font-size: 0.74rem; margin-bottom: 5px; }
        .hero-card .pack-title { color: var(--muted); font-weight: 550; }
        .hero-card .pack-track { height: 4.5px; background: color-mix(in srgb, var(--txt) 12%, transparent); }
        .hero-list { gap: 8px; }
        .hero-empty { padding: 12px 6px; font-size: 0.84rem; }
        .hero-highlights { margin-top: 13px; padding-top: 11px; border-top: 1px solid var(--line); }
        .hero-hl-label {
          display: inline-flex; align-items: center; gap: 5px;
          font-size: 0.74rem; font-weight: 600; color: var(--muted); margin-bottom: 7px;
        }
        .hero-hl-label .svg-ico { width: 13px; height: 13px; color: var(--ok); }
        .hero-hl-pills { display: flex; flex-wrap: wrap; gap: 6px; }
        .hero-hl-chip {
          display: inline-flex; align-items: center; gap: 5px;
          background: var(--hero-chip-bg); border: 1px solid var(--hero-chip-border);
          color: var(--txt); border-radius: 999px; padding: 5px 11px;
          font-size: 0.76rem; font-weight: 550; cursor: pointer; font-family: inherit;
          transition: border-color 0.15s ease, background 0.15s ease;
        }
        .hero-hl-chip:hover { border-color: var(--brand-border); background: var(--surface); }
        .hero-hl-chip .svg-ico { width: 13px; height: 13px; color: var(--subtle); }
        .hl-child { font-weight: 650; }
        .hl-time { color: var(--muted); font-variant-numeric: tabular-nums; font-size: 0.72rem; }

        /* Collapsible Ugens Radar Card */
        .radar-card {
          background: var(--card-bg); border: 1px solid var(--line);
          border-radius: 20px; margin-bottom: 12px; overflow: hidden;
          box-shadow: var(--card-shadow);
        }
        .radar-card-toggle {
          width: 100%; display: flex; align-items: center; justify-content: space-between;
          gap: 10px; padding: 12px 14px; border: none; background: transparent;
          color: var(--txt); cursor: pointer; font-family: inherit; text-align: left;
          transition: background 0.15s ease;
        }
        .radar-card-toggle:hover { background: var(--surface); }
        .radar-card-title {
          display: inline-flex; align-items: center; gap: 8px;
          font-family: var(--font-display); font-size: 0.96rem; font-weight: 600;
          letter-spacing: -0.012em; color: var(--txt);
        }
        .radar-card-title .svg-ico { width: 15px; height: 15px; color: var(--ok); }
        .radar-card-pill {
          display: inline-flex; align-items: center; gap: 5px;
          background: var(--surface); border: 1px solid var(--line);
          color: var(--muted); border-radius: 999px; padding: 4px 10px;
          font-size: 0.74rem; font-weight: 600; font-variant-numeric: tabular-nums;
        }
        .radar-card-pill .svg-ico { width: 13px; height: 13px; }
        .radar-card-body { padding: 0 12px 12px; }

        /* Instant Local Search Bar & Results */
        .search-bar {
          display: flex; align-items: center; gap: 8px; padding: 8px 12px;
          border-radius: 14px; background: var(--card-bg); border: 1px solid var(--brand-border);
          margin-bottom: 11px;
        }
        .search-bar:focus-within {
          border-color: var(--accent);
          box-shadow: 0 0 0 2px var(--accent-soft);
        }
        .search-ico { font-size: 0.85rem; opacity: 0.78; flex-shrink: 0; }
        .search-input {
          flex: 1; min-width: 0; border: none; background: transparent; color: var(--txt);
          font-family: inherit; font-size: 0.85rem; border-radius: 6px;
        }
        .search-input::placeholder { color: var(--muted); opacity: 0.85; }
        .search-clear {
          border: none; background: transparent; color: var(--muted); cursor: pointer;
          font-size: 0.82rem; padding: 3px 6px; border-radius: 7px;
        }
        .search-clear:hover { color: var(--txt); background: var(--surface); }
        .search-results {
          display: flex; flex-direction: column; gap: 10px; margin-bottom: 12px;
          padding: 12px; border-radius: 18px; background: var(--card-bg); border: 1px solid var(--line);
        }
        .sr-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .sr-count { font-size: 0.76rem; font-weight: 650; color: var(--ok-fg); }
        .sr-section { display: flex; flex-direction: column; gap: 6px; }
        .sr-head { font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
        .sr-cards { display: flex; flex-direction: column; gap: 6px; }
        .sr-wp-card {
          width: 100%; text-align: left; border: 1px solid var(--line); background: var(--surface);
          border-radius: 12px; padding: 9px 11px; cursor: pointer; font-family: inherit; color: var(--txt);
        }
        .sr-wp-card:hover { border-color: var(--brand-border); }
        .sr-wp-top { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; }
        .sr-wp-wk { font-size: 0.72rem; color: var(--muted); font-weight: 600; }
        .sr-wp-snip { font-size: 0.78rem; color: var(--muted); line-height: 1.4; }

        /* Adaptive Zero-Orphan Multi-Child Presence Strip */
        .children-grid { display: grid; gap: 8px; margin-bottom: 11px; }
        .children-grid.count-1 { grid-template-columns: 1fr; }
        .children-grid.count-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .children-grid.count-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .children-grid.count-3 .child-card:nth-child(3) { grid-column: 1 / -1; }
        @container (min-width: 420px) {
          .children-grid.count-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
          .children-grid.count-3 .child-card:nth-child(3) { grid-column: auto; }
        }
        .children-grid.count-many { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        @container (min-width: 560px) {
          .children-grid.count-many { grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); }
        }
        .child-card {
          background: var(--card-bg); border: 1px solid var(--line); border-radius: 15px;
          padding: 9px 11px; display: flex; flex-direction: column; gap: 4px; min-width: 0;
          transition: border-color 0.15s ease, background 0.15s ease;
        }
        .child-card.clickable { cursor: pointer; }
        .child-card.clickable:hover { border-color: var(--brand-border); }
        .child-card.selected { border-color: var(--brand); background: var(--surface); }
        .cc-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 4px 6px; }
        .cc-name-wrap { display: flex; align-items: center; gap: 5px; min-width: 0; flex: 0 1 auto; }
        .cc-name { font-size: 0.87rem; font-weight: 650; color: var(--txt); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .cc-inst { font-size: 0.75rem; opacity: 0.82; flex-shrink: 0; }
        .presence-badge {
          display: inline-flex; align-items: center; gap: 4px; font-size: 0.69rem; font-weight: 600;
          padding: 2px 8px; border-radius: 999px; background: var(--surface); color: var(--muted);
          white-space: nowrap; flex-shrink: 0;
        }
        .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--muted); flex-shrink: 0; }
        .present .dot { background: var(--ok); }
        .presence-badge.present { color: var(--ok-fg); background: var(--ok-soft); }
        .sfo .dot { background: var(--indigo); }
        .presence-badge.sfo { color: var(--indigo-fg); background: var(--indigo-soft); }
        .away .dot { background: var(--warn); }
        .presence-badge.away { color: var(--warn-fg); background: var(--warn-soft); }
        .left .dot { background: var(--subtle); }
        .presence-badge.left { color: var(--muted); background: var(--surface); }
        .cc-time {
          font-size: 0.74rem; color: var(--muted); font-variant-numeric: tabular-nums;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }
        .cc-meta { font-size: 0.7rem; color: var(--subtle); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .cc-sleep {
          margin-top: 2px; display: inline-flex; align-items: center; gap: 4px;
          font-size: 0.69rem; font-weight: 600; font-variant-numeric: tabular-nums;
          padding: 2px 8px; border-radius: 999px; width: fit-content; max-width: 100%;
          box-sizing: border-box;
          background: var(--indigo-soft); color: var(--indigo-fg);
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }

        /* Skoletaske Progress Bar (standalone & compact) */
        .pack-box {
          background: var(--card-bg); border-radius: 15px; padding: 10px 12px; margin-bottom: 10px;
          border: 1px solid var(--line); transition: border-color 0.2s ease, background 0.2s ease;
        }
        .pack-box.ready { background: var(--ok-soft); border-color: var(--ok-border); }
        .pack-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; font-size: 0.79rem; }
        .pack-title { font-weight: 600; color: var(--txt); }
        .pack-stat { font-weight: 650; color: var(--ok-fg); font-variant-numeric: tabular-nums; }
        .pack-track { height: 5px; border-radius: 999px; background: var(--line); overflow: hidden; }
        .pack-fill { height: 100%; border-radius: 999px; background: var(--ok); transition: width 0.35s ease; }

        /* Parent-Task & Meeting Spotlights — Full Border, Zero One-Sided Bar */
        .task-spotlight {
          width: 100%; display: flex; align-items: center; gap: 9px; margin-bottom: 10px;
          padding: 10px 13px; border-radius: 16px; text-align: left; cursor: pointer;
          border: 1px solid var(--clay-border); background: var(--clay-soft);
          color: var(--txt); font-family: inherit; transition: background 0.15s ease;
        }
        .task-spotlight:hover { background: color-mix(in srgb, var(--clay) 20%, transparent); }
        .meeting-spotlight {
          width: 100%; display: flex; align-items: center; gap: 9px; margin-bottom: 10px;
          padding: 9px 13px; border-radius: 16px; text-align: left; cursor: pointer;
          border: 1px solid color-mix(in srgb, var(--indigo) 30%, transparent);
          background: var(--indigo-soft); color: var(--txt); font-family: inherit;
        }
        .spot-ico { font-size: 0.92rem; flex-shrink: 0; }
        .spot-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--clay); flex-shrink: 0; }
        .spot-arrow { display: inline-flex; align-items: center; color: var(--clay-fg); flex-shrink: 0; }
        .spot-arrow .svg-ico { width: 15px; height: 15px; }
        .spot-body {
          flex: 1; min-width: 0; font-size: 0.8rem; line-height: 1.35;
          display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
        }
        .meeting-body { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
        .spot-count { font-weight: 700; color: var(--clay-fg); }
        .meeting-title { font-weight: 700; color: var(--indigo-fg); }
        .spot-sep { opacity: 0.55; margin: 0 4px; }
        .spot-child { font-weight: 650; color: var(--txt); }
        .spot-next { color: var(--txt); font-weight: 500; }
        .spot-deadline { white-space: nowrap; color: var(--clay-fg); font-weight: 600; }
        .spot-arrow { font-size: 0.92rem; font-weight: 700; color: var(--clay-fg); flex-shrink: 0; }
        .meeting-days {
          font-size: 0.69rem; font-weight: 700; padding: 2px 8px; border-radius: 999px;
          background: var(--card-bg); color: var(--indigo-fg); white-space: nowrap; flex-shrink: 0;
        }

        /* Compact Ugens Radar Micro-Chips */
        .radar-strip { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; }
        .radar-chip {
          display: inline-flex; align-items: center; gap: 4px; font-size: 0.72rem; font-weight: 600;
          padding: 4px 10px; border-radius: 999px; background: var(--card-bg); color: var(--txt);
          border: 1px solid var(--line); white-space: nowrap; font-family: inherit;
        }
        .radar-chip.type-tur { background: var(--ok-soft); border-color: var(--ok-border); color: var(--ok-fg); }
        .radar-chip.type-aendring { background: var(--warn-soft); border-color: var(--warn-border); color: var(--warn-fg); }
        .radar-chip.type-foedselsdag { background: var(--clay-soft); border-color: var(--clay-border); color: var(--clay-fg); }
        .radar-chip.type-svarfrist { background: var(--clay-soft); border-color: var(--clay-border); color: var(--clay-fg); }
        .radar-chip.type-betaling { background: var(--indigo-soft); border-color: color-mix(in srgb, var(--indigo) 32%, transparent); color: var(--indigo-fg); }
        .radar-btn { cursor: pointer; }

        /* Segmented Control (Dag | Uge & Denne | Næste uge) */
        .seg-toggle {
          display: inline-flex; padding: 3px; border-radius: 999px; max-width: 100%; box-sizing: border-box;
          background: var(--surface); border: 1px solid var(--line); gap: 2px;
        }
        .seg-btn {
          border: none; background: transparent; color: var(--muted); cursor: pointer;
          padding: 4px 11px; border-radius: 999px; font-size: 0.73rem; font-weight: 600;
          font-family: inherit; white-space: nowrap; transition: all 0.15s ease;
        }
        .seg-btn.active { background: var(--brand); color: var(--brand-ink); }

        /* Collapsible Schedule Strip + Mon-Fri Grid */
        .schedule-wrap {
          margin-top: 10px; border-radius: 18px; background: var(--card-bg);
          border: 1px solid var(--line); overflow: hidden; box-shadow: var(--card-shadow);
        }
        .card-root.layout-compact .schedule-wrap { margin-top: 8px; border-radius: 13px; }
        .tablet-col .schedule-wrap { margin-top: 0; }
        .schedule-toggle {
          width: 100%; display: flex; align-items: center; justify-content: space-between;
          gap: 8px; padding: 11px 14px; border: none; background: transparent;
          color: var(--txt); font-family: inherit; font-size: 0.79rem; cursor: pointer;
          text-align: left; transition: background 0.15s ease;
        }
        .schedule-toggle:hover { background: var(--surface); }
        .sch-toggle-text {
          flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
          color: var(--muted); line-height: 1.3;
        }
        .sch-toggle-head {
          display: inline-flex; align-items: center; gap: 7px;
          font-family: var(--font-display); font-weight: 600; color: var(--txt); font-size: 0.88rem;
          vertical-align: middle;
        }
        .sch-toggle-head .svg-ico { width: 15px; height: 15px; color: var(--ok); }
        .sch-toggle-sep { opacity: 0.55; }
        .sch-toggle-summary { font-variant-numeric: tabular-nums; }
        .sch-chevron { flex-shrink: 0; font-size: 0.8rem; color: var(--muted); }
        .schedule-body {
          border-top: 1px solid var(--line); padding: 10px 13px 12px;
          display: flex; flex-direction: column; gap: 9px;
        }
        .sch-mode-bar { display: flex; justify-content: flex-end; }
        .sch-group { display: flex; flex-direction: column; gap: 5px; }
        .sch-group-head {
          font-size: 0.7rem; font-weight: 700; text-transform: uppercase;
          letter-spacing: 0.05em; color: var(--muted);
        }
        .sch-rows { display: flex; flex-direction: column; gap: 5px; }
        .sch-row {
          display: flex; align-items: center; gap: 9px; padding: 7px 10px;
          border-radius: 10px; background: var(--surface); border: 1px solid var(--line); font-size: 0.78rem;
        }
        .sch-row-time {
          font-variant-numeric: tabular-nums; color: var(--muted); font-size: 0.73rem;
          white-space: nowrap; flex-shrink: 0; min-width: 74px;
        }
        .sch-row-subj {
          display: inline-flex; align-items: center; gap: 5px; color: var(--txt);
          font-weight: 550; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .sch-row-note {
          margin-left: auto; font-size: 0.7rem; color: var(--muted);
          white-space: nowrap; flex-shrink: 0;
        }
        .sch-row.hl-gear { background: var(--warn-soft); border-color: var(--warn-border); }
        .sch-row.hl-swim { background: var(--indigo-soft); border-color: color-mix(in srgb, var(--indigo) 34%, transparent); }
        .sch-row.hl-lib { background: var(--clay-soft); border-color: var(--clay-border); }
        .sch-row.hl-outdoor { background: var(--ok-soft); border-color: var(--ok-border); }
        .sch-row.hl-gear .sch-row-note,
        .sch-row.hl-swim .sch-row-note,
        .sch-row.hl-lib .sch-row-note,
        .sch-row.hl-outdoor .sch-row-note { color: var(--txt); }
        .sch-row.hl-gear .sch-row-subj,
        .sch-row.hl-swim .sch-row-subj,
        .sch-row.hl-lib .sch-row-subj,
        .sch-row.hl-outdoor .sch-row-subj { font-weight: 650; }

        /* Weekly Mon-Fri Schedule Grid */
        .week-schedule-grid { display: grid; grid-template-columns: 1fr; gap: 6px; }
        @container (min-width: 520px) {
          .week-schedule-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
        }
        .wsch-day {
          background: var(--surface); border: 1px solid var(--line); border-radius: 11px;
          padding: 7px 8px; display: flex; flex-direction: column; gap: 4px; min-width: 0;
        }
        .wsch-day-head {
          font-size: 0.72rem; font-weight: 700; color: var(--txt);
          padding-bottom: 4px; border-bottom: 1px solid var(--line);
        }
        .wsch-day-list { display: flex; flex-direction: column; gap: 3px; }
        .wsch-lesson {
          display: flex; align-items: baseline; gap: 5px; font-size: 0.72rem;
          padding: 3px 5px; border-radius: 6px; color: var(--txt);
        }
        .wsch-lesson.is-special {
          background: var(--warn-soft); border: 1px solid var(--warn-border);
          color: var(--warn-fg); font-weight: 650;
        }
        .wsch-time { font-size: 0.67rem; color: var(--muted); font-variant-numeric: tabular-nums; flex-shrink: 0; }
        .wsch-subj { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .wsch-empty { font-size: 0.72rem; color: var(--muted); opacity: 0.55; padding: 2px 4px; }

        /* Birthdays & Meetings Strip */
        .bm-strip {
          margin-top: 10px; border-radius: 18px; background: var(--card-bg);
          border: 1px solid var(--line); overflow: hidden; box-shadow: var(--card-shadow);
        }
        .tablet-col .bm-strip { margin-top: 0; }
        .bm-toggle {
          width: 100%; display: flex; align-items: center; justify-content: space-between;
          gap: 8px; padding: 11px 14px; border: none; background: transparent;
          color: var(--txt); font-family: var(--font-display); font-size: 0.88rem; font-weight: 600;
          cursor: pointer; text-align: left;
        }
        .bm-toggle:hover { background: var(--surface); }
        .bm-toggle-right { display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; }
        .bm-count-pill {
          display: inline-flex; align-items: center; justify-content: center;
          min-width: 22px; height: 22px; padding: 0 7px; border-radius: 999px;
          background: var(--surface); border: 1px solid var(--line); color: var(--muted);
          font-family: var(--font-body); font-size: 0.72rem; font-weight: 700; font-variant-numeric: tabular-nums;
        }
        .bm-body { border-top: 1px solid var(--line); padding: 9px 12px; }
        .bm-list { display: flex; flex-direction: column; gap: 6px; }
        .bm-row {
          display: flex; align-items: center; gap: 9px; padding: 7px 10px;
          border-radius: 11px; background: var(--surface); border: 1px solid var(--line); font-size: 0.79rem;
        }
        .bm-ico { font-size: 0.92rem; flex-shrink: 0; }
        .bm-main { flex: 1; min-width: 0; }
        .bm-title { font-weight: 600; color: var(--txt); display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
        .bm-sub { font-size: 0.72rem; color: var(--muted); margin-top: 1px; font-variant-numeric: tabular-nums; }
        .bm-text { flex: 1; min-width: 0; color: var(--txt); font-weight: 550; }
        .bm-pill {
          font-size: 0.7rem; font-weight: 650; padding: 3px 9px; border-radius: 999px;
          background: var(--card-bg); border: 1px solid var(--line); color: var(--muted); white-space: nowrap; flex-shrink: 0;
        }
        .bm-pill.urgent { background: var(--warn-soft); border-color: var(--warn-border); color: var(--warn-fg); }
        .bm-pill.meeting { background: var(--indigo-soft); color: var(--indigo-fg); }

        /* Navigation Dock Tabs (Single-Row Bottom-Dock) */
        .tabs {
          display: flex; gap: 4px; margin-top: 12px; padding: 4px;
          border-radius: 16px; background: var(--card-bg); border: 1px solid var(--line);
          flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; box-shadow: var(--card-shadow);
        }
        .tabs::-webkit-scrollbar { display: none; }
        .tab {
          flex: 1 0 auto; border: none; background: transparent; color: var(--muted);
          border-radius: 12px; padding: 8px 7px; font-size: 0.74rem; font-weight: 600;
          cursor: pointer; white-space: nowrap; font-family: inherit;
          display: inline-flex; align-items: center; justify-content: center; gap: 4px;
          transition: all 0.15s ease;
        }
        .tab:hover { color: var(--txt); }
        .tab.active {
          background: var(--surface); color: var(--txt); font-weight: 650;
          border: 1px solid var(--brand-border);
        }
        .tab-n { font-size: 0.68rem; color: var(--muted); font-variant-numeric: tabular-nums; }
        .tab.active .tab-n { color: var(--ok-fg); }

        /* Bottom Quick-Action Bar (Scan seddel Cream Pill CTA) */
        .bottom-cta-row {
          display: flex; align-items: center; justify-content: space-between;
          flex-wrap: wrap; gap: 10px; margin-top: 12px;
        }
        .bottom-cta-left { flex: 1 1 auto; min-width: 0; }
        .scan-cta-btn {
          display: inline-flex; align-items: center; gap: 7px;
          border: 1px solid var(--brand-border); background: var(--brand); color: var(--brand-ink);
          border-radius: 999px; padding: 9px 16px; font-size: 0.82rem; font-weight: 650;
          cursor: pointer; font-family: inherit; box-shadow: var(--fab-shadow);
          transition: transform 0.14s ease, opacity 0.15s ease;
        }
        .scan-cta-btn .svg-ico { width: 16px; height: 16px; }
        .scan-cta-btn:hover { opacity: 0.92; }
        .scan-cta-btn:active { transform: scale(0.97); }

        /* Ugeplan Reader Tab */
        .weekplan-wrap { display: flex; flex-direction: column; gap: 10px; margin-bottom: 10px; }
        .wp-controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 7px; }
        .wp-child-pills { display: flex; flex-wrap: wrap; gap: 5px; }
        .wp-hl-banner {
          display: flex; justify-content: space-between; align-items: center; gap: 8px;
          padding: 7px 11px; border-radius: 12px; background: var(--warn-soft);
          border: 1px solid var(--warn-border); color: var(--warn-fg); font-size: 0.76rem; font-weight: 600;
        }
        .wp-letter {
          background: var(--card-bg); border: 1px solid var(--line); border-radius: 18px;
          padding: 14px 15px; display: flex; flex-direction: column; gap: 7px;
        }
        .wp-heading {
          font-family: var(--font-display); font-size: 0.92rem; font-weight: 600; color: var(--txt);
          margin-top: 7px; padding-bottom: 3px; border-bottom: 1px solid var(--line);
        }
        .wp-heading:first-child { margin-top: 0; }
        .wp-para { margin: 0; font-size: 0.84rem; line-height: 1.5; color: var(--txt); }
        .wp-divider { border: none; border-top: 1px solid var(--line); margin: 4px 0; }
        mark.wp-highlight {
          background: var(--warn-soft); color: var(--txt); border: 1px solid var(--warn-border);
          padding: 1px 4px; border-radius: 5px; font-weight: 650;
        }

        /* Day-Grouped Pine-Bar Timeline */
        .timeline-groups { display: flex; flex-direction: column; gap: 10px; margin-bottom: 10px; }
        .day-group {
          border: 1px solid var(--line); border-radius: 18px; overflow: hidden;
          background: var(--card-bg); box-shadow: var(--card-shadow);
        }
        .day-bar {
          display: flex; justify-content: space-between; align-items: center; gap: 8px;
          padding: 9px 13px; background: var(--accent); color: var(--accent-text);
          font-family: var(--font-display); font-size: 0.86rem; font-weight: 600; letter-spacing: -0.01em;
        }
        .day-bar-count {
          display: inline-flex; align-items: center; justify-content: center;
          min-width: 22px; height: 22px; padding: 0 7px; border-radius: 999px;
          background: rgba(0, 0, 0, 0.24); color: var(--accent-text);
          font-family: var(--font-body); font-size: 0.72rem; font-weight: 700; font-variant-numeric: tabular-nums;
        }
        .day-group-list { display: flex; flex-direction: column; gap: 7px; padding: 9px; }

        /* Action Rows - Full Subtle Border, Right-Aligned Pill CTA */
        .list { display: flex; flex-direction: column; gap: 7px; }
        .row {
          display: flex; align-items: center; gap: 10px; padding: 9px 11px;
          border-radius: 14px; background: var(--surface); border: 1px solid var(--line);
          transition: opacity 0.15s ease, border-color 0.15s ease;
        }
        .row:hover { border-color: var(--brand-border); }
        .row.done { opacity: 0.54; }
        .row.done .title { text-decoration: line-through; }
        .row.kind-set.done .title { text-decoration: none; }
        .body { flex: 1; min-width: 0; }
        .title-line {
          display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
          font-size: 0.89rem; font-weight: 600; line-height: 1.32; color: var(--txt);
        }
        .title { min-width: 0; overflow-wrap: anywhere; }
        .ico { font-size: 0.85rem; flex-shrink: 0; }
        .child-pill-tag {
          display: inline-flex; align-items: center; gap: 5px;
          background: var(--card-bg); border: 1px solid var(--line); color: var(--txt);
          border-radius: 7px; padding: 2px 7px; font-size: 0.72rem; font-weight: 650; flex-shrink: 0;
        }
        .row-actions { display: flex; align-items: center; gap: 5px; flex-shrink: 0; }
        .check.action-pill {
          display: inline-flex; align-items: center; gap: 5px; min-height: 36px;
          border-radius: 10px; padding: 0 11px; font-size: 0.75rem; font-weight: 650;
          cursor: pointer; font-family: inherit; white-space: nowrap;
          border: 1px solid var(--ok-border); background: var(--ok-soft); color: var(--ok-fg);
          transition: transform 0.12s ease, background 0.15s ease;
        }
        .check.action-pill .svg-ico { width: 14px; height: 14px; }
        .check.action-pill.task-check {
          border-color: var(--clay-border); background: var(--clay-soft); color: var(--clay-fg);
        }
        .check.action-pill.checked {
          background: var(--ok); border-color: var(--ok); color: var(--brand-ink);
        }
        .check.action-pill:active { transform: scale(0.96); }
        .set-pill {
          display: inline-flex; align-items: center; gap: 5px; min-height: 36px;
          border: 1px solid var(--line); background: var(--card-bg); color: var(--txt);
          border-radius: 10px; padding: 0 11px; font-size: 0.75rem; font-weight: 600;
          cursor: pointer; white-space: nowrap; font-family: inherit;
          transition: all 0.15s ease;
        }
        .set-pill .svg-ico { width: 14px; height: 14px; color: var(--muted); }
        .set-pill:hover { border-color: var(--brand-border); }
        .set-pill.acked { background: var(--ok-soft); border-color: var(--ok-border); color: var(--ok-fg); }
        .set-pill.acked .svg-ico { color: var(--ok-fg); }
        .quote-btn {
          border: none; background: transparent; color: var(--subtle); cursor: pointer;
          width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center;
          border-radius: 8px; padding: 0;
        }
        .quote-btn .svg-ico { width: 15px; height: 15px; }
        .quote-btn:hover, .quote-btn.active { color: var(--txt); background: var(--card-bg); }

        .chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
        .chip {
          font-size: 0.71rem; padding: 2px 8px; border-radius: 7px;
          background: var(--card-bg); border: 1px solid var(--line); color: var(--muted);
          text-decoration: none; font-family: inherit; line-height: 1.4;
        }
        .chip.child { color: var(--txt); font-weight: 650; }
        .chip.deadline { background: var(--clay-soft); border-color: var(--clay-border); color: var(--clay-fg); font-weight: 650; }
        .chip.pay { background: var(--ok-soft); border-color: var(--ok-border); color: var(--ok-fg); font-weight: 650; }
        .chip.copy-btn { cursor: pointer; transition: transform 0.1s ease, background 0.15s ease; }
        .chip.copy-btn:active { transform: scale(0.97); }
        .chip.copy-btn.copied { background: var(--ok); border-color: var(--ok); color: var(--brand-ink); }
        .chip.link { color: var(--ok-fg); font-weight: 600; background: var(--ok-soft); border-color: var(--ok-border); }
        .chip.source { opacity: 0.78; font-size: 0.68rem; }
        .quote-panel { margin-top: 8px; display: flex; flex-direction: column; gap: 7px; }
        .quote {
          font-size: 0.78rem; color: var(--muted); background: var(--card-bg);
          border: 1px solid var(--line); border-radius: 10px; padding: 8px 10px; line-height: 1.42;
        }
        .quote-actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
        .quote-action-btn {
          border: 1px solid var(--line); background: var(--card-bg); color: var(--muted);
          border-radius: 999px; padding: 4px 11px; font-size: 0.72rem; font-weight: 600;
          cursor: pointer; font-family: inherit; transition: all 0.15s ease;
        }
        .quote-action-btn.primary { border-color: var(--ok-border); color: var(--ok-fg); background: var(--ok-soft); }
        .quote-action-btn.primary:hover { background: var(--ok); color: var(--brand-ink); }
        .quote-action-btn.muted:hover { border-color: var(--clay-border); color: var(--clay-fg); }
        .feedback-link {
          display: inline-flex; align-items: center; gap: 3px;
          font-size: 0.72rem; font-weight: 550; color: var(--muted);
          text-decoration: none; transition: color 0.15s ease;
        }
        .feedback-link:hover { color: var(--txt); text-decoration: underline; }
        .quote-feedback-link { margin-top: 2px; align-self: flex-start; }
        .card-footer-feedback {
          margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line);
          text-align: center;
        }
        .card-footer-feedback .feedback-link { padding: 9px 6px; min-height: 32px; box-sizing: border-box; }
        .empty { text-align: center; padding: 14px 8px; color: var(--muted); font-size: 0.85rem; }
        .empty-sub { margin-top: 6px; font-size: 0.78rem; line-height: 1.45; color: var(--muted); opacity: 0.9; }
        .empty-sub strong { color: var(--txt); font-weight: 600; }

        /* Dismissed Footer + Restore */
        .dismissed-footer { display: flex; flex-direction: column; gap: 6px; }
        .dismissed-toggle {
          align-self: flex-start; border: 1px solid var(--line); background: var(--card-bg);
          color: var(--muted); border-radius: 999px; font-size: 0.74rem; font-weight: 600;
          cursor: pointer; padding: 5px 11px; font-family: inherit;
        }
        .dismissed-toggle:hover { color: var(--txt); border-color: var(--brand-border); }
        .dismissed-list {
          display: flex; flex-direction: column; gap: 5px; padding: 9px 11px;
          border-radius: 14px; background: var(--card-bg); border: 1px dashed var(--line);
        }
        .dismissed-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
        .dismissed-info { display: flex; align-items: center; gap: 6px; min-width: 0; }
        .dismissed-title {
          font-size: 0.77rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }

        /* Toast Bar (Undo / Saved) */
        .toast-bar {
          position: sticky; bottom: 8px; z-index: 20;
          margin-top: 10px; display: flex; align-items: center; justify-content: space-between; gap: 10px;
          padding: 10px 13px; border-radius: 14px; background: var(--brand); color: var(--brand-ink);
          font-size: 0.8rem; font-weight: 600; box-shadow: var(--fab-shadow);
        }
        .toast-bar.tone-ok { background: var(--ok); color: var(--brand-ink); }
        .toast-bar.tone-error { background: var(--clay); color: var(--brand-ink); }
        .toast-undo {
          border: 1px solid currentColor; background: transparent; color: inherit;
          border-radius: 999px; padding: 3px 11px; font-size: 0.75rem; font-weight: 700;
          cursor: pointer; font-family: inherit;
        }

        /* Slip Scanner Inline Modal */
        .scanner-modal {
          margin-bottom: 12px; padding: 15px; border-radius: 20px;
          background: var(--card-bg); border: 1px solid var(--brand-border);
          box-shadow: var(--card-shadow); display: flex; flex-direction: column; gap: 11px;
        }
        .scanner-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .scanner-title { font-family: var(--font-display); font-size: 1rem; font-weight: 600; color: var(--txt); }
        .scanner-desc { margin: 0; font-size: 0.8rem; color: var(--muted); line-height: 1.45; }
        .scanner-field { display: flex; flex-direction: column; gap: 4px; }
        .scanner-label { font-size: 0.74rem; font-weight: 600; color: var(--muted); }
        .upload-dropzone {
          display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px;
          padding: 20px 12px; border-radius: 15px; border: 1.5px dashed var(--brand-border);
          background: var(--surface); cursor: pointer; text-align: center;
        }
        .upload-dropzone input[type="file"] { display: none; }
        .upload-ico { font-size: 1.5rem; }
        .upload-cta { font-size: 0.86rem; font-weight: 650; color: var(--txt); }
        .upload-hint { font-size: 0.72rem; color: var(--muted); }
        .scanner-loading { text-align: center; padding: 18px 10px; display: flex; flex-direction: column; gap: 5px; align-items: center; }
        .scanner-spinner { font-size: 1.5rem; }
        .scanner-loading-title { font-size: 0.86rem; font-weight: 650; color: var(--txt); }
        .scanner-loading-sub { font-size: 0.75rem; color: var(--muted); }
        .scanner-meta { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; font-size: 0.76rem; color: var(--muted); }
        .scanner-warn { padding: 9px 11px; border-radius: 11px; background: var(--warn-soft); border: 1px solid var(--warn-border); color: var(--warn-fg); font-size: 0.78rem; font-weight: 600; line-height: 1.4; }
        .scanner-err { padding: 9px 11px; border-radius: 11px; background: var(--clay-soft); border: 1px solid var(--clay-border); color: var(--clay-fg); font-size: 0.78rem; font-weight: 600; }
        .draft-list { display: flex; flex-direction: column; gap: 8px; }
        .draft-card {
          padding: 10px 11px; border-radius: 13px; background: var(--surface);
          border: 1px solid var(--line); display: flex; flex-direction: column; gap: 7px;
        }
        .draft-card.excluded { opacity: 0.5; }
        .draft-top { display: flex; justify-content: space-between; align-items: center; font-size: 0.75rem; }
        .draft-check-label { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: var(--txt); cursor: pointer; }
        .draft-num { color: var(--muted); font-variant-numeric: tabular-nums; }
        .draft-input {
          width: 100%; box-sizing: border-box; border: 1px solid var(--line);
          border-radius: 9px; padding: 7px 9px; background: var(--card-bg); color: var(--txt);
          font-family: inherit; font-size: 0.8rem;
        }
        .draft-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
        @container (max-width: 420px) {
          .draft-grid { grid-template-columns: 1fr; }
        }
        .draft-quote { font-size: 0.73rem; color: var(--muted); background: var(--card-bg); border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px; }
        .scanner-actions { display: flex; flex-wrap: wrap; gap: 7px; justify-content: flex-end; }
        .scanner-btn {
          border-radius: 11px; padding: 8px 14px; font-size: 0.8rem; font-weight: 650;
          cursor: pointer; font-family: inherit; border: 1px solid var(--line);
        }
        .scanner-btn.primary { background: var(--brand); border-color: var(--brand); color: var(--brand-ink); }
        .scanner-btn.secondary { background: transparent; color: var(--txt); }
        .scanner-btn.full-w { width: 100%; }

        /* Silent-Inbox Posts */
        .post-list { display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px; }
        .post-card { background: var(--card-bg); border: 1px solid var(--line); border-radius: 15px; padding: 11px 13px; }
        .post-card.relevant { border-color: var(--ok-border); }
        .post-card.info-only { opacity: 0.82; }
        .post-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 4px; }
        .post-title { font-size: 0.88rem; font-weight: 650; color: var(--txt); line-height: 1.32; }
        .post-badge { font-size: 0.68rem; font-weight: 650; padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
        .post-badge.rel { background: var(--ok-soft); color: var(--ok-fg); }
        .post-badge.info { background: var(--surface); color: var(--muted); }
        .post-summary { font-size: 0.8rem; color: var(--muted); line-height: 1.4; margin-bottom: 5px; }
        .post-meta { display: flex; flex-wrap: wrap; gap: 5px; font-size: 0.71rem; color: var(--subtle); }
        .info-toggle {
          margin-top: 9px; width: 100%; border: 1px dashed var(--line); background: transparent;
          color: var(--muted); border-radius: 12px; padding: 8px 10px; font-size: 0.78rem;
          font-weight: 550; cursor: pointer; font-family: inherit;
        }
        .info-toggle:hover { border-color: var(--brand-border); color: var(--txt); }

        /* Wall Tablet Layout */
        .card-root.layout-wall_tablet { padding: 18px 20px; }
        .card-root.layout-wall_tablet .head h2 { font-size: 1.38rem; }
        .card-root.layout-wall_tablet .hero-headline { font-size: 1.56rem; }
        .card-root.layout-wall_tablet .title-line { font-size: 0.96rem; }
        .card-root.layout-wall_tablet .cc-name { font-size: 0.95rem; }
        .tablet-grid {
          display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
          gap: 16px; align-items: start; margin-top: 4px;
        }
        @container (max-width: 680px) {
          .tablet-grid { grid-template-columns: 1fr; }
        }
        .tablet-col { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
        .panel { display: flex; flex-direction: column; gap: 8px; }
        .paper-panel {
          background: var(--card-bg); border: 1px solid var(--line);
          border-radius: 20px; padding: 13px 14px; box-shadow: var(--card-shadow);
          min-width: 0; box-sizing: border-box;
        }
        .panel-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .panel-title { font-family: var(--font-display); font-size: 0.92rem; font-weight: 600; color: var(--txt); }
        .mini-switch {
          border: 1px solid var(--line); background: var(--surface); color: var(--muted);
          border-radius: 999px; padding: 4px 10px; font-size: 0.72rem; font-weight: 600; cursor: pointer;
          font-family: inherit;
        }
        .mini-switch:hover { border-color: var(--brand-border); color: var(--txt); }

        /* Compact Daily-Driver Layout */
        .card-root.layout-compact { padding: 12px 14px; border-radius: 18px; }
        .card-root.layout-compact .head h2 { font-size: 1.05rem; }
        .card-root.layout-compact .pack-box { padding: 8px 10px; margin-bottom: 8px; }
        .card-root.layout-compact .row { padding: 7px 9px; border-radius: 11px; }
        .card-root.layout-compact .title-line { font-size: 0.84rem; }
        .card-root.layout-compact .check.action-pill,
        .card-root.layout-compact .set-pill { min-height: 30px; padding: 0 9px; font-size: 0.71rem; }
        .compact-status-strip { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
        .status-pill {
          display: inline-flex; align-items: center; gap: 5px; font-size: 0.74rem;
          padding: 4px 10px; border-radius: 999px; background: var(--card-bg); border: 1px solid var(--line);
        }
        .status-pill.selected { border-color: var(--brand); background: var(--surface); }
        .st-name { font-weight: 650; color: var(--txt); }
        .st-state { color: var(--muted); }
        .st-time { color: var(--subtle); font-size: 0.7rem; font-variant-numeric: tabular-nums; }
        .st-sleep {
          display: inline-flex; align-items: center; gap: 3px;
          font-size: 0.68rem; font-weight: 600; font-variant-numeric: tabular-nums;
          padding: 1px 7px; border-radius: 999px; background: var(--indigo-soft); color: var(--indigo-fg);
          white-space: nowrap;
        }
        .compact-tasks-bar {
          margin-top: 8px; width: 100%; display: flex; justify-content: space-between; align-items: center;
          border: 1px solid var(--clay-border); background: var(--clay-soft); color: var(--clay-fg);
          border-radius: 12px; padding: 7px 11px; font-size: 0.78rem; font-weight: 650; cursor: pointer;
          font-family: inherit;
        }
        .compact-tasks-list { margin-top: 7px; }
        @container (max-width: 340px) {
          .row { flex-wrap: wrap; }
          .row .body { flex: 1 1 100%; }
          .row-actions { width: 100%; justify-content: flex-end; }
          .quote-action-btn { max-width: 100%; overflow-wrap: anywhere; white-space: normal; text-align: center; }
          .seg-toggle { flex-wrap: wrap; border-radius: 14px; }
          .seg-btn { max-width: 100%; white-space: normal; }
        }
      </style>
    `;
  }

  _render() {
    if (!this.shadowRoot) return;
    const data = this._resolveData();
    const rich = data.rich || {};
    const layout = this._config.layout;
    const theme = this._config.accent_theme;

    const pinnedChild = this._config.child_filter;
    const activeFilterName = pinnedChild || this._selectedChild;
    const needle = activeFilterName.toLowerCase();

    const allChildren = data.children_status || [];
    const visibleChildren = pinnedChild
      ? allChildren.filter((c) => childNamesMatch(c.name, pinnedChild))
      : allChildren;
    const filteredChildren = activeFilterName
      ? allChildren.filter((c) => childNamesMatch(c.name, activeFilterName))
      : allChildren;

    const matchChild = (item) => {
      if (!activeFilterName) return true;
      const c = String(item?.child || "").trim();
      return !c || childNamesMatch(c, activeFilterName);
    };

    const isDaycareOnly =
      visibleChildren.length > 0 &&
      visibleChildren.every((c) => {
        const t = String(c.institution_type || "").toLowerCase();
        return t === "kindergarten" || t === "nursery";
      });
    const showWeekplan =
      this._config.show_weekplan_tab &&
      (!isDaycareOnly || hasVisibleWeekplan(rich.week_plans, visibleChildren));
    this._showWeekplanEffective = showWeekplan;

    const focus = this._resolveActiveFocus(data, filteredChildren);
    const activeLabel = focus.activeLabel;

    const allHusk = (data.items || []).filter(matchChild);
    let activeSource = [];
    if (focus.rolledClientSide && focus.activeDay) {
      activeSource = (data.items || []).filter(
        (i) => (i.date || "").slice(0, 10) === focus.activeDay,
      );
    } else if (
      filteredChildren.length === 1 &&
      focus.activeDay === focus.today &&
      Array.isArray(data.today_items)
    ) {
      activeSource = data.today_items;
    } else if (
      filteredChildren.length === 1 &&
      focus.activeDay === focus.tomorrow &&
      Array.isArray(data.tomorrow_items)
    ) {
      activeSource = data.tomorrow_items;
    } else if (
      Array.isArray(data.active_day_items) &&
      data.active_day_items.length > 0
    ) {
      activeSource = data.active_day_items;
    } else if (focus.activeDay) {
      activeSource = (data.items || []).filter(
        (i) => (i.date || "").slice(0, 10) === focus.activeDay,
      );
    }

    const activeItemsRaw = activeSource.filter(matchChild);
    const allTasks = (data.tasks || []).filter(matchChild);
    const allPosts = (data.posts || []).filter(matchChild);
    const allBirthdays = (rich.birthdays || []).filter(matchChild);
    const allMeetings = (rich.meetings || []).filter(matchChild);
    const dismissedItems = (rich.dismissed_items || []).filter(matchChild);

    const openTasks = allTasks.filter((t) => !t.completed).length;
    const relevantPostsCount = allPosts.filter((p) => p.relevant).length;

    const targetKids = filteredChildren.length > 0 ? filteredChildren : allChildren;
    const lessons = this._extractLessons(data, targetKids, focus);

    const filterCompleted = (arr) =>
      this._config.show_completed ? arr : arr.filter((i) => !i.completed);

    const activeItemsDisplay = filterCompleted(activeItemsRaw);
    const weekItemsDisplay = filterCompleted(allHusk);
    const tasksDisplay = filterCompleted(allTasks);

    const showChildChip = !needle && allChildren.length > 1;

    const byId = new Map();
    for (const i of [...(data.items || []), ...(data.tasks || [])]) {
      if (i?.id) byId.set(i.id, i);
    }
    this._byId = byId;
    this._lastFocus = focus;
    this._lastRich = rich;

    const statusBadge = data.isDemo
      ? `<span class="pill demo">Demo · ${allChildren.length} ${allChildren.length === 1 ? "barn" : "børn"}</span>`
      : data.parser_version
        ? `<span class="pill">Lokal v${esc(data.parser_version)}</span>`
        : `<span class="pill">Lokal</span>`;

    const isCompact = layout === "compact";
    const searchBtn =
      !isCompact && this._config.show_search
        ? `<button type="button" class="icon-btn ${this._searchOpen ? "active" : ""}" data-action="toggle-search" title="Søg lokalt i alt" aria-label="Søg lokalt i alt" aria-pressed="${this._searchOpen ? "true" : "false"}">${SVG_ICONS.search}</button>`
        : "";
    const scannerBtn =
      !isCompact && this._config.show_slip_scanner
        ? `<button type="button" class="icon-btn ${this._scannerOpen ? "active" : ""}" data-action="open-scanner" title="${isDaycareOnly ? "Scan seddel" : "Scan / Upload skoleseddel & PDF"}" aria-label="${isDaycareOnly ? "Scan seddel" : "Scan eller upload skoleseddel"}" aria-pressed="${this._scannerOpen ? "true" : "false"}">${SVG_ICONS.camera}</button>`
        : "";
    const refreshBtn = this._config.show_refresh_button
      ? `<button type="button" class="refresh-btn ${this._refreshing ? "spinning" : ""}" data-action="refresh" title="Opdater Aula lokalt" aria-label="Opdater Aula lokalt">${SVG_ICONS.refresh}</button>`
      : "";
    const actionBtns = `${searchBtn}${scannerBtn}${refreshBtn}`;
    this._lastChildrenOrder = visibleChildren;

    const searchBarHtml = !isCompact ? this._renderSearchBar() : "";
    const searchResultsHtml =
      !isCompact && this._searchOpen && this._searchQuery.trim()
        ? this._renderSearchResults(this._searchQuery, {
            allHusk,
            allTasks,
            allPosts,
            birthdays: allBirthdays,
            meetings: allMeetings,
            weekPlans: rich.week_plans || {},
            weekSchedules: rich.week_schedules || {},
            showChildChip,
          })
        : "";

    const scannerModalHtml = !isCompact
      ? this._renderSlipScannerModal(visibleChildren, isDaycareOnly)
      : "";
    const toastHtml = this._renderToast();
    const dismissedFooterHtml = !isCompact ? this._renderDismissedFooter(dismissedItems) : "";
    const isUnconfigured = !data.isDemo && (!data.has_entities || data.husk_unavailable);
    const statusBannerHtml = this._renderStatusBanner(data);

    let bodyHtml = "";

    if (layout === "compact") {
      bodyHtml = `
        ${this._renderCircadianHeader(data, focus, statusBadge, actionBtns, true, isUnconfigured, isDaycareOnly)}
        ${statusBannerHtml}
        ${this._renderStatusStrip(visibleChildren, activeFilterName, true, rich.sleep_by_child)}
        ${
          isUnconfigured && activeItemsRaw.length === 0
            ? ""
            : this._renderPackProgress(activeItemsRaw, activeLabel, focus.isWeekendRollover, isDaycareOnly)
        }
        ${
          this._config.show_husk && activeItemsDisplay.length > 0
            ? `<div class="list">${activeItemsDisplay
                .map((i) => this._renderItem(i, showChildChip))
                .join("")}</div>`
            : ""
        }
        ${this._renderRadarChips(allHusk, allTasks, focus, openTasks, allMeetings)}
        ${this._renderScheduleStrip(lessons, activeLabel, showChildChip, layout, rich.week_schedules, targetKids)}
        ${
          this._config.show_parent_tasks && openTasks > 0
            ? `
              <button type="button" class="compact-tasks-bar" data-action="toggle-compact-tasks">
                <span>📋 ${openTasks} ${openTasks === 1 ? "åben forældreopgave" : "åbne forældreopgaver"}</span>
                <span>${this._compactTasksOpen ? "Skjul ▲" : "Vis ▼"}</span>
              </button>
              ${
                this._compactTasksOpen
                  ? `<div class="list compact-tasks-list">${tasksDisplay
                      .map((t) => this._renderItem(t, showChildChip))
                      .join("")}</div>`
                  : ""
              }
            `
            : ""
        }
        ${toastHtml}
      `;
    } else if (layout === "wall_tablet") {
      bodyHtml = `
        ${this._renderCircadianHeader(data, focus, statusBadge, actionBtns, false, isUnconfigured, isDaycareOnly)}
        ${statusBannerHtml}
        ${searchBarHtml}
        ${scannerModalHtml}
        ${searchResultsHtml}
        ${this._renderChildFilterPills(visibleChildren, activeFilterName, focus)}
        ${this._renderStatusStrip(visibleChildren, activeFilterName, false, rich.sleep_by_child)}
        ${this._renderMeetingSpotlight(allMeetings, focus)}
        <div class="tablet-grid">
          <div class="tablet-col left-col">
            ${
              this._config.show_husk && !this._tabletWeekMode
                ? this._renderHeroFocusCard(activeItemsRaw, activeItemsDisplay, focus, lessons, showChildChip, isUnconfigured, isDaycareOnly)
                : isUnconfigured && activeItemsRaw.length === 0
                  ? ""
                  : this._renderPackProgress(activeItemsRaw, activeLabel, focus.isWeekendRollover, isDaycareOnly)
            }
            ${
              this._config.show_husk
                ? `
                  <div class="panel">
                    <div class="panel-head">
                      <span class="panel-title">${
                        this._tabletWeekMode
                          ? `Kommende (${weekItemsDisplay.length})`
                          : `Ugeoversigt (${weekItemsDisplay.length})`
                      }</span>
                      <button type="button" class="mini-switch" data-action="toggle-tablet-week">
                        ${this._tabletWeekMode ? `Vis ${esc(activeLabel)}` : `Vis kommende (${weekItemsDisplay.length})`}
                      </button>
                    </div>
                    ${
                      this._tabletWeekMode
                        ? this._renderDayGroupedTimeline(weekItemsDisplay, showChildChip, isUnconfigured)
                        : this._renderUgensRadarCard(allHusk, allTasks, focus, showChildChip)
                    }
                  </div>
                `
                : ""
            }
            ${this._renderScheduleStrip(lessons, activeLabel, showChildChip, layout, rich.week_schedules, targetKids)}
          </div>
          <div class="tablet-col right-col">
            ${
              this._config.show_parent_tasks
                ? `
                  <div class="panel paper-panel">
                    <div class="panel-head">
                      <span class="panel-title">Forældreopgaver</span>
                      <span class="pill ${openTasks > 0 ? "accent" : ""}">${openTasks} ${openTasks === 1 ? "åben" : "åbne"}</span>
                    </div>
                    <div class="list">
                      ${
                        tasksDisplay.length > 0
                          ? tasksDisplay.map((t) => this._renderItem(t, showChildChip)).join("")
                          : isUnconfigured
                            ? `<div class="empty">Ingen data modtaget endnu.</div>`
                            : `<div class="empty">Ingen åbne forældreopgaver ✓</div>`
                      }
                    </div>
                  </div>
                `
                : ""
            }
            ${this._renderBirthdaysMeetingsStrip(allBirthdays, allMeetings, focus, showChildChip)}
            ${
              showWeekplan
                ? `
                  <div class="panel paper-panel">
                    <div class="panel-head">
                      <span class="panel-title">Ugeplan</span>
                      <button type="button" class="mini-switch" data-action="toggle-tablet-weekplan">
                        ${this._tabletWeekplanOpen ? "Skjul" : "Læs ugeplan"}
                      </button>
                    </div>
                    ${
                      this._tabletWeekplanOpen
                        ? this._renderWeekplanSection(rich.week_plans || {}, visibleChildren, activeFilterName)
                        : ""
                    }
                  </div>
                `
                : ""
            }
            ${
              this._config.show_posts
                ? `
                  <div class="panel paper-panel">
                    <div class="panel-head">
                      <span class="panel-title">Opslag (Stille Indbakke)</span>
                      <span class="pill">${relevantPostsCount} relevante</span>
                    </div>
                    ${this._renderPostsSection(allPosts, showChildChip, data.posts_enabled, isUnconfigured)}
                  </div>
                `
                : ""
            }
          </div>
        </div>
        ${this._renderBottomQuickBar(dismissedFooterHtml, false)}
        ${toastHtml}
      `;
    } else {
      // Standard layout (Papir & Ler flow)
      this._ensureValidTab(showWeekplan);
      const tabButtons = [];
      if (this._config.show_husk) {
        tabButtons.push(
          `<button type="button" class="tab ${this._tab === "active" ? "active" : ""}" role="tab" aria-selected="${this._tab === "active" ? "true" : "false"}" tabindex="${this._tab === "active" ? "0" : "-1"}" data-tab="active">Overblik${activeItemsRaw.length > 0 ? ` <span class="tab-n">${activeItemsRaw.length}</span>` : ""}</button>`,
        );
        tabButtons.push(
          `<button type="button" class="tab ${this._tab === "week" ? "active" : ""}" role="tab" aria-selected="${this._tab === "week" ? "true" : "false"}" tabindex="${this._tab === "week" ? "0" : "-1"}" data-tab="week">Kommende <span class="tab-n">${allHusk.length}</span></button>`,
        );
      }
      if (showWeekplan) {
        tabButtons.push(
          `<button type="button" class="tab ${this._tab === "weekplan" ? "active" : ""}" role="tab" aria-selected="${this._tab === "weekplan" ? "true" : "false"}" tabindex="${this._tab === "weekplan" ? "0" : "-1"}" data-tab="weekplan">Ugeplan</button>`,
        );
      }
      if (this._config.show_parent_tasks) {
        tabButtons.push(
          `<button type="button" class="tab ${this._tab === "tasks" ? "active" : ""}" role="tab" aria-selected="${this._tab === "tasks" ? "true" : "false"}" tabindex="${this._tab === "tasks" ? "0" : "-1"}" data-tab="tasks">Forældre${openTasks > 0 ? ` <span class="tab-n">${openTasks}</span>` : ""}</button>`,
        );
      }
      if (this._config.show_posts) {
        tabButtons.push(
          `<button type="button" class="tab ${this._tab === "posts" ? "active" : ""}" role="tab" aria-selected="${this._tab === "posts" ? "true" : "false"}" tabindex="${this._tab === "posts" ? "0" : "-1"}" data-tab="posts">Opslag${relevantPostsCount > 0 ? ` <span class="tab-n">${relevantPostsCount}</span>` : ""}</button>`,
        );
      }

      const isActiveHeroTab = this._tab === "active" && this._config.show_husk;
      let tabContent = "";
      if (isActiveHeroTab) {
        tabContent = `
          ${this._renderHeroFocusCard(activeItemsRaw, activeItemsDisplay, focus, lessons, showChildChip, isUnconfigured, isDaycareOnly)}
          ${this._renderUgensRadarCard(allHusk, allTasks, focus, showChildChip)}
        `;
      } else if (this._tab === "posts" && this._config.show_posts) {
        tabContent = this._renderPostsSection(allPosts, showChildChip, data.posts_enabled, isUnconfigured);
      } else if (this._tab === "weekplan" && showWeekplan) {
        tabContent = this._renderWeekplanSection(
          rich.week_plans || {},
          visibleChildren,
          activeFilterName,
        );
      } else if (this._tab === "week" && this._config.show_husk) {
        tabContent = this._renderDayGroupedTimeline(weekItemsDisplay, showChildChip, isUnconfigured);
      } else {
        const list = tasksDisplay;
        tabContent =
          tabButtons.length > 0
            ? `<div class="list">${
                list.length > 0
                  ? list.map((i) => this._renderItem(i, showChildChip)).join("")
                  : isUnconfigured
                    ? `<div class="empty">Ingen data modtaget endnu.</div>`
                    : `<div class="empty">Ingen åbne forældreopgaver ✓</div>`
              }</div>`
            : "";
      }

      bodyHtml = `
        ${this._renderCircadianHeader(data, focus, statusBadge, actionBtns, false, isUnconfigured, isDaycareOnly)}
        ${statusBannerHtml}
        ${searchBarHtml}
        ${scannerModalHtml}
        ${searchResultsHtml}
        ${this._renderChildFilterPills(visibleChildren, activeFilterName, focus)}
        ${
          !isActiveHeroTab && !(isUnconfigured && activeItemsRaw.length === 0)
            ? this._renderPackProgress(activeItemsRaw, activeLabel, focus.isWeekendRollover, isDaycareOnly)
            : ""
        }
        ${this._renderTaskSpotlight(allTasks, openTasks)}
        ${this._renderMeetingSpotlight(allMeetings, focus)}
        ${tabContent}
        ${this._renderStatusStrip(visibleChildren, activeFilterName, false, rich.sleep_by_child)}
        ${this._renderScheduleStrip(lessons, activeLabel, showChildChip, layout, rich.week_schedules, targetKids)}
        ${this._renderBirthdaysMeetingsStrip(allBirthdays, allMeetings, focus, showChildChip)}
        ${tabButtons.length > 1 ? `<div class="tabs" role="tablist" aria-label="Visninger">${tabButtons.join("")}</div>` : ""}
        ${this._renderBottomQuickBar(dismissedFooterHtml, false)}
        ${toastHtml}
      `;
    }

    const darkAttr =
      this._hass?.themes?.darkMode === true
        ? "dark"
        : this._hass?.themes?.darkMode === false
          ? "light"
          : "auto";

    this.shadowRoot.innerHTML = `
      ${this._styles()}
      <ha-card class="card-root layout-${esc(layout)}" data-theme="${esc(theme)}" data-mode="${darkAttr}">
        ${bodyHtml}
      </ha-card>
    `;

    this._renderedOnce = true;
    this._bindEvents();
  }

  _bindEvents() {
    if (!this.shadowRoot) return;

    this.shadowRoot.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._tab = btn.getAttribute("data-tab") || "active";
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='goto-tasks']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._tab = "tasks";
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='focus-meetings']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._bmOpen = true;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (id && this._byId?.has(id)) this._toggleTodo(this._byId.get(id));
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='quote']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (!id) return;
        if (this._expanded.has(id)) this._expanded.delete(id);
        else this._expanded.add(id);
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='open-in-weekplan']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (id && this._byId?.has(id)) {
          this._openInWeekplan(this._byId.get(id), this._lastRich, this._lastFocus);
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='dismiss-item']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (id && this._byId?.has(id)) this._dismissItem(this._byId.get(id));
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='undo-dismiss']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (id) this._restoreItem(id);
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='restore-item']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        if (id) this._restoreItem(id);
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-dismissed']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._showDismissed = !this._showDismissed;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='copy-mp']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const box = btn.getAttribute("data-box");
        if (box) this._copyMobilePay(box);
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='refresh']").forEach((btn) => {
      btn.addEventListener("click", () => this._triggerRefresh());
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-search']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._searchOpen = !this._searchOpen;
        if (!this._searchOpen) this._searchQuery = "";
        this._render();
        if (this._searchOpen) {
          const inp = this.shadowRoot.querySelector?.("[data-action='search-input']");
          inp?.focus?.();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='search-input']").forEach((inp) => {
      inp.addEventListener("input", (ev) => {
        const target = ev?.target || inp;
        const pos = typeof target.selectionStart === "number" ? target.selectionStart : null;
        this._searchQuery = String(target.value ?? "");
        this._render();
        const next = this.shadowRoot.querySelector?.("[data-action='search-input']");
        if (next && typeof next.focus === "function") {
          next.focus();
          if (pos !== null && typeof next.setSelectionRange === "function") {
            try {
              next.setSelectionRange(pos, pos);
            } catch (_err) {
              // Ignore selection errors on search inputs
            }
          }
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='clear-search']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._searchQuery = "";
        this._searchOpen = false;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='search-jump-wp']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._weekplanChild = btn.getAttribute("data-child") || "";
        this._weekplanPeriod = btn.getAttribute("data-period") || "current";
        this._highlightQuote = this._searchQuery.trim();
        this._searchOpen = false;
        this._searchQuery = "";
        if (this._config.layout === "wall_tablet") this._tabletWeekplanOpen = true;
        else this._tab = "weekplan";
        this._render();
        this._scrollToSelector("mark.wp-highlight");
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='open-scanner']").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (this._scannerOpen) {
          this._closeScanner();
          return;
        }
        this._scannerOpen = true;
        this._scannerStep = "pick";
        this._scannerError = "";
        this._scannerWarning = "";
        this._scannerChildTouched = false;
        const kids = this._lastChildrenOrder || [];
        this._scannerChild =
          this._config.child_filter ||
          this._selectedChild ||
          (kids.length === 1 ? kids[0].name : "");
        this._render();
        this._scrollToSelector(".scanner-modal");
        const closeBtn = Array.from(
          this.shadowRoot.querySelectorAll("[data-action='close-scanner']"),
        )[0];
        closeBtn?.focus?.();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='close-scanner']").forEach((btn) => {
      btn.addEventListener("click", () => this._closeScanner());
    });

    this.shadowRoot.querySelectorAll("[data-scanner-modal]").forEach((modal) => {
      modal.addEventListener("keydown", (ev) => {
        if (ev?.key === "Escape") {
          ev.preventDefault?.();
          ev.stopPropagation?.();
          this._closeScanner();
          return;
        }
        if (ev?.key === "Tab") {
          const focusables = this._getScannerFocusables(modal);
          if (focusables.length === 0) return;
          const active = this.shadowRoot.activeElement || ev.target;
          const first = focusables[0];
          const last = focusables[focusables.length - 1];
          if (ev.shiftKey) {
            if (active === first || active === modal || !focusables.includes(active)) {
              ev.preventDefault?.();
              last.focus?.();
            }
          } else if (active === last) {
            ev.preventDefault?.();
            first.focus?.();
          }
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='scanner-child']").forEach((sel) => {
      sel.addEventListener("change", (ev) => {
        this._scannerChildTouched = true;
        this._scannerChild = String(ev?.target?.value ?? "");
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='scanner-file']").forEach((inp) => {
      inp.addEventListener("change", (ev) => {
        const file = ev?.target?.files?.[0];
        if (file) this._handleSlipFile(file);
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='scanner-demo-sample']").forEach((btn) => {
      btn.addEventListener("click", () => this._loadDemoSlipDraft());
    });

    this.shadowRoot.querySelectorAll("[data-action='scanner-reset']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._scannerStep = "pick";
        this._scannerError = "";
        this._scannerWarning = "";
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='scanner-add-row']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._scannerDrafts.push({
          include: true,
          title: "",
          date: localTodayIso(),
          type: "husk",
          child: this._effectiveScannerChild(),
          time_place: "",
          quote: "",
          stream: "kid_packing",
        });
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='draft-toggle']").forEach((chk) => {
      chk.addEventListener("change", (ev) => {
        const idx = Number(chk.getAttribute("data-idx"));
        if (Number.isInteger(idx) && this._scannerDrafts[idx]) {
          this._scannerDrafts[idx].include = Boolean(ev?.target?.checked);
          this._render();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='draft-field']").forEach((el) => {
      const handler = (ev) => {
        const idx = Number(el.getAttribute("data-idx"));
        const field = el.getAttribute("data-field");
        if (Number.isInteger(idx) && field && this._scannerDrafts[idx]) {
          this._scannerDrafts[idx][field] = String(ev?.target?.value ?? "");
        }
      };
      el.addEventListener("input", handler);
      el.addEventListener("change", handler);
    });

    this.shadowRoot.querySelectorAll("[data-action='save-draft']").forEach((btn) => {
      btn.addEventListener("click", () => this._saveSlipDrafts());
    });

    this.shadowRoot.querySelectorAll("[data-action='filter-child']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._selectedChild = btn.getAttribute("data-child") || "";
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='select-child']").forEach((el) => {
      const toggleChild = () => {
        const name = el.getAttribute("data-child") || "";
        this._selectedChild =
          this._selectedChild.toLowerCase() === name.toLowerCase() ? "" : name;
        this._render();
      };
      el.addEventListener("click", toggleChild);
      el.addEventListener("keydown", (ev) => {
        if (ev?.key === "Enter" || ev?.key === " " || ev?.key === "Spacebar") {
          ev?.preventDefault?.();
          toggleChild();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-info-posts']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._showInfoPosts = !this._showInfoPosts;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-tablet-week']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._tabletWeekMode = !this._tabletWeekMode;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-tablet-weekplan']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._tabletWeekplanOpen = !this._tabletWeekplanOpen;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-compact-tasks']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._compactTasksOpen = !this._compactTasksOpen;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-radar']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._radarOpen = !this._radarOpen;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-schedule']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._scheduleOpen = !this._isScheduleExpanded(this._config.layout);
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='open-schedule']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._scheduleOpen = true;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='schedule-mode']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-mode");
        if (mode === "day" || mode === "week") {
          this._scheduleMode = mode;
          this._render();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='toggle-bm']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._bmOpen = !this._bmOpen;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='weekplan-period']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-period");
        if (p === "current" || p === "next") {
          this._weekplanPeriod = p;
          this._render();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='weekplan-child']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._weekplanChild = btn.getAttribute("data-child") || "";
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("[data-action='clear-wp-highlight']").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._highlightQuote = "";
        this._render();
      });
    });

    this._bindRovingTabs("[data-tab]", "data-tab");
    this._bindRovingTabs("[data-action='filter-child']", "data-child");
    this._bindRovingTabs("[data-action='schedule-mode']", "data-mode");
    this._bindRovingTabs("[data-action='weekplan-period']", "data-period");
  }

  _getScannerFocusables(modal) {
    if (modal && typeof modal.querySelectorAll === "function") {
      const nodes = Array.from(
        modal.querySelectorAll(
          "button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])",
        ),
      );
      if (nodes.length > 0) return nodes;
    }
    const scannerActions = [
      "close-scanner",
      "scanner-child",
      "scanner-file",
      "scanner-demo-sample",
      "draft-toggle",
      "draft-field",
      "scanner-add-row",
      "scanner-reset",
      "save-draft",
    ];
    const fallback = [];
    for (const act of scannerActions) {
      this.shadowRoot?.querySelectorAll(`[data-action='${act}']`).forEach((el) => {
        if (!el.disabled && el.getAttribute?.("disabled") === null) fallback.push(el);
      });
    }
    return fallback;
  }

  _closeScanner() {
    if (!this._scannerOpen) return;
    this._scannerOpen = false;
    this._scannerStep = "pick";
    this._scannerError = "";
    this._scannerWarning = "";
    this._scannerChildTouched = false;
    this._render();
    const opener = Array.from(
      this.shadowRoot?.querySelectorAll("[data-action='open-scanner']") || [],
    )[0];
    opener?.focus?.();
  }

  _bindRovingTabs(selector, attrName) {
    const tabs = Array.from(this.shadowRoot?.querySelectorAll(selector) || []);
    if (tabs.length <= 1) return;
    tabs.forEach((tab, idx) => {
      tab.addEventListener("keydown", (ev) => {
        const key = ev?.key;
        let nextIdx = -1;
        if (key === "ArrowRight" || key === "ArrowDown") {
          nextIdx = (idx + 1) % tabs.length;
        } else if (key === "ArrowLeft" || key === "ArrowUp") {
          nextIdx = (idx - 1 + tabs.length) % tabs.length;
        } else if (key === "Home") {
          nextIdx = 0;
        } else if (key === "End") {
          nextIdx = tabs.length - 1;
        }
        if (nextIdx < 0) return;
        ev.preventDefault?.();
        const targetVal = tabs[nextIdx].getAttribute(attrName);
        tabs[nextIdx].click();
        const refreshed = Array.from(this.shadowRoot?.querySelectorAll(selector) || []);
        const match =
          refreshed.find((el) => el.getAttribute(attrName) === targetVal) ||
          refreshed[nextIdx];
        match?.focus?.();
      });
    });
  }
}

if (!customElements.get("aula-smart-card")) {
  customElements.define("aula-smart-card", AulaSmartCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "aula-smart-card")) {
  window.customCards.push({
    type: "aula-smart-card",
    name: "Aula Smart (Local)",
    description:
      "Lokal dansk skoletaske-, ugeplan-, skema-, børnestatus- og skoleseddel-oversigt uden cloud-AI.",
    preview: true,
  });
}

console.info(
  `%c AULA-SMART-CARD v${CARD_VERSION} `,
  "background:#2e6f5e;color:#fff;font-weight:700",
);
