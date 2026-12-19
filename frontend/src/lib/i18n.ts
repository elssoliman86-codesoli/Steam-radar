import { AR, AR_PATTERNS } from "./ar";

export type Lang = "en" | "ar";
const KEY = "sr-lang";
let lang: Lang = "en";
const listeners = new Set<(l: Lang) => void>();

export const getLang = (): Lang => lang;
export const locale = () => (lang === "ar" ? "ar-u-nu-latn" : undefined);   // Arabic words, Western digits (prices stay readable)
export const onLang = (fn: (l: Lang) => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };

export function savedLang(): Lang {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "ar" || v === "en") return v;
  } catch { /* storage can be unavailable */ }
  return (navigator.language || "").toLowerCase().startsWith("ar") ? "ar" : "en";
}

/** Translate one string of interface text. Anything unknown (a game's name, a price) stays as it is. */
export function tr(text: string): string {
  const core = text.trim();
  if (!core) return text;
  let out = AR[core];
  if (out === undefined) {
    for (const [re, fn] of AR_PATTERNS) {
      const m = core.match(re);
      if (m) { out = fn(m, tr); break; }
    }
  }
  return out === undefined ? text : text.replace(core, out);
}

// ---- applying the language to what is already on screen, and to everything React draws later
type Rec = { orig: string; shown: string };
const texts = new WeakMap<Text, Rec>();
const attrs = new WeakMap<Element, Record<string, Rec>>();
const ATTRS = ["placeholder", "title", "aria-label"];
let observer: MutationObserver | null = null;

function doText(n: Text) {
  if (n.parentElement?.closest("[data-no-translate]")) return;
  const v = n.nodeValue ?? "";
  const rec = texts.get(n);
  if (rec && v === rec.shown) return;                // our own change
  const t = lang === "ar" ? tr(v) : v;
  if (t !== v) { texts.set(n, { orig: v, shown: t }); n.nodeValue = t; } else texts.delete(n);
}
function doAttr(el: Element, name: string) {
  if (el.closest("[data-no-translate]")) return;
  const v = el.getAttribute(name);
  if (v == null) return;
  const all = attrs.get(el) ?? {};
  const rec = all[name];
  if (rec && v === rec.shown) return;
  const t = lang === "ar" ? tr(v) : v;
  if (t !== v) { all[name] = { orig: v, shown: t }; attrs.set(el, all); el.setAttribute(name, t); } else if (rec) delete all[name];
}
function walk(root: Node) {
  if (root.nodeType === Node.TEXT_NODE) { doText(root as Text); return; }
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  const el = root as Element;
  if (el.closest("[data-no-translate]") || el.tagName === "SCRIPT" || el.tagName === "STYLE") return;
  for (const a of ATTRS) doAttr(el, a);
  for (const c of Array.from(el.childNodes)) walk(c);
}
function restore(root: Node) {
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) {
      const r = texts.get(n as Text);
      if (r && n.nodeValue === r.shown) n.nodeValue = r.orig;
      texts.delete(n as Text);
    } else {
      const all = attrs.get(n as Element);
      if (all) for (const [k, r] of Object.entries(all)) if ((n as Element).getAttribute(k) === r.shown) (n as Element).setAttribute(k, r.orig);
      attrs.delete(n as Element);
    }
  }
}

export function setLang(next: Lang, persist = true) {
  lang = next;
  if (persist) { try { localStorage.setItem(KEY, next); } catch { /* ignore */ } }
  const html = document.documentElement;
  html.lang = next;
  html.dir = next === "ar" ? "rtl" : "ltr";
  observer?.disconnect();
  if (next === "ar") walk(document.body); else restore(document.body);
  document.title = next === "ar" ? "رادار ستيم" : "Steam Radar";
  observer = new MutationObserver((muts) => {
    for (const m of muts) {
      if (m.type === "characterData") doText(m.target as Text);
      else if (m.type === "attributes") doAttr(m.target as Element, m.attributeName!);
      else m.addedNodes.forEach(walk);
    }
  });
  observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  listeners.forEach((f) => f(next));
}
