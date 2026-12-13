/**
 * Real Headless Chromium DOM Geometry & Craft Telemetry Auditor
 * Powers both gate_dom_geometry_v2.py (auditKind="geometry") and gate_craft_v3.py (auditKind="craft").
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function loadPlaywrightCore() {
  const candidates = [
    process.env.PLAYWRIGHT_CORE_PATH,
    "playwright-core",
    "playwright",
  ].filter(Boolean);

  const errors = [];
  for (const modPath of candidates) {
    try {
      return require(modPath);
    } catch (err) {
      errors.push(`${modPath}: ${err.message}`);
    }
  }
  throw new Error(`Unable to load playwright-core. Tried:\n${errors.join("\n")}`);
}

function findLocalChromiumExe() {
  const directCandidates = [
    process.env.PLAYWRIGHT_CHROMIUM_EXE,
  ].filter(Boolean);

  for (const p of directCandidates) {
    if (fs.existsSync(p)) return p;
  }

  const msPlaywrightDir = path.join(process.env.LOCALAPPDATA || "", "ms-playwright");
  if (fs.existsSync(msPlaywrightDir)) {
    const dirs = fs.readdirSync(msPlaywrightDir).filter((d) => d.startsWith("chromium-")).sort().reverse();
    for (const d of dirs) {
      const exe = path.join(msPlaywrightDir, d, "chrome-win64", "chrome.exe");
      if (fs.existsSync(exe)) return exe;
    }
  }
  return null;
}

async function launchBrowser(pw) {
  const launchAttempts = [
    { headless: true, channel: "chrome" },
    { headless: true, channel: "msedge" },
  ];
  const localExe = findLocalChromiumExe();
  if (localExe) {
    launchAttempts.unshift({ headless: true, executablePath: localExe });
  }
  launchAttempts.push({ headless: true });

  const errors = [];
  for (const opts of launchAttempts) {
    try {
      return await pw.chromium.launch({ ...opts, chromiumSandbox: true });
    } catch (err) {
      errors.push(`${JSON.stringify(opts)} => ${err.message}`);
    }
  }
  throw new Error(`Failed to launch Chromium via Playwright:\n${errors.join("\n")}`);
}

function extractExternalResourceUrlsFromCss(cssText) {
  const hits = [];
  if (!cssText) return hits;
  const importRe = /@import\s+(?:url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s;]+))\s*\)|"([^"]*)"|'([^']*)')/gi;
  let m;
  while ((m = importRe.exec(cssText)) !== null) {
    const raw = (m[1] || m[2] || m[3] || m[4] || m[5] || "").trim();
    if (raw && !/^(data:|blob:|file:|#)/i.test(raw) && /^(?:https?:)?\/\//i.test(raw)) {
      hits.push({ kind: "import", url: raw });
    }
  }
  const urlRe = /url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]+))\s*\)/gi;
  while ((m = urlRe.exec(cssText)) !== null) {
    const raw = (m[1] || m[2] || m[3] || "").trim();
    if (raw && !/^(data:|blob:|file:|#)/i.test(raw) && /^(?:https?:)?\/\//i.test(raw)) {
      hits.push({ kind: "url", url: raw });
    }
  }
  return hits;
}

function scanLocalLinkedStylesheets(targetUrl, hrefs) {
  const externalHits = [];
  if (!/^file:\/\//i.test(targetUrl)) return externalHits;
  let baseDir = "";
  try {
    baseDir = path.dirname(fileURLToPath(targetUrl));
  } catch (_err) {
    return externalHits;
  }
  const visited = new Set();

  function walkCssFile(cssPath) {
    const resolved = path.resolve(cssPath);
    if (visited.has(resolved) || !fs.existsSync(resolved)) return;
    visited.add(resolved);
    const cssText = fs.readFileSync(resolved, "utf8");
    for (const h of extractExternalResourceUrlsFromCss(cssText)) {
      externalHits.push({ tag: h.kind === "import" ? "linked-css@import" : "linked-css-url", url: h.url });
    }

    // Follow nested relative @import rules recursively
    const relImportRe = /@import\s+(?:url\(\s*)?["']([^"')\s]+)["']/gi;
    let m;
    while ((m = relImportRe.exec(cssText)) !== null) {
      const ref = m[1].trim();
      if (ref && !/^(https?:|data:|blob:|file:)/i.test(ref) && !ref.startsWith("//")) {
        walkCssFile(path.resolve(path.dirname(resolved), ref));
      }
    }
  }

  for (const rawHref of hrefs) {
    const cleanHref = String(rawHref || "").trim();
    if (!cleanHref || /^(https?:|data:)/i.test(cleanHref)) continue;
    if (/^file:\/\//i.test(cleanHref)) {
      try {
        walkCssFile(fileURLToPath(cleanHref));
      } catch (_err) {
        // Ignore malformed URI
      }
    } else {
      walkCssFile(path.resolve(baseDir, cleanHref.split("?")[0].split("#")[0]));
    }
  }
  return externalHits;
}

function collectDomAuditInPage(options) {
  const { mode, viewportWidth, viewportHeight, stateName = "browse" } = options;

  function parseRgba(colorStr) {
    if (!colorStr || colorStr === "transparent") return { r: 0, g: 0, b: 0, a: 0 };
    const m = colorStr.match(/rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)/i);
    if (!m) return null;
    return {
      r: Number(m[1]),
      g: Number(m[2]),
      b: Number(m[3]),
      a: m[4] === undefined ? 1 : Number(m[4]),
    };
  }

  function compositeOver(fg, bg) {
    const a = fg.a + bg.a * (1 - fg.a);
    if (a <= 0) return { r: 255, g: 255, b: 255, a: 1 };
    return {
      r: (fg.r * fg.a + bg.r * bg.a * (1 - fg.a)) / a,
      g: (fg.g * fg.a + bg.g * bg.a * (1 - fg.a)) / a,
      b: (fg.b * fg.a + bg.b * bg.a * (1 - fg.a)) / a,
      a,
    };
  }

  function relLuminance(c) {
    const toLin = (v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * toLin(c.r) + 0.7152 * toLin(c.g) + 0.0722 * toLin(c.b);
  }

  function contrastRatio(c1, c2) {
    const l1 = relLuminance(c1);
    const l2 = relLuminance(c2);
    const hi = Math.max(l1, l2);
    const lo = Math.min(l1, l2);
    return (hi + 0.05) / (lo + 0.05);
  }

  function isVisible(el, cs, rect) {
    if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) === 0) return false;
    if (rect.width <= 0.5 || rect.height <= 0.5) return false;
    if (rect.width <= 2 && rect.height <= 2 && (cs.overflow === "hidden" || cs.clipPath === "inset(50%)")) {
      return false;
    }
    return true;
  }

  function isEffectivelyVisibleWithAncestors(el) {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      if (cur.hidden) return false;
      const cs = getComputedStyle(cur);
      if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) <= 0.05) {
        return false;
      }
      cur = cur.parentElement;
    }
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return isVisible(el, cs, r);
  }

  function effectiveBg(el) {
    const layers = [];
    let hasMediaBackdrop = false;
    let mediaBackdropNode = null;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const cs = getComputedStyle(cur);
      if (cs.backgroundImage && cs.backgroundImage !== "none" && /url\(/i.test(cs.backgroundImage)) {
        hasMediaBackdrop = true;
        if (!mediaBackdropNode) mediaBackdropNode = cur;
      }
      const bg = parseRgba(cs.backgroundColor);
      if (bg && bg.a > 0) {
        layers.push(bg);
      }
      if (bg && bg.a >= 0.99) break;
      cur = cur.parentElement;
    }
    let acc = { r: 255, g: 255, b: 255, a: 1 };
    for (let i = layers.length - 1; i >= 0; i--) {
      acc = compositeOver(layers[i], acc);
    }
    return {
      color: acc,
      hasMediaBackdrop,
      mediaBackdropNode,
    };
  }

  // [A12] True W3C CSS Stacking Context & Containment paint-order comparator:
  // Recognizes positioned z-index, opacity, transform/scale/rotate/translate, filter/backdrop-filter,
  // perspective, clip-path, mask, isolation, mix-blend-mode, contain (layout/paint/strict/content),
  // content-visibility (auto/hidden), container-type (size/inline-size), and will-change!
  function createsStackingContext(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el === document.documentElement) return true;
    const cs = getComputedStyle(el);
    const pos = cs.position || "static";
    const rawZ = parseInt(cs.zIndex, 10);
    const hasIntZ = cs.zIndex !== undefined && cs.zIndex !== "auto" && cs.zIndex !== "" && Number.isFinite(rawZ);
    if ((pos === "relative" || pos === "absolute") && hasIntZ) return true;
    if (pos === "fixed" || pos === "sticky") return true;
    if (el.parentElement) {
      const pd = getComputedStyle(el.parentElement).display || "";
      if ((pd.includes("flex") || pd.includes("grid")) && hasIntZ) return true;
    }
    const op = parseFloat(cs.opacity);
    if (Number.isFinite(op) && op < 1) return true;
    for (const prop of [
      "transform",
      "scale",
      "rotate",
      "translate",
      "filter",
      "backdropFilter",
      "webkitBackdropFilter",
      "perspective",
      "clipPath",
      "mask",
      "maskImage",
      "webkitMaskImage",
      "maskBorder",
    ]) {
      const val = cs[prop];
      if (val && val !== "none") return true;
    }
    if (cs.isolation === "isolate") return true;
    if (cs.mixBlendMode && cs.mixBlendMode !== "normal") return true;
    if (cs.contain && /\b(layout|paint|strict|content)\b/i.test(cs.contain)) return true;
    if (cs.contentVisibility && /\b(auto|hidden)\b/i.test(cs.contentVisibility)) return true;
    if (cs.containerType && /\b(size|inline-size)\b/i.test(cs.containerType)) return true;
    if (
      cs.willChange &&
      /\b(opacity|transform|scale|rotate|translate|filter|backdrop-filter|-webkit-backdrop-filter|perspective|clip-path|mask|mask-image|isolation|mix-blend-mode|z-index|position|contain|content-visibility)\b/i.test(
        cs.willChange
      )
    ) {
      return true;
    }
    if (cs.webkitOverflowScrolling === "touch") return true;
    return false;
  }

  function stackingContextChain(el) {
    const chain = [];
    let cur = el;
    while (cur && cur.nodeType === 1) {
      if (createsStackingContext(cur)) {
        chain.push(cur);
      }
      cur = cur.parentElement;
    }
    if (chain[chain.length - 1] !== document.documentElement && document.documentElement) {
      chain.push(document.documentElement);
    }
    return chain.reverse();
  }

  function paintStepInContext(node, contextRoot) {
    if (node === contextRoot) {
      // Context root's own background/borders paint first inside its stacking context
      return { tier: 0, z: 0 };
    }
    if (createsStackingContext(node)) {
      const cs = getComputedStyle(node);
      const pos = cs.position || "static";
      let isFlexOrGridItem = false;
      if (node.parentElement) {
        const pd = getComputedStyle(node.parentElement).display || "";
        isFlexOrGridItem = pd.includes("flex") || pd.includes("grid");
      }
      // z-index only applies to positioned elements and flex/grid items; non-positioned stacking contexts
      // (e.g. contain:paint, opacity<1, transform) paint at z-level 0 (tier 5)!
      const rawZ = parseInt(cs.zIndex, 10);
      const z =
        (pos !== "static" || isFlexOrGridItem) && cs.zIndex !== "auto" && Number.isFinite(rawZ) ? rawZ : 0;
      if (z < 0) return { tier: 1, z };
      if (z > 0) return { tier: 6, z };
      return { tier: 5, z: 0 };
    }
    // Non-stacking-context descendant inside contextRoot: check if node or any intermediate
    // ancestor below contextRoot is positioned (z-index: auto -> paints at tier 5)
    let cur = node;
    while (cur && cur !== contextRoot && cur.nodeType === 1) {
      const cs = getComputedStyle(cur);
      if ((cs.position || "static") !== "static") {
        return { tier: 5, z: 0 };
      }
      cur = cur.parentElement;
    }
    return { tier: 3, z: 0 };
  }

  function comparePaintOrder(a, b) {
    if (a === b) return 0;
    const scA = stackingContextChain(a);
    const scB = stackingContextChain(b);
    let idx = 0;
    while (idx + 1 < scA.length && idx + 1 < scB.length && scA[idx + 1] === scB[idx + 1]) {
      idx += 1;
    }
    const commonSC = scA[idx];
    const repA = idx + 1 < scA.length ? scA[idx + 1] : a;
    const repB = idx + 1 < scB.length ? scB[idx + 1] : b;
    if (repA === repB) {
      if (a.contains(b)) return -1;
      if (b.contains(a)) return 1;
      return 0;
    }
    const stepA = paintStepInContext(repA, commonSC);
    const stepB = paintStepInContext(repB, commonSC);
    if (stepA.tier !== stepB.tier) return stepA.tier - stepB.tier;
    if (stepA.z !== stepB.z) return stepA.z - stepB.z;
    const posMask = repA.compareDocumentPosition(repB);
    if (posMask & Node.DOCUMENT_POSITION_FOLLOWING) return -1;
    if (posMask & Node.DOCUMENT_POSITION_PRECEDING) return 1;
    return 0;
  }

  function hasDirectAncestorProtectionAboveMedia(textEl, mediaEl) {
    let cur = textEl;
    while (cur && cur.nodeType === 1) {
      const cs = getComputedStyle(cur);
      if (cur === mediaEl) {
        // Multi-background on the same element: gradient painted above url() only if gradient precedes url()
        const bgImg = cs.backgroundImage || "";
        const gIdx = bgImg.search(/gradient\(/i);
        const uIdx = bgImg.search(/url\(/i);
        if (gIdx >= 0 && (uIdx < 0 || gIdx < uIdx)) return true;
        if (cs.backdropFilter && cs.backdropFilter !== "none") return true;
        break;
      }
      if (mediaEl && cur.contains(mediaEl)) {
        break;
      }
      if (cs.backdropFilter && cs.backdropFilter !== "none") return true;
      if (cs.backgroundImage && /gradient\(/i.test(cs.backgroundImage)) return true;
      const bg = parseRgba(cs.backgroundColor);
      if (bg && bg.a >= 0.45 && cur !== document.body && cur !== document.documentElement) return true;
      cur = cur.parentElement;
    }
    return false;
  }

  function hasHorizScrollAncestor(el) {
    let cur = el.parentElement;
    while (cur && cur !== document.documentElement) {
      const cs = getComputedStyle(cur);
      if (cs.overflowX === "auto" || cs.overflowX === "scroll") return true;
      cur = cur.parentElement;
    }
    return false;
  }

  function findClippingAncestor(el, glyphLeft, glyphRight) {
    let cur = el.parentElement;
    while (cur && cur !== document.documentElement) {
      if (cur.dataset && cur.dataset.allowClip === "true") return null;
      const ccs = getComputedStyle(cur);
      if (ccs.overflowX === "auto" || ccs.overflowX === "scroll") return null;
      if (
        ccs.overflowX === "hidden" ||
        ccs.overflowX === "clip" ||
        ccs.overflow === "hidden" ||
        ccs.overflow === "clip"
      ) {
        const cr = cur.getBoundingClientRect();
        const bLeft = parseFloat(ccs.borderLeftWidth) || 0;
        const bRight = parseFloat(ccs.borderRightWidth) || 0;
        const clipLeft = cr.left + bLeft;
        const clipRight = cr.right - bRight;
        if (glyphRight > clipRight + 2 || glyphLeft < clipLeft - 2) {
          return {
            ancestor: describeEl(cur),
            clipLeft: Math.round(clipLeft),
            clipRight: Math.round(clipRight),
            glyphLeft: Math.round(glyphLeft),
            glyphRight: Math.round(glyphRight),
            overflowPx: Math.round(Math.max(glyphRight - clipRight, clipLeft - glyphLeft)),
          };
        }
      }
      cur = cur.parentElement;
    }
    return null;
  }

  function maxBorderRadius(cs) {
    return Math.max(
      parseFloat(cs.borderTopLeftRadius) || 0,
      parseFloat(cs.borderTopRightRadius) || 0,
      parseFloat(cs.borderBottomLeftRadius) || 0,
      parseFloat(cs.borderBottomRightRadius) || 0
    );
  }

  function hasVisibleBorderOnSide(cs, side) {
    const w = parseFloat(cs[`border${side}Width`]) || 0;
    const style = cs[`border${side}Style`];
    const col = parseRgba(cs[`border${side}Color`]);
    return w >= 0.5 && style !== "none" && style !== "hidden" && col && col.a > 0.01;
  }

  function hasBoxShadow(cs) {
    return Boolean(cs.boxShadow && cs.boxShadow !== "none");
  }

  function describeEl(el) {
    const id = el.id ? `#${el.id}` : "";
    const cls =
      typeof el.className === "string" && el.className.trim()
        ? "." + el.className.trim().split(/\s+/).slice(0, 3).join(".")
        : "";
    return `${el.tagName.toLowerCase()}${id}${cls}`;
  }

  function hasPositiveStageContent(container) {
    if (!container || container.closest("[data-anti-pattern='true']")) return false;
    if (!isEffectivelyVisibleWithAncestors(container)) return false;
    const DEFS_LIKE = "defs, symbol, clipPath, mask, pattern, marker";
    for (const node of [container, ...container.querySelectorAll("*")]) {
      if (node.closest("[data-anti-pattern='true']")) continue;
      if (!isEffectivelyVisibleWithAncestors(node)) continue;
      const tag = node.tagName.toLowerCase();
      if (["img", "picture", "video", "canvas", "table", "button", "input", "select", "textarea"].includes(tag)) {
        return true;
      }
      if (tag === "svg") {
        for (const prim of node.querySelectorAll("path, circle, line, polygon, polyline, rect, ellipse")) {
          if (!prim.closest(DEFS_LIKE) && isEffectivelyVisibleWithAncestors(prim)) return true;
        }
      }
      const hasDirectText = [...node.childNodes].some(
        (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0
      );
      if (hasDirectText) return true;
    }
    return false;
  }

  const root = document.body;
  const visibleTextParts = [];
  const docDensity = document.documentElement.dataset.density || document.body.dataset.density || "standard";
  const rawDocMinRatio = parseFloat(
    document.documentElement.dataset.minStageRatio || document.body.dataset.minStageRatio || "0"
  );
  const docRecipeId = [
    document.documentElement.dataset.recipeId,
    document.body.dataset.recipeId,
    document.documentElement.dataset.archetypeId,
    document.body.dataset.archetypeId,
    document.title,
    location.href,
  ]
    .filter(Boolean)
    .join(" ");
  const declMinRatio = Number.isFinite(rawDocMinRatio) && rawDocMinRatio > 0 ? rawDocMinRatio : 0;
  const recipeMinRatio =
    /UI_REC_02|UI_REC_05|APP_DARK_TELEMETRY_OSCILLOSCOPE|APP_FRAMELESS_STUDIO_HUD/i.test(docRecipeId) ? 0.7 : 0;
  // [A20]: Apply maximum of document declaration and recipe floor so 0.65 never downgrades UI_REC_02's 0.70 floor
  const docMinStageRatio = Math.max(declMinRatio, recipeMinRatio);

  const overflows = [];
  if (document.documentElement.scrollWidth > viewportWidth + 2) {
    overflows.push({
      type: "document_horizontal_overflow",
      scrollWidth: document.documentElement.scrollWidth,
      viewportWidth,
    });
  }

  // 1. Primary stage measurement ([A9]: exclude hidden & [data-anti-pattern] descendants)
  const stageEl = document.querySelector(
    "#result-stage, [data-primary-stage='true'], [data-primary-stage], #stage-root"
  );
  const shellEl = document.querySelector("#app-shell, [data-app-shell]");
  let primaryStage = {
    found: false,
    selector: null,
    widthRatio: null,
    areaRatio: null,
    visibleAreaRatio: null,
    populated: false,
  };
  if (stageEl && !stageEl.closest("[data-anti-pattern='true']")) {
    const sr = stageEl.getBoundingClientRect();
    const denomRect = shellEl
      ? shellEl.getBoundingClientRect()
      : { width: viewportWidth, height: viewportHeight };
    const denomW = Math.max(denomRect.width, viewportWidth, 1);
    const denomH = Math.max(Math.min(denomRect.height, viewportHeight), 1);
    const visW = Math.max(0, Math.min(sr.right, viewportWidth) - Math.max(sr.left, 0));
    const visH = Math.max(0, Math.min(sr.bottom, viewportHeight) - Math.max(sr.top, 0));
    const visibleAreaRatio = (visW * visH) / Math.max(viewportWidth * viewportHeight, 1);
    const clampedH = Math.min(sr.height, denomH);
    const populated = sr.height >= 120 && hasPositiveStageContent(stageEl);
    primaryStage = {
      found: true,
      selector: describeEl(stageEl),
      width: Math.round(sr.width * 10) / 10,
      height: Math.round(sr.height * 10) / 10,
      visibleWidth: Math.round(visW * 10) / 10,
      visibleHeight: Math.round(visH * 10) / 10,
      denomWidth: Math.round(denomW * 10) / 10,
      widthRatio: Math.round((sr.width / denomW) * 10000) / 10000,
      areaRatio: Math.round(((sr.width * clampedH) / (denomW * denomH)) * 10000) / 10000,
      visibleAreaRatio: Math.round(visibleAreaRatio * 10000) / 10000,
      populated,
    };
  }

  // 1d. Anti-pattern fixture area & media/scrim layers ([A12]: include painted CSS background-image elements)
  const antiPatternRoots = [...document.querySelectorAll("[data-anti-pattern='true']")].filter(
    (el) => !el.parentElement || !el.parentElement.closest("[data-anti-pattern='true']")
  );
  let antiPatternVisArea = 0;
  for (const ap of antiPatternRoots) {
    const ar = ap.getBoundingClientRect();
    const csAp = getComputedStyle(ap);
    if (!isVisible(ap, csAp, ar)) continue;
    const aw = Math.max(0, Math.min(ar.right, viewportWidth) - Math.max(ar.left, 0));
    const ah = Math.max(0, Math.min(ar.bottom, viewportHeight) - Math.max(ar.top, 0));
    antiPatternVisArea += aw * ah;
  }
  const antiPatternAreaRatio = Math.min(
    1,
    Math.round((antiPatternVisArea / Math.max(viewportWidth * viewportHeight, 1)) * 10000) / 10000
  );

  const visibleMediaRects = [];
  for (const candEl of [document.documentElement, root, ...root.querySelectorAll("*")]) {
    if (candEl.closest && candEl.closest("[data-anti-pattern='true']")) continue;
    if (!isEffectivelyVisibleWithAncestors(candEl)) continue;
    const mcs = getComputedStyle(candEl);
    const mr = candEl.getBoundingClientRect();
    if (mr.width < 24 || mr.height < 24) continue;
    const tag = candEl.tagName.toLowerCase();
    const isMediaTag = tag === "img" || tag === "picture" || tag === "video";
    const hasCssUrlImage = Boolean(mcs.backgroundImage && mcs.backgroundImage !== "none" && /url\(/i.test(mcs.backgroundImage));
    if (isMediaTag || hasCssUrlImage) {
      visibleMediaRects.push({
        el: candEl,
        rect: mr,
        desc: hasCssUrlImage && !isMediaTag ? `${describeEl(candEl)}[bg-url]` : describeEl(candEl),
      });
    }
  }

  const visibleScrimRects = [];
  for (const scEl of root.querySelectorAll("*")) {
    if (scEl.closest("[data-anti-pattern='true']")) continue;
    if (!isEffectivelyVisibleWithAncestors(scEl)) continue;
    const scs = getComputedStyle(scEl);
    const sr = scEl.getBoundingClientRect();
    const hasGrad = Boolean(scs.backgroundImage && /gradient\(/i.test(scs.backgroundImage));
    const hasBlur = Boolean(scs.backdropFilter && scs.backdropFilter !== "none");
    const scBg = parseRgba(scs.backgroundColor);
    const hasVeilBg = Boolean(scBg && scBg.a >= 0.35);
    const isScrimLike =
      hasGrad ||
      hasBlur ||
      (hasVeilBg &&
        (scs.position === "absolute" ||
          scs.position === "fixed" ||
          /veil|scrim|overlay|mask/i.test(String(scEl.className || ""))));
    if (isScrimLike) {
      visibleScrimRects.push({ el: scEl, rect: sr });
    }
  }

  function rectsOverlapEnough(a, b, minPx = 8) {
    const ix = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const iy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return ix >= minPx && iy >= minPx;
  }

  // 1b. WeChat inline-CSS & 677px container width inspection
  const styleTagCount = [...document.querySelectorAll("style")].filter(
    (s) => (s.textContent || "").trim().length > 0
  ).length;
  const externalStylesheetCount = document.querySelectorAll('link[rel="stylesheet"]').length;
  const wechatRootEl =
    document.querySelector("[data-wechat-root], article, main, body > section, body > div") || root;
  const wechatRect = wechatRootEl.getBoundingClientRect();
  const wechatCheck = {
    containerSelector: describeEl(wechatRootEl),
    containerWidthPx: Math.round(wechatRect.width * 10) / 10,
    styleTagCount,
    externalStylesheetCount,
    hasInlineStyleAttr: Boolean(wechatRootEl.getAttribute("style")),
  };

  // 1c. Inspector / stage drawer presence & viewport-clamped visibility (A4/A9)
  const DRAWER_SEL =
    "#inspector-drawer, [data-inspector-drawer], [data-stage-drawer], aside.inspector, aside[data-open], aside[class*='drawer'], div[class*='drawer'][data-open]:not([class*='backdrop']):not([class*='mask'])";
  const primaryDrawerEl = document.querySelector(DRAWER_SEL);
  const fallbackDialogEl = [...document.querySelectorAll("[role='dialog']")].find((el) => {
    const r = el.getBoundingClientRect();
    return isEffectivelyVisibleWithAncestors(el) && r.width > 1 && r.height > 1;
  });
  const drawerEl = primaryDrawerEl || fallbackDialogEl || null;
  let inspectorDrawer = {
    exists: false,
    selector: null,
    visible: false,
    visibleWidth: 0,
    visibleHeight: 0,
  };
  if (drawerEl) {
    const dr = drawerEl.getBoundingClientRect();
    const dVisW = Math.max(0, Math.min(dr.right, viewportWidth) - Math.max(dr.left, 0));
    const dVisH = Math.max(0, Math.min(dr.bottom, viewportHeight) - Math.max(dr.top, 0));
    const dVisible = isEffectivelyVisibleWithAncestors(drawerEl) && dVisW >= 180 && dVisH >= 120;
    inspectorDrawer = {
      exists: true,
      selector: describeEl(drawerEl),
      visible: dVisible,
      visibleWidth: Math.round(dVisW * 10) / 10,
      visibleHeight: Math.round(dVisH * 10) / 10,
    };
    // [A9]: At mobile widths (<1024px) in inspect state, when #result-stage is hidden by a full-screen inspector sheet,
    // measure the visible inspector sheet itself as the active primary stage (>=120px height + visible positive content)!
    if (
      viewportWidth < 1024 &&
      stateName === "inspect" &&
      dVisible &&
      primaryStage.found &&
      (!isEffectivelyVisibleWithAncestors(stageEl) || (primaryStage.height || 0) < 120)
    ) {
      const sheetPopulated = dr.height >= 120 && hasPositiveStageContent(drawerEl);
      primaryStage = {
        found: true,
        selector: describeEl(drawerEl),
        activeStageRole: "mobile_inspector_sheet",
        width: Math.round(dr.width * 10) / 10,
        height: Math.round(dr.height * 10) / 10,
        visibleWidth: Math.round(dVisW * 10) / 10,
        visibleHeight: Math.round(dVisH * 10) / 10,
        denomWidth: viewportWidth,
        widthRatio: Math.round((dr.width / Math.max(viewportWidth, 1)) * 10000) / 10000,
        areaRatio: Math.round(((dVisW * dVisH) / Math.max(viewportWidth * viewportHeight, 1)) * 10000) / 10000,
        visibleAreaRatio: Math.round(((dVisW * dVisH) / Math.max(viewportWidth * viewportHeight, 1)) * 10000) / 10000,
        populated: sheetPopulated,
      };
    }
  }

  // 2. Walk visible DOM for typography, contrast, clipping, overlaps, and card walls
  const fontChecks = [];
  const cornerTelemetrySeen = new Set();
  const cornerTelemetryElements = [];
  const contrastFailures = [];
  const unverifiedMediaContrast = [];
  const textRects = [];
  const cardWallFindings = [];
  const pillViolations = [];
  let explicitAiCardCount = 0;
  let positiveVisibleCount = 0;

  const HANDWRITING_RE = /\b(cursive|fantasy|brush|script|kaiti|xingkai|caoshu|comic|pacifico|caveat|dancing\s+script)\b|楷体|行楷|草书|手写/i;
  const COMPACT_SELECTOR = "td, th, .meta-compact, kbd, nav a, [role='tab']";
  const measureCanvas = document.createElement("canvas");
  const measureCtx = measureCanvas.getContext("2d");

  function measureTextWidthPx(text, cs) {
    if (!measureCtx || !text) return 0;
    measureCtx.font = `${cs.fontStyle || "normal"} ${cs.fontWeight || "400"} ${cs.fontSize || "16px"} ${cs.fontFamily || "sans-serif"}`;
    const baseW = measureCtx.measureText(text).width;
    const ls = parseFloat(cs.letterSpacing);
    const extra = Number.isFinite(ls) && ls > 0 ? ls * Math.max(text.length - 1, 0) : 0;
    return baseW + extra;
  }

  const allElements = [root, ...root.querySelectorAll("*")];
  for (const el of allElements) {
    if (!isEffectivelyVisibleWithAncestors(el)) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();

    const inAntiPattern = Boolean(el.closest("[data-anti-pattern='true']"));

    if (!inAntiPattern && el.dataset.cardRole === "ai-card") {
      explicitAiCardCount += 1;
    }

    if (
      !inAntiPattern &&
      el !== root &&
      el.dataset.bleed !== "true" &&
      el.dataset.allowClip !== "true" &&
      !hasHorizScrollAncestor(el)
    ) {
      const clipAnc = findClippingAncestor(el, r.left, r.right);
      if (!clipAnc && (r.right > viewportWidth + 2 || r.left < -2)) {
        overflows.push({
          type: "viewport_horizontal_clip",
          el: describeEl(el),
          text: (el.innerText || "").trim().slice(0, 40),
          rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
        });
      }
    }

    if (
      !inAntiPattern &&
      (el.tagName === "INPUT" || el.tagName === "TEXTAREA") &&
      el.dataset.allowClip !== "true"
    ) {
      const ph = (el.getAttribute("placeholder") || "").trim();
      if (ph.length > 0 && el.clientWidth > 20) {
        const padL = parseFloat(cs.paddingLeft) || 0;
        const padR = parseFloat(cs.paddingRight) || 0;
        const searchReserve = el.tagName === "INPUT" && (el.type || "").toLowerCase() === "search" ? 16 : 0;
        const usableW = el.clientWidth - padL - padR - searchReserve;
        if (usableW > 0) {
          let measuredW = 0;
          if (el.tagName === "INPUT" || cs.whiteSpace === "nowrap" || cs.whiteSpace === "pre") {
            measuredW = measureTextWidthPx(ph, cs);
          } else {
            const runs = ph.match(/[^\s\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]+/g) || [];
            measuredW = Math.max(...runs.map((tok) => measureTextWidthPx(tok, cs)), 0);
          }
          if (measuredW > usableW + 2) {
            overflows.push({
              type: "placeholder_clip",
              el: describeEl(el),
              text: ph.slice(0, 40),
              measuredW: Math.round(measuredW),
              usableW: Math.round(usableW),
            });
          }
        }
      }
    }

    const directTextNodes = [...el.childNodes].filter(
      (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0
    );
    if (directTextNodes.length > 0) {
      const fullDirectText = directTextNodes.map((n) => n.textContent.trim()).join(" ");
      const sampleText = fullDirectText.slice(0, 50);
      if (!inAntiPattern) {
        visibleTextParts.push(fullDirectText);
      }

      let glyphLeft = r.left;
      let glyphRight = r.right;
      const localGlyphRects = [];
      for (const tn of directTextNodes) {
        const range = document.createRange();
        range.selectNodeContents(tn);
        for (const tr of range.getClientRects()) {
          if (tr.width > 1 && tr.height > 1) {
            localGlyphRects.push({
              el,
              desc: describeEl(el),
              text: tn.textContent.trim().slice(0, 35),
              left: tr.left,
              top: tr.top,
              right: tr.right,
              bottom: tr.bottom,
            });
            glyphLeft = Math.min(glyphLeft, tr.left);
            glyphRight = Math.max(glyphRight, tr.right);
          }
        }
      }

      if (!inAntiPattern) {
        positiveVisibleCount += 1;
        const fontSize = parseFloat(cs.fontSize) || 0;
        const fontWeight = parseInt(cs.fontWeight, 10) || 400;
        const isCompactAllowed = Boolean(el.closest(COMPACT_SELECTOR));
        const cornerHost = el.closest("[data-corner-telemetry='true'], .corner-telemetry");
        const isCornerTelemetry = Boolean(cornerHost);
        const isCaption = Boolean(el.closest("figcaption, .caption, small, time, .meta-compact, kbd"));
        const isHandwriting = HANDWRITING_RE.test(cs.fontFamily || "");

        if (cornerHost && !cornerTelemetrySeen.has(cornerHost)) {
          cornerTelemetrySeen.add(cornerHost);
          const ctText = (cornerHost.innerText || "").trim();
          cornerTelemetryElements.push({
            el: describeEl(cornerHost),
            text: ctText.slice(0, 60),
            charCount: ctText.length,
            fontSizePx: Math.round(fontSize * 100) / 100,
          });
        }

        fontChecks.push({
          el: describeEl(el),
          tag: el.tagName.toLowerCase(),
          text: sampleText,
          fontSizePx: Math.round(fontSize * 100) / 100,
          fontFamily: cs.fontFamily,
          isCompactAllowed,
          isCornerTelemetry,
          isCaption,
          isHandwriting,
        });

        const ox = cs.overflowX;
        const oy = cs.overflowY;
        const allowClip = el.dataset.allowClip === "true" || Boolean(el.closest("[data-allow-clip='true']"));
        if (!allowClip && !hasHorizScrollAncestor(el)) {
          if (ox !== "auto" && ox !== "scroll" && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2) {
            overflows.push({
              type: "text_scrollWidth_clip",
              el: describeEl(el),
              text: sampleText,
              scrollW: el.scrollWidth,
              clientW: el.clientWidth,
            });
          } else {
            const ancClip = findClippingAncestor(el, glyphLeft, glyphRight);
            if (ancClip) {
              overflows.push({
                type: "ancestor_horizontal_clip",
                el: describeEl(el),
                ancestor: ancClip.ancestor,
                text: sampleText,
                overflowPx: ancClip.overflowPx,
                glyphRight: ancClip.glyphRight,
                clipRight: ancClip.clipRight,
              });
            }
          }
          if ((oy === "hidden" || oy === "clip") && el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 3) {
            overflows.push({
              type: "text_scrollHeight_clip",
              el: describeEl(el),
              text: sampleText,
              scrollH: el.scrollHeight,
              clientH: el.clientHeight,
            });
          }
        }

        // [A12] Evaluate the TOPMOST media layer beneath each text run in paint order,
        // requiring scrim/backing strictly BETWEEN that topmost image and the text glyphs!
        const fgColor = parseRgba(cs.color);
        const bgInfo = effectiveBg(el);
        const mediaCandidatesBehind = visibleMediaRects.filter(
          (m) => m.el !== el && !el.contains(m.el) && rectsOverlapEnough(r, m.rect) && comparePaintOrder(m.el, el) <= 0
        );
        if (
          bgInfo.mediaBackdropNode &&
          !mediaCandidatesBehind.some((m) => m.el === bgInfo.mediaBackdropNode)
        ) {
          mediaCandidatesBehind.push({
            el: bgInfo.mediaBackdropNode,
            rect: bgInfo.mediaBackdropNode.getBoundingClientRect(),
            desc: `${describeEl(bgInfo.mediaBackdropNode)}[bg-url]`,
          });
        }
        let topmostMediaBehind = null;
        for (const candM of mediaCandidatesBehind) {
          if (!topmostMediaBehind) {
            topmostMediaBehind = candM;
          } else {
            const cmp = comparePaintOrder(candM.el, topmostMediaBehind.el);
            if (
              cmp > 0 ||
              (cmp === 0 &&
                Boolean(topmostMediaBehind.el.compareDocumentPosition(candM.el) & Node.DOCUMENT_POSITION_FOLLOWING))
            ) {
              topmostMediaBehind = candM;
            }
          }
        }
        const mediaSourceEl = topmostMediaBehind ? topmostMediaBehind.el : null;
        const overRealMedia = Boolean(mediaSourceEl);
        const insideMedia = Boolean(el.closest("[data-over-media='true']"));

        if (overRealMedia) {
          const hasTextShadow = Boolean(cs.textShadow && cs.textShadow !== "none");
          const hasAncProt = hasDirectAncestorProtectionAboveMedia(el, mediaSourceEl);
          const hasBetweenScrim = visibleScrimRects.some(
            (s) =>
              s.el !== el &&
              s.el !== mediaSourceEl &&
              !el.contains(s.el) &&
              rectsOverlapEnough(r, s.rect) &&
              comparePaintOrder(mediaSourceEl, s.el) < 0 &&
              comparePaintOrder(s.el, el) <= 0
          );
          const isProtected = Boolean(hasTextShadow || hasAncProt || hasBetweenScrim);
          unverifiedMediaContrast.push({
            el: describeEl(el),
            text: sampleText,
            media: topmostMediaBehind ? topmostMediaBehind.desc : "css-background-image",
            protected: isProtected,
          });
        } else if (fgColor && !insideMedia) {
          const effectiveFg = fgColor.a < 1 ? compositeOver(fgColor, bgInfo.color) : fgColor;
          const ratio = contrastRatio(effectiveFg, bgInfo.color);
          const isLarge = fontSize >= 24 || (fontSize >= 18.66 && fontWeight >= 700);
          const threshold = isLarge ? 3.0 : 4.5;
          if (ratio + 0.05 < threshold) {
            contrastFailures.push({
              el: describeEl(el),
              text: sampleText,
              ratio: Math.round(ratio * 100) / 100,
              required: threshold,
              fg: cs.color,
              bg: `rgb(${Math.round(bgInfo.color.r)}, ${Math.round(bgInfo.color.g)}, ${Math.round(bgInfo.color.b)})`,
            });
          }
        }

        if (el.dataset.overlapIgnore !== "true") {
          for (const gr of localGlyphRects) {
            textRects.push(gr);
          }
        }
      }
    }

    if (inAntiPattern) continue;

    // 3. Untagged >=3 equal-width sibling rounded/bordered/shadowed card-wall detector
    const children = [...el.children].filter((ch) => {
      if (["SCRIPT", "STYLE", "TEMPLATE", "TR", "THEAD", "TBODY", "TFOOT", "OPTION"].includes(ch.tagName)) {
        return false;
      }
      const ccs = getComputedStyle(ch);
      const cr = ch.getBoundingClientRect();
      return isVisible(ch, ccs, cr) && cr.width >= 90 && cr.height >= 50;
    });

    if (children.length >= 3) {
      const parentBg = effectiveBg(el).color;
      const styledCardSiblings = [];
      for (const ch of children) {
        const ccs = getComputedStyle(ch);
        const cr = ch.getBoundingClientRect();
        const rad = maxBorderRadius(ccs);
        const shadow = hasBoxShadow(ccs);
        const all4Borders =
          hasVisibleBorderOnSide(ccs, "Top") &&
          hasVisibleBorderOnSide(ccs, "Right") &&
          hasVisibleBorderOnSide(ccs, "Bottom") &&
          hasVisibleBorderOnSide(ccs, "Left");
        const chBg = parseRgba(ccs.backgroundColor);
        const distinctBg =
          chBg &&
          chBg.a > 0.2 &&
          Math.abs(chBg.r - parentBg.r) + Math.abs(chBg.g - parentBg.g) + Math.abs(chBg.b - parentBg.b) > 12;

        const hasCardChrome =
          shadow ||
          (rad >= 6 && (all4Borders || distinctBg)) ||
          (rad >= 4 && all4Borders && distinctBg);

        if (hasCardChrome) {
          styledCardSiblings.push({
            desc: describeEl(ch),
            left: cr.left,
            top: cr.top,
            right: cr.right,
            bottom: cr.bottom,
            width: cr.width,
            height: cr.height,
            radius: rad,
            shadow,
            all4Borders,
            distinctBg: Boolean(distinctBg),
          });
        }
      }

      if (styledCardSiblings.length >= 3) {
        const rows = [];
        for (const item of styledCardSiblings) {
          let placed = false;
          for (const row of rows) {
            const ref = row[0];
            const vertOverlap = Math.min(item.bottom, ref.bottom) - Math.max(item.top, ref.top);
            if (vertOverlap > Math.min(item.height, ref.height) * 0.3) {
              row.push(item);
              placed = true;
              break;
            }
          }
          if (!placed) rows.push([item]);
        }

        for (const row of rows) {
          if (row.length >= 3) {
            const widths = row.map((x) => x.width);
            const minW = Math.min(...widths);
            const maxW = Math.max(...widths);
            if (minW > 0 && maxW / minW <= 1.15) {
              cardWallFindings.push({
                container: describeEl(el),
                count: row.length,
                widths: widths.map((w) => Math.round(w)),
                maxRadiusPx: Math.max(...row.map((x) => x.radius)),
                anyShadow: row.some((x) => x.shadow),
                anyAll4Borders: row.some((x) => x.all4Borders),
                sampleChildren: row.slice(0, 4).map((x) => x.desc),
              });
            }
          }
        }
      }
    }

    // 4. Pill count per card/article/row container (<= 3 hard cap)
    if (el.matches("article, .card, .item-card, .media-item, [data-card], li.result-item")) {
      const pills = [...el.querySelectorAll("*")].filter((child) => {
        const ccs = getComputedStyle(child);
        const cr = child.getBoundingClientRect();
        if (!isVisible(child, ccs, cr)) return false;
        if (cr.height > 36 || cr.width > 220) return false;
        const rad = maxBorderRadius(ccs);
        const bg = parseRgba(ccs.backgroundColor);
        const hasBgOrBorder = (bg && bg.a > 0.15) || hasVisibleBorderOnSide(ccs, "Top");
        const isPillShape = rad >= Math.min(cr.height / 2.2, 12) && rad >= 8;
        const explicitPill = child.matches(".pill, .badge, .chip, [data-pill]");
        return (isPillShape && hasBgOrBorder && (child.innerText || "").trim().length > 0) || explicitPill;
      });
      if (pills.length > 3) {
        pillViolations.push({
          container: describeEl(el),
          pillCount: pills.length,
          maxAllowed: 3,
        });
      }
    }
  }

  // 5. Pairwise text-rect overlap detection (excluding ancestor/descendant pairs)
  const overlaps = [];
  const cap = Math.min(textRects.length, 600);
  for (let i = 0; i < cap; i++) {
    for (let j = i + 1; j < cap; j++) {
      const a = textRects[i];
      const b = textRects[j];
      if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue;
      const ix = Math.min(a.right, b.right) - Math.max(a.left, b.left);
      const iy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (ix > 4 && iy > 4) {
        overlaps.push({
          a: `${a.desc}: ${a.text}`,
          b: `${b.desc}: ${b.text}`,
          ix: Math.round(ix),
          iy: Math.round(iy),
        });
      }
    }
  }

  const visibleText = visibleTextParts.join(" ").trim();
  const hasPositiveStage = Boolean(
    stageEl && !stageEl.closest("[data-anti-pattern='true']") && primaryStage.populated
  );

  // [A12]: Return full observation arrays without slicing before Python evaluates every violation!
  return {
    mode,
    docDensity,
    docMinStageRatio,
    viewport: { width: viewportWidth, height: viewportHeight },
    visibleText,
    primaryStage,
    inspectorDrawer,
    wechatCheck,
    antiPatternGuard: {
      count: antiPatternRoots.length,
      areaRatio: antiPatternAreaRatio,
      positiveVisibleCount: positiveVisibleCount + (hasPositiveStage ? 1 : 0),
    },
    cornerTelemetryElements,
    overflows,
    overlaps,
    cardWallFindings,
    explicitAiCardCount,
    pillViolations,
    fontChecks,
    contrastFailures,
    unverifiedMediaContrast,
  };
}

function collectCraftAuditInPage(options) {
  const { mode, viewportWidth, viewportHeight } = options;

  function parseRgba(colorStr) {
    if (!colorStr || colorStr === "transparent") return { r: 0, g: 0, b: 0, a: 0 };
    const m = colorStr.match(/rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)/i);
    if (!m) return null;
    return {
      r: Number(m[1]),
      g: Number(m[2]),
      b: Number(m[3]),
      a: m[4] === undefined ? 1 : Number(m[4]),
    };
  }

  function isVisible(el, cs, rect) {
    if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) <= 0.02) return false;
    if (rect.width <= 1 || rect.height <= 1) return false;
    if (rect.width <= 2 && rect.height <= 2 && (cs.overflow === "hidden" || cs.clipPath === "inset(50%)")) {
      return false;
    }
    return true;
  }

  function ancestorsVisible(el) {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      if (cur.hidden) return false;
      const cs = getComputedStyle(cur);
      if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) <= 0.02) {
        return false;
      }
      cur = cur.parentElement;
    }
    return Boolean(el);
  }

  function visibleSubtreeText(rootEl) {
    const parts = [];
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT);
    let node = walker.nextNode();
    while (node) {
      const txt = (node.textContent || "").trim();
      const parent = node.parentElement;
      if (txt && parent && !parent.closest("[data-anti-pattern='true']") && ancestorsVisible(parent)) {
        const pr = parent.getBoundingClientRect();
        const pcs = getComputedStyle(parent);
        if (isVisible(parent, pcs, pr)) {
          parts.push(txt);
        }
      }
      node = walker.nextNode();
    }
    return parts.join(" ");
  }

  function hasBorderSide(cs, side) {
    const w = parseFloat(cs[`border${side}Width`]) || 0;
    const st = cs[`border${side}Style`];
    const col = parseRgba(cs[`border${side}Color`]);
    return w >= 0.75 && st !== "none" && st !== "hidden" && col && col.a > 0.05;
  }

  function hasAll4Borders(cs) {
    return (
      hasBorderSide(cs, "Top") &&
      hasBorderSide(cs, "Right") &&
      hasBorderSide(cs, "Bottom") &&
      hasBorderSide(cs, "Left")
    );
  }

  function describeEl(el) {
    const id = el.id ? `#${el.id}` : "";
    const cls =
      typeof el.className === "string" && el.className.trim()
        ? "." + el.className.trim().split(/\s+/).slice(0, 3).join(".")
        : "";
    return `${el.tagName.toLowerCase()}${id}${cls}`;
  }

  function countCjk(str) {
    const matches = (str || "").match(/[\u4e00-\u9fff]/g);
    return matches ? matches.length : 0;
  }

  const root = document.body;
  const allEls = [root, ...root.querySelectorAll("*")];
  const bodyCs = getComputedStyle(root);
  const rootBodyFontPx = parseFloat(bodyCs.fontSize) || 16;

  // Inspector / stage drawer state for [A11]
  const DRAWER_SEL =
    "#inspector-drawer, [data-inspector-drawer], [data-stage-drawer], aside.inspector, aside[data-open], aside[class*='drawer'], div[class*='drawer'][data-open]:not([class*='backdrop']):not([class*='mask'])";
  const drawerEl = document.querySelector(DRAWER_SEL);
  let inspectorDrawer = {
    exists: false,
    selector: null,
    visible: false,
    visibleWidth: 0,
    visibleHeight: 0,
  };
  if (drawerEl) {
    const dr = drawerEl.getBoundingClientRect();
    const dVisW = Math.max(0, Math.min(dr.right, viewportWidth) - Math.max(dr.left, 0));
    const dVisH = Math.max(0, Math.min(dr.bottom, viewportHeight) - Math.max(dr.top, 0));
    const dVisible = ancestorsVisible(drawerEl) && isVisible(drawerEl, getComputedStyle(drawerEl), dr) && dVisW >= 180 && dVisH >= 120;
    inspectorDrawer = {
      exists: true,
      selector: describeEl(drawerEl),
      visible: dVisible,
      visibleWidth: Math.round(dVisW * 10) / 10,
      visibleHeight: Math.round(dVisH * 10) / 10,
    };
  }

  let maxHeadingPx = 0;
  let maxDisplayPx = 0;
  let visibleHeadingCount = 0;
  let visibleBodyParaCount = 0;
  const paraFontSamples = [];
  const fallbackBodySamples = [];
  const visibleTextParts = [];
  const leafTexts = [];
  let aboveFoldHeroCjk = 0;
  let totalViewportCjk = 0;
  let textBboxAreaSum = 0;

  let svgPrimitives = 0;
  let maxSvgHeight = 0;
  let activeCanvasCount = 0;
  let fullBleedMediaWithScrim = false;
  let structuralChromeDivs = 0;
  let interactiveControlCount = 0;
  let wechatLeftBarCount = 0;
  const wechatSliceGaps = [];

  let hasHeaderBar = false;
  let hasSidebarZone = false;
  let hasFooterBar = false;
  let borderedBoxCount = 0;
  const pictureInBoxFindings = [];
  const externalCdnUrls = [];
  const linkedStylesheetHrefs = [];

  // [A14]: Parse CSS & attribute resource URLs properly so inline SVG data: URIs (xmlns="http://www.w3.org/2000/svg")
  // NEVER false-trigger SLOP_EXTERNAL_CDN while genuine http(s):// and // external URLs are caught!
  function parseCssExternalUrlsInBrowser(cssText) {
    const out = [];
    if (!cssText) return out;
    const impRe = /@import\s+(?:url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s;]+))\s*\)|"([^"]*)"|'([^']*)')/gi;
    let m;
    while ((m = impRe.exec(cssText)) !== null) {
      const raw = (m[1] || m[2] || m[3] || m[4] || m[5] || "").trim();
      if (raw && !/^(data:|blob:|file:|#)/i.test(raw) && /^(?:https?:)?\/\//i.test(raw)) {
        out.push({ tag: "css@import", url: raw });
      }
    }
    const uRe = /url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]+))\s*\)/gi;
    while ((m = uRe.exec(cssText)) !== null) {
      const raw = (m[1] || m[2] || m[3] || "").trim();
      if (raw && !/^(data:|blob:|file:|#)/i.test(raw) && /^(?:https?:)?\/\//i.test(raw)) {
        out.push({ tag: "css-url", url: raw });
      }
    }
    return out;
  }

  for (const sc of document.querySelectorAll("script[src]")) {
    const src = (sc.getAttribute("src") || "").trim();
    if (!/^(data:|blob:|file:)/i.test(src) && /^(?:https?:)?\/\//i.test(src)) {
      externalCdnUrls.push({ tag: "script", url: src });
    }
  }
  for (const lk of document.querySelectorAll('link[rel="stylesheet"][href], link[rel="preload"][href]')) {
    const href = (lk.getAttribute("href") || "").trim();
    if (!/^(data:|blob:|file:)/i.test(href) && /^(?:https?:)?\/\//i.test(href)) {
      externalCdnUrls.push({ tag: "link", url: href });
    } else if (href && !/^(data:|blob:|#)/i.test(href)) {
      linkedStylesheetHrefs.push(href);
    }
  }
  for (const media of document.querySelectorAll("img[src], video[src], source[src]")) {
    const src = (media.getAttribute("src") || "").trim();
    if (!/^(data:|blob:|file:)/i.test(src) && /^(?:https?:)?\/\//i.test(src)) {
      externalCdnUrls.push({ tag: media.tagName.toLowerCase(), url: src });
    }
  }
  for (const stEl of document.querySelectorAll("style")) {
    for (const hit of parseCssExternalUrlsInBrowser(stEl.textContent || "")) {
      externalCdnUrls.push({ tag: `style:${hit.tag}`, url: hit.url });
    }
  }
  for (const inlineStyled of document.querySelectorAll("[style]")) {
    for (const hit of parseCssExternalUrlsInBrowser(inlineStyled.getAttribute("style") || "")) {
      externalCdnUrls.push({ tag: `inline-${hit.tag}`, url: hit.url });
    }
  }

  function scanCssSheetRules(sheet, seenSheets) {
    if (!sheet || seenSheets.has(sheet)) return;
    seenSheets.add(sheet);
    if (sheet.href && !/^(data:|blob:|file:)/i.test(sheet.href) && /^(?:https?:)?\/\//i.test(sheet.href)) {
      externalCdnUrls.push({ tag: "stylesheet-href", url: sheet.href });
    }
    let rules = null;
    try {
      rules = sheet.cssRules;
    } catch (_err) {
      rules = null;
    }
    if (!rules) return;
    for (const rule of rules) {
      if (rule.href && !/^(data:|blob:|file:)/i.test(rule.href) && /^(?:https?:)?\/\//i.test(rule.href)) {
        externalCdnUrls.push({ tag: "css@import", url: rule.href });
      }
      if (rule.cssText) {
        for (const hit of parseCssExternalUrlsInBrowser(rule.cssText)) {
          externalCdnUrls.push({ tag: hit.tag, url: hit.url });
        }
      }
      if (rule.styleSheet) {
        scanCssSheetRules(rule.styleSheet, seenSheets);
      }
    }
  }
  const seenSheets = new Set();
  for (const sh of document.styleSheets) {
    scanCssSheetRules(sh, seenSheets);
  }

  // [A10]: Check effective fill/stroke opacity (>0, non-transparent, incl. url(#grad) stops) AND visible stage intersection!
  const DEFS_LIKE = "defs, symbol, clipPath, mask, pattern, marker";
  const craftStageEl = document.querySelector(
    "#result-stage, [data-primary-stage='true'], [data-primary-stage], #stage-root, .deck-frame, [data-wechat-root]"
  );
  const craftStageRect =
    craftStageEl && ancestorsVisible(craftStageEl) ? craftStageEl.getBoundingClientRect() : null;

  function isPaintEffectivelyVisible(paintStr, opacityStr) {
    if (!paintStr || paintStr === "none" || paintStr === "transparent") return false;
    const op = opacityStr === undefined || opacityStr === "" ? 1 : parseFloat(opacityStr);
    if (!Number.isFinite(op) || op <= 0.02) return false;
    if (/^rgba?\(/i.test(paintStr)) {
      const col = parseRgba(paintStr);
      return Boolean(col && col.a * op > 0.02);
    }
    const urlIdMatch = paintStr.match(/url\(\s*["']?#([^"')]+)["']?\s*\)/i);
    if (urlIdMatch) {
      const refNode = document.getElementById(urlIdMatch[1]);
      if (!refNode) return false;
      const rTag = refNode.tagName.toLowerCase();
      if (rTag === "lineargradient" || rTag === "radialgradient") {
        const stops = [...refNode.querySelectorAll("stop")];
        if (stops.length === 0) return false;
        return stops.some((st) => {
          const stCs = getComputedStyle(st);
          const stOpRaw = stCs.stopOpacity !== undefined && stCs.stopOpacity !== "" ? parseFloat(stCs.stopOpacity) : 1;
          const stCol = parseRgba(stCs.stopColor || "rgb(0,0,0)");
          const stA = stCol ? stCol.a : 1;
          return Number.isFinite(stOpRaw) && stOpRaw * stA * op > 0.02;
        });
      }
      return op > 0.02;
    }
    return op > 0.02;
  }

  for (const svg of document.querySelectorAll("svg")) {
    if (svg.closest("[data-anti-pattern='true']")) continue;
    if (!ancestorsVisible(svg)) continue;
    const scs = getComputedStyle(svg);
    const sr = svg.getBoundingClientRect();
    if (!isVisible(svg, scs, sr)) continue;
    const rawVb = (svg.getAttribute("viewBox") || "").trim();
    if (rawVb) {
      const vbParts = rawVb.split(/[\s,]+/).map(Number);
      if (vbParts.length === 4 && (!Number.isFinite(vbParts[2]) || !Number.isFinite(vbParts[3]) || vbParts[2] <= 0 || vbParts[3] <= 0)) {
        continue;
      }
    }
    const clipLeft = Math.max(
      0,
      craftStageRect && craftStageRect.width > 20 ? Math.max(0, craftStageRect.left) : 0,
      scs.overflow === "hidden" || scs.overflow === "clip" ? sr.left : -1e6
    );
    const clipTop = Math.max(
      0,
      craftStageRect && craftStageRect.height > 20 ? Math.max(0, craftStageRect.top) : 0,
      scs.overflow === "hidden" || scs.overflow === "clip" ? sr.top : -1e6
    );
    const clipRight = Math.min(
      viewportWidth,
      craftStageRect && craftStageRect.width > 20 ? Math.min(viewportWidth, craftStageRect.right) : viewportWidth,
      scs.overflow === "hidden" || scs.overflow === "clip" ? sr.right : 1e6
    );
    const clipBottom = Math.min(
      viewportHeight,
      craftStageRect && craftStageRect.height > 20 ? Math.min(viewportHeight, craftStageRect.bottom) : viewportHeight,
      scs.overflow === "hidden" || scs.overflow === "clip" ? sr.bottom : 1e6
    );
    if (clipRight <= clipLeft || clipBottom <= clipTop) continue;

    const fillProbeCv = typeof document !== "undefined" && typeof document.createElement === "function" ? document.createElement("canvas") : null;
    if (fillProbeCv) {
      fillProbeCv.width = 64;
      fillProbeCv.height = 64;
    }
    const fillProbeCtx =
      fillProbeCv && typeof fillProbeCv.getContext === "function"
        ? fillProbeCv.getContext("2d", { willReadFrequently: true })
        : null;

    function parseSvgPointsList(pointsStr) {
      const raw = String(pointsStr || "").match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?/g) || [];
      const nums = raw.map(Number).filter(Number.isFinite);
      const out = [];
      for (let i = 0; i + 1 < nums.length; i += 2) {
        out.push({ x: nums[i], y: nums[i + 1] });
      }
      return out;
    }

    // W3C SVG2 Appendix B.2.4 exact endpoint-to-center elliptical arc sampler
    function sampleEllipticalArc(x1, y1, rxIn, ryIn, phiDeg, largeArcFlag, sweepFlag, x2, y2, steps = 16) {
      if ((x1 === x2 && y1 === y2) || !Number.isFinite(rxIn) || !Number.isFinite(ryIn)) {
        return [{ x: x2, y: y2 }];
      }
      let rx = Math.abs(rxIn);
      let ry = Math.abs(ryIn);
      if (rx <= 1e-6 || ry <= 1e-6) {
        return [{ x: x2, y: y2 }];
      }
      const phi = ((phiDeg % 360) * Math.PI) / 180;
      const cosPhi = Math.cos(phi);
      const sinPhi = Math.sin(phi);
      const dx2 = (x1 - x2) * 0.5;
      const dy2 = (y1 - y2) * 0.5;
      const x1p = cosPhi * dx2 + sinPhi * dy2;
      const y1p = -sinPhi * dx2 + cosPhi * dy2;

      const x1p2 = x1p * x1p;
      const y1p2 = y1p * y1p;
      let rx2 = rx * rx;
      let ry2 = ry * ry;
      const lam = x1p2 / rx2 + y1p2 / ry2;
      if (lam > 1) {
        const s = Math.sqrt(lam);
        rx *= s;
        ry *= s;
        rx2 = rx * rx;
        ry2 = ry * ry;
      }

      const sign = Boolean(largeArcFlag) === Boolean(sweepFlag) ? -1 : 1;
      const denom = rx2 * y1p2 + ry2 * x1p2;
      const num = Math.max(0, rx2 * ry2 - denom);
      const coef = denom > 1e-12 ? sign * Math.sqrt(num / denom) : 0;
      const cxp = coef * ((rx * y1p) / ry);
      const cyp = coef * (-(ry * x1p) / rx);
      const cxCenter = cosPhi * cxp - sinPhi * cyp + (x1 + x2) * 0.5;
      const cyCenter = sinPhi * cxp + cosPhi * cyp + (y1 + y2) * 0.5;

      function vecAngle(ux, uy, vx, vy) {
        const dot = ux * vx + uy * vy;
        const len = Math.hypot(ux, uy) * Math.hypot(vx, vy);
        const c = len > 1e-12 ? Math.max(-1, Math.min(1, dot / len)) : 1;
        return (ux * vy - uy * vx < 0 ? -1 : 1) * Math.acos(c);
      }

      const ux = (x1p - cxp) / rx;
      const uy = (y1p - cyp) / ry;
      const vx = (-x1p - cxp) / rx;
      const vy = (-y1p - cyp) / ry;
      const theta1 = vecAngle(1, 0, ux, uy);
      let dTheta = vecAngle(ux, uy, vx, vy);
      if (!sweepFlag && dTheta > 0) dTheta -= Math.PI * 2;
      if (sweepFlag && dTheta < 0) dTheta += Math.PI * 2;

      const pts = [];
      for (let i = 1; i <= steps; i++) {
        const th = theta1 + (dTheta * i) / steps;
        const ex = rx * Math.cos(th);
        const ey = ry * Math.sin(th);
        pts.push({
          x: cosPhi * ex - sinPhi * ey + cxCenter,
          y: sinPhi * ex + cosPhi * ey + cyCenter,
        });
      }
      return pts;
    }

    // Parse W3C SVG2 <path d="..."> into strictly isolated subpaths (NEVER bridging across M/m commands,
    // and handling compact single-bit arc flags such as `A20 20 0 0130 30`).
    function parseSvgPathSubpaths(dStr) {
      const src = String(dStr || "");
      const len = src.length;
      const subpaths = [];
      let curSub = null;
      let pos = 0;
      let cmd = "";
      let prevUp = "";
      let cx = 0;
      let cy = 0;
      let startX = 0;
      let startY = 0;
      let lastCubicX = 0;
      let lastCubicY = 0;
      let lastQuadX = 0;
      let lastQuadY = 0;

      function skipSep() {
        while (pos < len) {
          const ch = src.charCodeAt(pos);
          if (ch === 32 || ch === 9 || ch === 10 || ch === 13 || ch === 12 || ch === 44) {
            pos += 1;
          } else {
            break;
          }
        }
      }
      function hasNextCoord() {
        skipSep();
        if (pos >= len) return false;
        const ch = src[pos];
        return (ch >= "0" && ch <= "9") || ch === "+" || ch === "-" || ch === ".";
      }
      function readNum() {
        skipSep();
        const m = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?/.exec(src.slice(pos));
        if (!m) return NaN;
        pos += m[0].length;
        return Number(m[0]);
      }
      function readArcFlag() {
        skipSep();
        if (pos < len && (src[pos] === "0" || src[pos] === "1")) {
          const v = src[pos] === "1" ? 1 : 0;
          pos += 1;
          return v;
        }
        return NaN;
      }
      function ensureSubpath() {
        if (!curSub) {
          curSub = [{ x: cx, y: cy }];
          subpaths.push(curSub);
        }
      }

      while (pos < len) {
        skipSep();
        if (pos >= len) break;
        const lead = src[pos];
        if ((lead >= "A" && lead <= "Z") || (lead >= "a" && lead <= "z")) {
          cmd = lead;
          pos += 1;
        } else if (!cmd) {
          break;
        }
        const rel = cmd === cmd.toLowerCase();
        const up = cmd.toUpperCase();
        if (up === "Z") {
          if (curSub && curSub.length > 0) {
            curSub.push({ x: startX, y: startY });
          }
          curSub = null;
          cx = startX;
          cy = startY;
          prevUp = "Z";
          cmd = "";
          continue;
        }
        if (!hasNextCoord()) break;
        if (up === "M") {
          const x = readNum() + (rel ? cx : 0);
          const y = readNum() + (rel ? cy : 0);
          if (!Number.isFinite(x) || !Number.isFinite(y)) break;
          cx = x;
          cy = y;
          startX = x;
          startY = y;
          curSub = [{ x, y }];
          subpaths.push(curSub);
          prevUp = "M";
          cmd = rel ? "l" : "L";
        } else if (up === "L") {
          ensureSubpath();
          const x = readNum() + (rel ? cx : 0);
          const y = readNum() + (rel ? cy : 0);
          if (!Number.isFinite(x) || !Number.isFinite(y)) break;
          cx = x;
          cy = y;
          curSub.push({ x, y });
          prevUp = "L";
        } else if (up === "H") {
          ensureSubpath();
          const x = readNum() + (rel ? cx : 0);
          if (!Number.isFinite(x)) break;
          cx = x;
          curSub.push({ x: cx, y: cy });
          prevUp = "H";
        } else if (up === "V") {
          ensureSubpath();
          const y = readNum() + (rel ? cy : 0);
          if (!Number.isFinite(y)) break;
          cy = y;
          curSub.push({ x: cx, y: cy });
          prevUp = "V";
        } else if (up === "C") {
          ensureSubpath();
          const x0 = cx;
          const y0 = cy;
          const x1 = readNum() + (rel ? x0 : 0);
          const y1 = readNum() + (rel ? y0 : 0);
          const x2 = readNum() + (rel ? x0 : 0);
          const y2 = readNum() + (rel ? y0 : 0);
          const x = readNum() + (rel ? x0 : 0);
          const y = readNum() + (rel ? y0 : 0);
          if (![x1, y1, x2, y2, x, y].every(Number.isFinite)) break;
          for (let s = 1; s <= 10; s++) {
            const t = s / 10;
            const mt = 1 - t;
            curSub.push({
              x: mt * mt * mt * x0 + 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t * t * t * x,
              y: mt * mt * mt * y0 + 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t * t * t * y,
            });
          }
          lastCubicX = x2;
          lastCubicY = y2;
          cx = x;
          cy = y;
          prevUp = "C";
        } else if (up === "S") {
          ensureSubpath();
          const x0 = cx;
          const y0 = cy;
          const x1 = prevUp === "C" || prevUp === "S" ? 2 * x0 - lastCubicX : x0;
          const y1 = prevUp === "C" || prevUp === "S" ? 2 * y0 - lastCubicY : y0;
          const x2 = readNum() + (rel ? x0 : 0);
          const y2 = readNum() + (rel ? y0 : 0);
          const x = readNum() + (rel ? x0 : 0);
          const y = readNum() + (rel ? y0 : 0);
          if (![x2, y2, x, y].every(Number.isFinite)) break;
          for (let s = 1; s <= 10; s++) {
            const t = s / 10;
            const mt = 1 - t;
            curSub.push({
              x: mt * mt * mt * x0 + 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t * t * t * x,
              y: mt * mt * mt * y0 + 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t * t * t * y,
            });
          }
          lastCubicX = x2;
          lastCubicY = y2;
          cx = x;
          cy = y;
          prevUp = "S";
        } else if (up === "Q") {
          ensureSubpath();
          const x0 = cx;
          const y0 = cy;
          const x1 = readNum() + (rel ? x0 : 0);
          const y1 = readNum() + (rel ? y0 : 0);
          const x = readNum() + (rel ? x0 : 0);
          const y = readNum() + (rel ? y0 : 0);
          if (![x1, y1, x, y].every(Number.isFinite)) break;
          for (let s = 1; s <= 10; s++) {
            const t = s / 10;
            const mt = 1 - t;
            curSub.push({
              x: mt * mt * x0 + 2 * mt * t * x1 + t * t * x,
              y: mt * mt * y0 + 2 * mt * t * y1 + t * t * y,
            });
          }
          lastQuadX = x1;
          lastQuadY = y1;
          cx = x;
          cy = y;
          prevUp = "Q";
        } else if (up === "T") {
          ensureSubpath();
          const x0 = cx;
          const y0 = cy;
          const x1 = prevUp === "Q" || prevUp === "T" ? 2 * x0 - lastQuadX : x0;
          const y1 = prevUp === "Q" || prevUp === "T" ? 2 * y0 - lastQuadY : y0;
          const x = readNum() + (rel ? x0 : 0);
          const y = readNum() + (rel ? y0 : 0);
          if (![x, y].every(Number.isFinite)) break;
          for (let s = 1; s <= 10; s++) {
            const t = s / 10;
            const mt = 1 - t;
            curSub.push({
              x: mt * mt * x0 + 2 * mt * t * x1 + t * t * x,
              y: mt * mt * y0 + 2 * mt * t * y1 + t * t * y,
            });
          }
          lastQuadX = x1;
          lastQuadY = y1;
          cx = x;
          cy = y;
          prevUp = "T";
        } else if (up === "A") {
          ensureSubpath();
          const rx = readNum();
          const ry = readNum();
          const xAxisRot = readNum();
          const largeArc = readArcFlag();
          const sweep = readArcFlag();
          const x = readNum() + (rel ? cx : 0);
          const y = readNum() + (rel ? cy : 0);
          if (![rx, ry, xAxisRot, largeArc, sweep, x, y].every(Number.isFinite)) break;
          for (const ap of sampleEllipticalArc(cx, cy, rx, ry, xAxisRot, largeArc, sweep, x, y, 16)) {
            curSub.push(ap);
          }
          cx = x;
          cy = y;
          prevUp = "A";
        } else {
          break;
        }
      }
      return subpaths;
    }

    function mul2D(m1, m2) {
      return {
        a: m1.a * m2.a + m1.c * m2.b,
        b: m1.b * m2.a + m1.d * m2.b,
        c: m1.a * m2.c + m1.c * m2.d,
        d: m1.b * m2.c + m1.d * m2.d,
        e: m1.a * m2.e + m1.c * m2.f + m1.e,
        f: m1.b * m2.e + m1.d * m2.f + m1.f,
      };
    }

    function det4x4(v) {
      const b00 = v[0] * v[5] - v[1] * v[4];
      const b01 = v[0] * v[6] - v[2] * v[4];
      const b02 = v[0] * v[7] - v[3] * v[4];
      const b03 = v[1] * v[6] - v[2] * v[5];
      const b04 = v[1] * v[7] - v[3] * v[5];
      const b05 = v[2] * v[7] - v[3] * v[6];
      const b06 = v[8] * v[13] - v[9] * v[12];
      const b07 = v[8] * v[14] - v[10] * v[12];
      const b08 = v[8] * v[15] - v[11] * v[12];
      const b09 = v[9] * v[14] - v[10] * v[13];
      const b10 = v[9] * v[15] - v[11] * v[13];
      const b11 = v[10] * v[15] - v[11] * v[14];
      return b00 * b11 - b01 * b10 + b02 * b09 + b03 * b08 - b04 * b07 + b05 * b06;
    }

    function parseAngleRad(token) {
      const s = String(token || "").trim().toLowerCase();
      const n = parseFloat(s);
      if (!Number.isFinite(n)) return NaN;
      if (s.endsWith("rad")) return n;
      if (s.endsWith("grad")) return (n * Math.PI) / 200;
      if (s.endsWith("turn")) return n * Math.PI * 2;
      return (n * Math.PI) / 180;
    }

    function parseScaleToken(token) {
      const s = String(token || "").trim();
      const n = parseFloat(s);
      if (!Number.isFinite(n)) return NaN;
      return s.endsWith("%") ? n / 100 : n;
    }

    function parseTransform2DList(transformStr) {
      const raw = String(transformStr || "").trim();
      const ident = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };
      if (!raw || raw.toLowerCase() === "none") {
        return { invertible: true, m: ident, det: 1, hasTransform: false };
      }
      let cur = ident;
      let matchedAny = false;
      const fnRe = /([a-zA-Z0-9]+)\s*\(([^)]*)\)/g;
      let match;
      while ((match = fnRe.exec(raw)) !== null) {
        matchedAny = true;
        const fn = match[1].toLowerCase();
        const parts = match[2].trim().split(/[\s,]+/).filter(Boolean);
        if (fn === "matrix") {
          const nums = parts.map(Number);
          if (nums.length < 6 || !nums.slice(0, 6).every(Number.isFinite)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: nums[0], b: nums[1], c: nums[2], d: nums[3], e: nums[4], f: nums[5] });
        } else if (fn === "matrix3d") {
          const nums = parts.map(Number);
          if (nums.length < 16 || !nums.slice(0, 16).every(Number.isFinite)) return { invertible: false, m: cur, det: 0 };
          const d4 = det4x4(nums);
          const detH =
            nums[0] * (nums[5] * nums[15] - nums[7] * nums[13]) -
            nums[4] * (nums[1] * nums[15] - nums[3] * nums[13]) +
            nums[12] * (nums[1] * nums[7] - nums[3] * nums[5]);
          if (!Number.isFinite(d4) || Math.abs(d4) <= 1e-11 || !Number.isFinite(detH) || Math.abs(detH) <= 1e-11) {
            return { invertible: false, m: cur, det: 0 };
          }
          if (Math.abs(nums[3]) <= 1e-9 && Math.abs(nums[7]) <= 1e-9) {
            const w = nums[15];
            if (!Number.isFinite(w) || Math.abs(w) <= 1e-9) return { invertible: false, m: cur, det: 0 };
            cur = mul2D(cur, {
              a: nums[0] / w,
              b: nums[1] / w,
              c: nums[4] / w,
              d: nums[5] / w,
              e: nums[12] / w,
              f: nums[13] / w,
            });
          }
        } else if (fn === "scale") {
          const sx = parseScaleToken(parts[0]);
          const sy = parts.length >= 2 ? parseScaleToken(parts[1]) : sx;
          if (!Number.isFinite(sx) || !Number.isFinite(sy)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: sx, b: 0, c: 0, d: sy, e: 0, f: 0 });
        } else if (fn === "scalex") {
          const sx = parseScaleToken(parts[0]);
          if (!Number.isFinite(sx)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: sx, b: 0, c: 0, d: 1, e: 0, f: 0 });
        } else if (fn === "scaley") {
          const sy = parseScaleToken(parts[0]);
          if (!Number.isFinite(sy)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: sy, e: 0, f: 0 });
        } else if (fn === "scalez") {
          const sz = parseScaleToken(parts[0]);
          if (!Number.isFinite(sz) || Math.abs(sz) <= 1e-11) return { invertible: false, m: cur, det: 0 };
        } else if (fn === "scale3d") {
          const sx = parseScaleToken(parts[0]);
          const sy = parts.length >= 2 ? parseScaleToken(parts[1]) : NaN;
          const sz = parts.length >= 3 ? parseScaleToken(parts[2]) : NaN;
          if (!Number.isFinite(sx) || !Number.isFinite(sy) || !Number.isFinite(sz) || Math.abs(sz) <= 1e-11) {
            return { invertible: false, m: cur, det: 0 };
          }
          cur = mul2D(cur, { a: sx, b: 0, c: 0, d: sy, e: 0, f: 0 });
        } else if (fn === "translate") {
          const tx = parseFloat(parts[0]);
          const ty = parts.length >= 2 ? parseFloat(parts[1]) : 0;
          if (!Number.isFinite(tx) || !Number.isFinite(ty)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: tx, f: ty });
        } else if (fn === "translatex") {
          const tx = parseFloat(parts[0]);
          if (!Number.isFinite(tx)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: tx, f: 0 });
        } else if (fn === "translatey") {
          const ty = parseFloat(parts[0]);
          if (!Number.isFinite(ty)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: 0, f: ty });
        } else if (fn === "translate3d") {
          const tx = parseFloat(parts[0]);
          const ty = parts.length >= 2 ? parseFloat(parts[1]) : 0;
          if (!Number.isFinite(tx) || !Number.isFinite(ty)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: tx, f: ty });
        } else if (fn === "perspective") {
          const s = String(parts[0] || "").trim().toLowerCase();
          if (s !== "none") {
            const dVal = parseFloat(s);
            if (!Number.isFinite(dVal) || dVal <= 0) return { invertible: false, m: cur, det: 0 };
          }
        } else if (fn === "rotate3d") {
          if (parts.length < 4) return { invertible: false, m: cur, det: 0 };
          const vx = parseFloat(parts[0]);
          const vy = parseFloat(parts[1]);
          const vz = parseFloat(parts[2]);
          const rad = parseAngleRad(parts[3]);
          const vLen = Math.hypot(vx, vy, vz);
          if (!Number.isFinite(vLen) || !Number.isFinite(rad)) return { invertible: false, m: cur, det: 0 };
          if (vLen > 1e-11) {
            const ux = vx / vLen;
            const uy = vy / vLen;
            const uz = vz / vLen;
            const c = Math.cos(rad);
            const s = Math.sin(rad);
            const mc = 1 - c;
            cur = mul2D(cur, {
              a: c + ux * ux * mc,
              b: uy * ux * mc + uz * s,
              c: ux * uy * mc - uz * s,
              d: c + uy * uy * mc,
              e: 0,
              f: 0,
            });
          }
        } else if (fn === "rotate" || fn === "rotatez") {
          const rad = parseAngleRad(parts[0]);
          if (!Number.isFinite(rad)) return { invertible: false, m: cur, det: 0 };
          const c = Math.cos(rad);
          const s = Math.sin(rad);
          if (parts.length >= 3) {
            const rcx = parseFloat(parts[1]);
            const rcy = parseFloat(parts[2]);
            if (!Number.isFinite(rcx) || !Number.isFinite(rcy)) return { invertible: false, m: cur, det: 0 };
            cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: rcx, f: rcy });
            cur = mul2D(cur, { a: c, b: s, c: -s, d: c, e: 0, f: 0 });
            cur = mul2D(cur, { a: 1, b: 0, c: 0, d: 1, e: -rcx, f: -rcy });
          } else {
            cur = mul2D(cur, { a: c, b: s, c: -s, d: c, e: 0, f: 0 });
          }
        } else if (fn === "rotatex") {
          const rad = parseAngleRad(parts[0]);
          if (!Number.isFinite(rad)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: 0, d: Math.cos(rad), e: 0, f: 0 });
        } else if (fn === "rotatey") {
          const rad = parseAngleRad(parts[0]);
          if (!Number.isFinite(rad)) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: Math.cos(rad), b: 0, c: 0, d: 1, e: 0, f: 0 });
        } else if (fn === "skewx") {
          const rad = parseAngleRad(parts[0]);
          if (!Number.isFinite(rad) || Math.abs(Math.cos(rad)) <= 1e-11) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: 0, c: Math.tan(rad), d: 1, e: 0, f: 0 });
        } else if (fn === "skewy") {
          const rad = parseAngleRad(parts[0]);
          if (!Number.isFinite(rad) || Math.abs(Math.cos(rad)) <= 1e-11) return { invertible: false, m: cur, det: 0 };
          cur = mul2D(cur, { a: 1, b: Math.tan(rad), c: 0, d: 1, e: 0, f: 0 });
        } else if (fn === "skew") {
          const rx = parseAngleRad(parts[0]);
          const ry = parts.length >= 2 ? parseAngleRad(parts[1]) : 0;
          if (!Number.isFinite(rx) || !Number.isFinite(ry) || Math.abs(Math.cos(rx)) <= 1e-11 || Math.abs(Math.cos(ry)) <= 1e-11) {
            return { invertible: false, m: cur, det: 0 };
          }
          cur = mul2D(cur, { a: 1, b: Math.tan(ry), c: Math.tan(rx), d: 1, e: 0, f: 0 });
        }
      }
      if (!matchedAny) {
        return { invertible: false, m: cur, det: 0 };
      }
      const det = Math.abs(cur.a * cur.d - cur.b * cur.c);
      if (!Number.isFinite(det) || det <= 1e-11) {
        return { invertible: false, m: cur, det: 0 };
      }
      return { invertible: true, m: cur, det, hasTransform: true };
    }

    // [A10] Resolve effective 2D CTM and reject ALL non-invertible / singular transforms (`det <= 1e-11` or null CTM)
    // across `getScreenCTM()`, `getCTM()`, CSS `transform`/`scale`, and ancestor SVG `transform` attributes.
    function resolveEffectiveSvgCtm(prim, pcs) {
      const chain = [];
      let cur = prim;
      while (cur) {
        chain.push(cur);
        cur = cur.parentElement || null;
      }
      let attrM = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };
      for (let idx = chain.length - 1; idx >= 0; idx--) {
        const node = chain[idx];
        const ncs =
          node === prim
            ? pcs || (typeof getComputedStyle === "function" ? getComputedStyle(node) : null)
            : typeof getComputedStyle === "function"
              ? getComputedStyle(node)
              : null;
        if (ncs && ncs.scale && ncs.scale !== "none") {
          const sParts = String(ncs.scale).trim().split(/[\s,]+/).filter(Boolean);
          const sx = parseScaleToken(sParts[0]);
          const sy = sParts.length >= 2 ? parseScaleToken(sParts[1]) : sx;
          const sz = sParts.length >= 3 ? parseScaleToken(sParts[2]) : 1;
          if (!Number.isFinite(sx) || !Number.isFinite(sy) || !Number.isFinite(sz) || Math.abs(sx * sy * sz) <= 1e-11) {
            return { invertible: false, m: attrM, det: 0, areaScale: 0 };
          }
          attrM = mul2D(attrM, { a: sx, b: 0, c: 0, d: sy, e: 0, f: 0 });
        }
        const cssTf = ncs && ncs.transform && ncs.transform !== "none" ? String(ncs.transform).trim() : "";
        const attrTf =
          typeof node.getAttribute === "function" && node.getAttribute("transform")
            ? String(node.getAttribute("transform")).trim()
            : "";
        if (attrTf) {
          const parsedAttr = parseTransform2DList(attrTf);
          if (!parsedAttr.invertible) return { invertible: false, m: attrM, det: 0, areaScale: 0 };
        }
        const chosenTf = cssTf || attrTf;
        if (chosenTf) {
          const parsed = parseTransform2DList(chosenTf);
          if (!parsed.invertible) return { invertible: false, m: attrM, det: 0, areaScale: 0 };
          attrM = mul2D(attrM, parsed.m);
        }
      }
      const attrDet = Math.abs(attrM.a * attrM.d - attrM.b * attrM.c);
      if (!Number.isFinite(attrDet) || attrDet <= 1e-11) {
        return { invertible: false, m: attrM, det: 0, areaScale: 0 };
      }

      if (prim && typeof prim.getScreenCTM === "function") {
        const ctm = prim.getScreenCTM();
        if (!ctm) return { invertible: false, m: attrM, det: 0, areaScale: 0 };
        const a = Number(ctm.a);
        const b = Number(ctm.b || 0);
        const c = Number(ctm.c || 0);
        const d = Number(ctm.d);
        const e = Number(ctm.e || 0);
        const f = Number(ctm.f || 0);
        const det = Math.abs(a * d - b * c);
        if (!Number.isFinite(det) || det <= 1e-11) {
          return { invertible: false, m: { a, b, c, d, e, f }, det: 0, areaScale: 0 };
        }
        return { invertible: true, m: { a, b, c, d, e, f }, det, areaScale: 1 };
      }

      if (prim && typeof prim.getCTM === "function") {
        const ctm = prim.getCTM();
        if (!ctm) return { invertible: false, m: attrM, det: 0, areaScale: 0 };
        const a = Number(ctm.a);
        const b = Number(ctm.b || 0);
        const c = Number(ctm.c || 0);
        const d = Number(ctm.d);
        const e = Number(ctm.e || 0);
        const f = Number(ctm.f || 0);
        const det = Math.abs(a * d - b * c);
        if (!Number.isFinite(det) || det <= 1e-11) {
          return { invertible: false, m: { a, b, c, d, e, f }, det: 0, areaScale: 0 };
        }
        return { invertible: true, m: { a, b, c, d, e, f }, det, areaScale: 1 };
      }

      let vbScale = 1;
      const hostSvg =
        typeof svg !== "undefined" && svg
          ? svg
          : prim && typeof prim.closest === "function"
            ? prim.closest("svg")
            : null;
      const hostRect = typeof sr !== "undefined" && sr ? sr : null;
      if (hostSvg && typeof hostSvg.getAttribute === "function" && hostRect && hostRect.width > 0 && hostRect.height > 0) {
        const vb = (hostSvg.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
        if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) {
          vbScale = (hostRect.width / vb[2]) * (hostRect.height / vb[3]);
        }
      }
      return { invertible: true, m: attrM, det: attrDet, areaScale: vbScale };
    }

    function transformSubpaths2D(subpaths, m) {
      if (!subpaths) return [];
      const isIdentity = m.a === 1 && m.b === 0 && m.c === 0 && m.d === 1 && m.e === 0 && m.f === 0;
      if (isIdentity) return subpaths;
      return subpaths.map((sp) =>
        (sp || []).map((pt) => ({
          x: m.a * pt.x + m.c * pt.y + m.e,
          y: m.b * pt.x + m.d * pt.y + m.f,
        }))
      );
    }

    // [A10] Exact Y-slab winding/evenodd subpath area integrator + native Chromium Path2D pixel check:
    // Each subpath closes strictly onto its own start vertex (never bridging M/m subpaths) and integrates
    // horizontal interior spans under W3C SVG2 `nonzero` vs `evenodd` fill-rule across active vertex Y-slabs.
    function computeFilledSubpathsBoundsAndArea(subpaths, fillRule, areaScale) {
      if (!subpaths || subpaths.length === 0) return { areaPx2: 0, bounds: null };
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      const validRings = [];
      const ySet = new Set();

      for (const sp of subpaths) {
        if (!sp || sp.length < 3) continue;
        let rMinX = Infinity;
        let rMinY = Infinity;
        let rMaxX = -Infinity;
        let rMaxY = -Infinity;
        const cleanRing = [];
        for (const p of sp) {
          if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
          cleanRing.push(p);
          if (p.x < rMinX) rMinX = p.x;
          if (p.y < rMinY) rMinY = p.y;
          if (p.x > rMaxX) rMaxX = p.x;
          if (p.y > rMaxY) rMaxY = p.y;
        }
        if (cleanRing.length < 3 || rMaxX - rMinX <= 1e-9 || rMaxY - rMinY <= 1e-9) continue;
        validRings.push(cleanRing);
        if (rMinX < minX) minX = rMinX;
        if (rMinY < minY) minY = rMinY;
        if (rMaxX > maxX) maxX = rMaxX;
        if (rMaxY > maxY) maxY = rMaxY;
        for (const p of cleanRing) {
          ySet.add(p.y);
        }
      }
      if (validRings.length === 0) return { areaPx2: 0, bounds: null };
      const spanX = maxX - minX;
      const spanY = maxY - minY;
      if (!Number.isFinite(spanX) || !Number.isFinite(spanY) || spanX <= 1e-9 || spanY <= 1e-9) {
        return { areaPx2: 0, bounds: null };
      }

      const ys = Array.from(ySet).sort((a, b) => a - b);
      if (ys.length < 2) return { areaPx2: 0, bounds: null };
      const isEvenOdd = String(fillRule || "nonzero").trim().toLowerCase() === "evenodd";
      let areaUser = 0;

      for (let yi = 0; yi + 1 < ys.length; yi++) {
        const y0 = ys[yi];
        const y1 = ys[yi + 1];
        const slabH = y1 - y0;
        if (slabH <= 1e-9) continue;
        const subDy = slabH / 8;
        for (let s = 0; s < 8; s++) {
          const y = y0 + subDy * (s + 0.5);
          const events = [];
          for (const ring of validRings) {
            const n = ring.length;
            for (let k = 0; k < n; k++) {
              const a = ring[k];
              const b = ring[(k + 1) % n];
              if ((a.y <= y && b.y > y) || (b.y <= y && a.y > y)) {
                const lo = a.y < b.y ? a : b;
                const hi = a.y < b.y ? b : a;
                const xInt = lo.x + ((y - lo.y) / (hi.y - lo.y)) * (hi.x - lo.x);
                events.push({ x: xInt, delta: b.y > a.y ? 1 : -1 });
              }
            }
          }
          if (events.length < 2) continue;
          events.sort((e1, e2) => e1.x - e2.x);
          let wn = 0;
          for (let m = 0; m + 1 < events.length; m++) {
            wn += events[m].delta;
            const inside = isEvenOdd ? Math.abs(wn) % 2 === 1 : wn !== 0;
            if (inside) {
              const span = events[m + 1].x - events[m].x;
              if (span > 1e-9) areaUser += span * subDy;
            }
          }
        }
      }

      return {
        areaPx2: areaUser * (Number.isFinite(areaScale) && areaScale > 0 ? areaScale : 1),
        bounds: { minX, minY, spanX, spanY },
      };
    }

    function verifyPath2dFillPixels(pathDataStr, bounds, normFillRule, m) {
      const ctx = typeof fillProbeCtx !== "undefined" ? fillProbeCtx : null;
      if (typeof Path2D !== "function" || !ctx || !pathDataStr || !bounds) return true;
      const p2d = new Path2D(pathDataStr);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, 64, 64);
      const sx = 62 / bounds.spanX;
      const sy = 62 / bounds.spanY;
      ctx.setTransform(sx, 0, 0, sy, 1 - bounds.minX * sx, 1 - bounds.minY * sy);
      if (m) {
        ctx.transform(m.a, m.b, m.c, m.d, m.e, m.f);
      }
      ctx.fillStyle = "#ffffff";
      ctx.fill(p2d, normFillRule);
      const buf = ctx.getImageData(0, 0, 64, 64).data;
      for (let i = 3; i < buf.length; i += 4) {
        if (buf[i] >= 64) return true;
      }
      return false;
    }

    function hasPaintedUnstrokedShapeArea(prim, pcs, pTag, pr, preResolvedCtm) {
      if (pr.width <= 0.5 || pr.height <= 0.5) return false;
      const ctmInfo = preResolvedCtm || resolveEffectiveSvgCtm(prim, pcs);
      if (!ctmInfo || !ctmInfo.invertible) return false;
      let rawRule = pcs && pcs.fillRule ? String(pcs.fillRule).trim().toLowerCase() : "";
      if (rawRule !== "evenodd" && rawRule !== "nonzero") {
        let cur = prim;
        while (cur && typeof cur.getAttribute === "function") {
          const attr = cur.getAttribute("fill-rule");
          if (attr) {
            const low = String(attr).trim().toLowerCase();
            if (low === "evenodd" || low === "nonzero") {
              rawRule = low;
              break;
            }
          }
          cur = cur.parentElement || null;
        }
      }
      const normFillRule = rawRule === "evenodd" ? "evenodd" : "nonzero";
      const effShapeAreaFactor = ctmInfo.det * ctmInfo.areaScale;
      if (pTag === "polygon" || pTag === "polyline") {
        const ring = parseSvgPointsList(prim.getAttribute("points") || "");
        const tSubpaths = transformSubpaths2D([ring], ctmInfo.m);
        const { areaPx2, bounds } = computeFilledSubpathsBoundsAndArea(tSubpaths, normFillRule, ctmInfo.areaScale);
        if (areaPx2 <= 0.5 || !bounds) return false;
        const p2dStr =
          "M " + ring.map((pt) => `${pt.x} ${pt.y}`).join(" L ") + " Z";
        return verifyPath2dFillPixels(p2dStr, bounds, normFillRule, ctmInfo.m);
      }
      if (pTag === "path") {
        const dStr = prim.getAttribute("d") || "";
        const subpaths = parseSvgPathSubpaths(dStr);
        const tSubpaths = transformSubpaths2D(subpaths, ctmInfo.m);
        const { areaPx2, bounds } = computeFilledSubpathsBoundsAndArea(tSubpaths, normFillRule, ctmInfo.areaScale);
        if (areaPx2 <= 0.5 || !bounds) return false;
        return verifyPath2dFillPixels(dStr, bounds, normFillRule, ctmInfo.m);
      }
      if (pTag === "rect") {
        const wAttr = prim.getAttribute("width");
        const hAttr = prim.getAttribute("height");
        if (wAttr !== null && parseFloat(wAttr) <= 0) return false;
        if (hAttr !== null && parseFloat(hAttr) <= 0) return false;
        const wIsPct = wAttr !== null && String(wAttr).trim().endsWith("%");
        const hIsPct = hAttr !== null && String(hAttr).trim().endsWith("%");
        const wVal = wAttr !== null && !wIsPct ? parseFloat(wAttr) : pr.width;
        const hVal = hAttr !== null && !hIsPct ? parseFloat(hAttr) : pr.height;
        if (!Number.isFinite(wVal) || !Number.isFinite(hVal) || wVal <= 0 || hVal <= 0) return false;
        return wVal * hVal * (wIsPct || hIsPct ? ctmInfo.det : effShapeAreaFactor) > 0.5;
      }
      if (pTag === "circle") {
        const rAttr = prim.getAttribute("r");
        if (rAttr !== null && parseFloat(rAttr) <= 0) return false;
        const rIsPct = rAttr !== null && String(rAttr).trim().endsWith("%");
        const rVal = rAttr !== null && !rIsPct ? parseFloat(rAttr) : Math.min(pr.width, pr.height) * 0.5;
        if (!Number.isFinite(rVal) || rVal <= 0) return false;
        return Math.PI * rVal * rVal * (rIsPct ? ctmInfo.det : effShapeAreaFactor) > 0.5;
      }
      if (pTag === "ellipse") {
        const rxAttr = prim.getAttribute("rx");
        const ryAttr = prim.getAttribute("ry");
        if (rxAttr !== null && parseFloat(rxAttr) <= 0) return false;
        if (ryAttr !== null && parseFloat(ryAttr) <= 0) return false;
        const rxIsPct = rxAttr !== null && String(rxAttr).trim().endsWith("%");
        const ryIsPct = ryAttr !== null && String(ryAttr).trim().endsWith("%");
        const rxVal = rxAttr !== null && !rxIsPct ? parseFloat(rxAttr) : pr.width * 0.5;
        const ryVal = ryAttr !== null && !ryIsPct ? parseFloat(ryAttr) : pr.height * 0.5;
        if (!Number.isFinite(rxVal) || !Number.isFinite(ryVal) || rxVal <= 0 || ryVal <= 0) return false;
        return Math.PI * rxVal * ryVal * (rxIsPct || ryIsPct ? ctmInfo.det : effShapeAreaFactor) > 0.5;
      }
      return false;
    }

    let visiblePrims = 0;
    for (const prim of svg.querySelectorAll("path, circle, line, polygon, polyline, rect, ellipse")) {
      if (prim.closest(DEFS_LIKE)) continue;
      if (!ancestorsVisible(prim)) continue;
      const pcs = getComputedStyle(prim);
      if (pcs.display === "none" || pcs.visibility === "hidden" || parseFloat(pcs.opacity) <= 0.02) continue;
      const ctmInfo = resolveEffectiveSvgCtm(prim, pcs);
      if (!ctmInfo.invertible) continue;
      const pTag = prim.tagName.toLowerCase();
      const strokeW = parseFloat(pcs.strokeWidth || "0");
      const hasStroke = strokeW > 0.05 && isPaintEffectivelyVisible(pcs.stroke, pcs.strokeOpacity);
      // [A10]: Element-specific SVG paint rules — <line> NEVER paints fill; unstroked shapes require nonzero filled subpath area!
      const hasFill = pTag === "line" ? false : isPaintEffectivelyVisible(pcs.fill, pcs.fillOpacity);
      if (!hasFill && !hasStroke) continue;
      const pr = prim.getBoundingClientRect();
      if (pTag === "line") {
        if (!hasStroke || (pr.width <= 0.5 && pr.height <= 0.5)) continue;
      } else if (!hasStroke) {
        if (!hasPaintedUnstrokedShapeArea(prim, pcs, pTag, pr, ctmInfo)) continue;
      } else if (pr.width <= 0.5 && pr.height <= 0.5) {
        continue;
      }
      const strokePad = hasStroke ? Math.max(strokeW * 0.5, 0.75) : 0;
      const ix = Math.min(pr.right + strokePad, clipRight) - Math.max(pr.left - strokePad, clipLeft);
      const iy = Math.min(pr.bottom + strokePad, clipBottom) - Math.max(pr.top - strokePad, clipTop);
      if (ix <= 0.5 || iy <= 0.5) continue;
      visiblePrims += 1;
    }
    svgPrimitives += visiblePrims;
    if (visiblePrims > 0 && sr.height > maxSvgHeight) {
      maxSvgHeight = sr.height;
    }
  }

  // [A10]: Real painted <canvas> pixel verification (rejects untouched blank canvases!)
  const probeCv = document.createElement("canvas");
  probeCv.width = 160;
  probeCv.height = 120;
  const probeCtx = probeCv.getContext("2d", { willReadFrequently: true });
  for (const cv of document.querySelectorAll("canvas")) {
    if (cv.closest("[data-anti-pattern='true']")) continue;
    if (!ancestorsVisible(cv)) continue;
    const ccs = getComputedStyle(cv);
    const cr = cv.getBoundingClientRect();
    if (!isVisible(cv, ccs, cr) || cr.width < 160 || cr.height < 100 || cv.width < 2 || cv.height < 2) continue;

    let paintedSamples = 0;
    try {
      // Read 1:1 native pixels if 2D context exists, else sample via probeCtx for WebGL
      const own2d = cv.getContext("2d");
      if (own2d) {
        const sw = Math.min(cv.width, 960);
        const sh = Math.min(cv.height, 720);
        const buf = own2d.getImageData(0, 0, sw, sh).data;
        for (let k = 3; k < buf.length; k += 16) {
          if (buf[k] > 8) {
            paintedSamples += 1;
            if (paintedSamples >= 8) break;
          }
        }
      } else if (probeCtx) {
        probeCtx.clearRect(0, 0, 160, 120);
        probeCtx.drawImage(cv, 0, 0, 160, 120);
        const buf = probeCtx.getImageData(0, 0, 160, 120).data;
        for (let k = 3; k < buf.length; k += 4) {
          if (buf[k] > 8) {
            paintedSamples += 1;
            if (paintedSamples >= 8) break;
          }
        }
      }
    } catch (err) {
      // A SecurityError (tainted canvas) on getImageData proves a real local/cross-origin image/video asset was painted!
      if (err && (err.name === "SecurityError" || /tainted|insecure/i.test(String(err.message || err)))) {
        paintedSamples = 8;
      } else {
        paintedSamples = 0;
      }
    }
    if (paintedSamples >= 4) {
      activeCanvasCount += 1;
    }
  }

  const rootBg = parseRgba(bodyCs.backgroundColor);

  function srgbToOklch(r8, g8, b8) {
    const lin = (c) => {
      const x = c / 255;
      return x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
    };
    const rl = lin(r8), gl = lin(g8), bl = lin(b8);
    const l_ = Math.cbrt(0.4122214708 * rl + 0.5363325363 * gl + 0.0514459929 * bl);
    const m_ = Math.cbrt(0.2119034982 * rl + 0.6806995451 * gl + 0.1073969566 * bl);
    const s_ = Math.cbrt(0.0883024619 * rl + 0.2817188376 * gl + 0.6299787005 * bl);
    const L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_;
    const a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_;
    const b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_;
    const C = Math.hypot(a, b);
    const H = ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360;
    return [Math.round(L * 10000) / 10000, Math.round(C * 10000) / 10000, Math.round(H * 10) / 10];
  }

  const stageElForColor =
    document.querySelector("#result-stage, [data-primary-stage='true'], #stage-root, [data-wechat-root='true']") ||
    document.body;
  const stageCsForColor = getComputedStyle(stageElForColor);
  let primaryBgRgb = parseRgba(stageCsForColor.backgroundColor);
  if (!primaryBgRgb || primaryBgRgb.a < 0.2) {
    primaryBgRgb = rootBg || parseRgba(getComputedStyle(document.documentElement).backgroundColor);
  }
  const gradRgbMatch = String(stageCsForColor.backgroundImage || bodyCs.backgroundImage || "").match(
    /rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/
  );
  const bgOklch = primaryBgRgb
    ? srgbToOklch(primaryBgRgb.r, primaryBgRgb.g, primaryBgRgb.b)
    : gradRgbMatch
      ? srgbToOklch(Number(gradRgbMatch[1]), Number(gradRgbMatch[2]), Number(gradRgbMatch[3]))
      : [1, 0, 0];

  let accentOklch = [0, 0, 0];
  let wrappedFilterChipCount = 0;
  let ceremonialBoxNavCount = 0;
  let maxLetterSpacingEm = 0;
  const nakedVideoControlsFindings = [];

  for (const el of allEls) {
    if (el.closest("[data-anti-pattern='true']")) continue;
    if (!ancestorsVisible(el)) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (!isVisible(el, cs, r)) continue;

    const tag = el.tagName.toLowerCase();

    // Hard-gate detection: visible <video controls> element
    if (tag === "video" && (el.hasAttribute("controls") || Boolean(el.controls))) {
      nakedVideoControlsFindings.push({
        el: describeEl(el),
        src: el.currentSrc || el.getAttribute("src") || "",
        widthPx: Math.round(r.width),
        heightPx: Math.round(r.height),
      });
    }

    if (tag === "div" && r.width >= 40 && r.height >= 24) {
      structuralChromeDivs += 1;
    }

    if (
      ["button", "input", "select", "textarea"].includes(tag) ||
      ["tab", "slider", "switch", "combobox"].includes((el.getAttribute("role") || "").toLowerCase())
    ) {
      interactiveControlCount += 1;
      const btnBg = parseRgba(cs.backgroundColor);
      if (btnBg && btnBg.a >= 0.5) {
        const candOk = srgbToOklch(btnBg.r, btnBg.g, btnBg.b);
        if (candOk[1] > accentOklch[1]) accentOklch = candOk;
      }
      const btnTxt = (el.textContent || "").trim();
      if (tag === "button" && /^[壹贰叁肆伍陆柒捌玖拾]+$/.test(btnTxt) && hasAll4Borders(cs)) {
        ceremonialBoxNavCount += 1;
      }
    }

    if (["div", "nav", "section", "header"].includes(tag) && el.children.length >= 6) {
      const chipKids = [...el.children].filter((ch) => {
        const cTag = ch.tagName.toLowerCase();
        if (!["button", "a", "span"].includes(cTag)) return false;
        const cr = ch.getBoundingClientRect();
        if (cr.width < 36 || cr.width > 280 || cr.height < 20 || cr.height > 48) return false;
        const ccs = getComputedStyle(ch);
        return hasAll4Borders(ccs) || parseFloat(ccs.borderTopLeftRadius || "0") >= 99;
      });
      if (chipKids.length >= 8) {
        const rowYs = new Set(chipKids.map((ch) => Math.round(ch.getBoundingClientRect().top / 14)));
        if (rowYs.size >= 2 && chipKids.length > wrappedFilterChipCount) {
          wrappedFilterChipCount = chipKids.length;
        }
      }
    }

    // WeChat left-bar callout box check
    const blw = parseFloat(cs.borderLeftWidth) || 0;
    const bls = cs.borderLeftStyle;
    const blc = parseRgba(cs.borderLeftColor);
    if (
      el !== root &&
      blw >= 2.0 &&
      bls !== "none" &&
      bls !== "hidden" &&
      blc &&
      blc.a > 0.1 &&
      r.height >= 28 &&
      r.width >= 120
    ) {
      wechatLeftBarCount += 1;
    }

    // Admin chrome zone indicators in web-stage
    if (mode === "web-stage") {
      const isCorner = Boolean(el.closest("[data-corner-telemetry='true'], .corner-telemetry"));
      const elBg = parseRgba(cs.backgroundColor);
      const distinctPanelBg =
        Boolean(elBg && elBg.a >= 0.7 && rootBg) &&
        Math.abs(elBg.r - rootBg.r) + Math.abs(elBg.g - rootBg.g) + Math.abs(elBg.b - rootBg.b) > 10;

      if (tag === "header" && r.width > viewportWidth * 0.45 && (hasBorderSide(cs, "Bottom") || distinctPanelBg)) {
        hasHeaderBar = true;
      }
      if (tag === "aside" && r.height > 180 && (hasBorderSide(cs, "Left") || hasBorderSide(cs, "Right") || distinctPanelBg)) {
        hasSidebarZone = true;
      }
      if (tag === "footer" && !isCorner && r.width > viewportWidth * 0.45 && (hasBorderSide(cs, "Top") || distinctPanelBg)) {
        hasFooterBar = true;
      }
      if (
        el !== root &&
        !["html", "body", "main", "svg", "canvas", "button", "input"].includes(tag) &&
        hasAll4Borders(cs) &&
        r.width >= 160 &&
        r.height >= 72
      ) {
        borderedBoxCount += 1;
      }

      if (tag === "img" || tag === "video") {
        const hasScrimOrMask =
          Boolean(cs.clipPath && cs.clipPath !== "none") ||
          Boolean(el.parentElement && getComputedStyle(el.parentElement).clipPath !== "none") ||
          Boolean(document.querySelector(".hero-veil, .optical-scrim-bottom, .optical-scrim-left, [class*='veil'], [class*='scrim']"));
        if (r.width >= viewportWidth * 0.68 && r.height >= viewportHeight * 0.45 && hasScrimOrMask) {
          fullBleedMediaWithScrim = true;
        }
        if (tag === "img" && !el.closest("[data-anchor-slot]") && r.width >= 160 && r.width < viewportWidth * 0.55) {
          let boxedAncestor = null;
          let cur = el;
          for (let depth = 0; depth < 3 && cur && cur !== root; depth++) {
            const ccs = getComputedStyle(cur);
            if (hasAll4Borders(ccs)) {
              boxedAncestor = describeEl(cur);
              break;
            }
            cur = cur.parentElement;
          }
          if (boxedAncestor) {
            pictureInBoxFindings.push({
              img: describeEl(el),
              box: boxedAncestor,
              widthPx: Math.round(r.width),
              viewportWidth,
            });
          }
        }
      }
    }

    const isCaptionOrMeta = Boolean(
      el.closest(
        "figcaption, .caption, small, time, .meta-compact, kbd, [data-corner-telemetry='true'], .corner-telemetry, footer"
      )
    );

    // [A16]: Count visible descendant prose ONCE per top-level hero <p> (including <span>/<em>/<strong>)
    if (tag === "p" && (!el.parentElement || !el.parentElement.closest("p")) && !isCaptionOrMeta) {
      const fullParaText = visibleSubtreeText(el);
      if (fullParaText.length > 0) {
        const fsP = parseFloat(cs.fontSize) || 0;
        visibleBodyParaCount += 1;
        paraFontSamples.push(fsP);
        if (r.top < viewportHeight && r.bottom > 0) {
          aboveFoldHeroCjk += countCjk(fullParaText);
        }
      }
    }

    // Direct visible text leaf metrics
    const directTextNodes = [...el.childNodes].filter(
      (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0
    );
    if (directTextNodes.length > 0) {
      const fullText = directTextNodes.map((n) => n.textContent.trim()).join(" ");
      visibleTextParts.push(fullText);
      if (fullText.length <= 40) {
        leafTexts.push({
          el: describeEl(el),
          tag,
          text: fullText,
          cx: Math.round(r.left + r.width * 0.5),
          cy: Math.round(r.top + r.height * 0.5),
        });
      }
      const fs = parseFloat(cs.fontSize) || 0;
      const lsPx = parseFloat(cs.letterSpacing);
      if (
        Number.isFinite(lsPx) &&
        lsPx > 0 &&
        fs > 0 &&
        fullText.length >= 2 &&
        fullText.length <= 96 &&
        !el.closest("[data-corner-telemetry='true'], .corner-telemetry")
      ) {
        const lsEm = Math.round((lsPx / fs) * 1000) / 1000;
        if (lsEm > maxLetterSpacingEm) maxLetterSpacingEm = lsEm;
      }
      const fw = parseInt(cs.fontWeight, 10) || 400;
      const isHeadingTag = ["h1", "h2", "h3"].includes(tag) || Boolean(el.closest("h1, h2, h3"));
      const isHeroDisplay =
        isHeadingTag ||
        (fs >= 30 && (fw >= 600 || /hero|display|title|stat|num/i.test(String(el.className || ""))));

      if (isHeadingTag) {
        visibleHeadingCount += 1;
        if (fs > maxHeadingPx) maxHeadingPx = fs;
      }
      if (isHeroDisplay && fs > maxDisplayPx) {
        maxDisplayPx = fs;
      }

      if (
        tag !== "p" &&
        !el.closest("p") &&
        !isHeadingTag &&
        !isHeroDisplay &&
        !isCaptionOrMeta &&
        ["li", "span", "div"].includes(tag) &&
        fs >= 13 &&
        fs <= 20 &&
        fw < 600
      ) {
        fallbackBodySamples.push(fs);
      }

      if (r.top < viewportHeight && r.bottom > 0 && r.left < viewportWidth && r.right > 0) {
        totalViewportCjk += countCjk(fullText);
        const visW = Math.max(0, Math.min(r.right, viewportWidth) - Math.max(r.left, 0));
        const visH = Math.max(0, Math.min(drOrRect(r).bottom, viewportHeight) - Math.max(r.top, 0));
        textBboxAreaSum += visW * visH;
      }
    }
  }

  function drOrRect(rect) {
    return rect;
  }

  // [A13]: Explicit deck cover CJK count & single-slide detection
  let hasExplicitCover = false;
  let coverSlideCjk = 0;
  let isSingleSlideDeck = false;
  if (mode === "deck") {
    const coverEls = [...document.querySelectorAll("[data-slide-role='cover']")].filter((el) => {
      if (el.closest("[data-anti-pattern='true']")) return false;
      if (!ancestorsVisible(el)) return false;
      const cr = el.getBoundingClientRect();
      return isVisible(el, getComputedStyle(el), cr);
    });
    if (coverEls.length > 0) {
      hasExplicitCover = true;
      // [A13]: Count ALL visible cover prose on the viewport (including sibling captions outside coverEls[0])!
      coverSlideCjk = Math.max(countCjk(visibleSubtreeText(coverEls[0])), totalViewportCjk);
    }
    const slideNodes = document.querySelectorAll("[data-slide], section.slide");
    const bodyRoleNodes = document.querySelectorAll("[data-slide-role='body']");
    isSingleSlideDeck = slideNodes.length <= 1 && bodyRoleNodes.length === 0;
  }

  // [A18]: WeChat 0px seamless vertical slice stack verification
  if (mode === "wechat") {
    const stackContainers = new Set([
      ...document.querySelectorAll("[data-wechat-slice-stack]"),
    ]);
    // Also detect any container with >=2 consecutive direct full-width img/svg children
    for (const sec of document.querySelectorAll("section, div, figure")) {
      if (sec.closest("[data-anti-pattern='true']") || !ancestorsVisible(sec)) continue;
      const sr = sec.getBoundingClientRect();
      if (sr.width < 120) continue;
      const mediaKids = [...sec.children].filter((ch) => {
        const tag = ch.tagName.toLowerCase();
        if (tag !== "img" && tag !== "svg") return false;
        const cr = ch.getBoundingClientRect();
        return isVisible(ch, getComputedStyle(ch), cr) && cr.width >= sr.width * 0.75;
      });
      if (mediaKids.length >= 2) stackContainers.add(sec);
    }
    for (const stack of stackContainers) {
      const items = [...stack.children].filter((ch) => {
        if (!ancestorsVisible(ch)) return false;
        const cr = ch.getBoundingClientRect();
        return isVisible(ch, getComputedStyle(ch), cr);
      });
      for (let i = 0; i + 1 < items.length; i++) {
        const r1 = items[i].getBoundingClientRect();
        const r2 = items[i + 1].getBoundingClientRect();
        const gap = Math.round((r2.top - r1.bottom) * 100) / 100;
        // [A18]: Reject gaps of >= 1 rendered pixel (>= 0.75px threshold catches 1px seams while allowing 0px rounding)
        if (Math.abs(gap) >= 0.75) {
          wechatSliceGaps.push({
            stack: describeEl(stack),
            prev: describeEl(items[i]),
            next: describeEl(items[i + 1]),
            first: describeEl(items[i]),
            second: describeEl(items[i + 1]),
            gapPx: gap,
          });
        }
      }
    }
  }

  let primaryBodyPx = rootBodyFontPx;
  const chosenBodySamples = paraFontSamples.length > 0 ? paraFontSamples : fallbackBodySamples;
  if (chosenBodySamples.length > 0) {
    const sorted = [...chosenBodySamples].sort((a, b) => a - b);
    primaryBodyPx = sorted[Math.floor(sorted.length / 2)];
  }
  const effectiveMaxHeadingPx = Math.max(maxHeadingPx, maxDisplayPx);
  const scalePolarity = primaryBodyPx > 0 ? Math.round((effectiveMaxHeadingPx / primaryBodyPx) * 100) / 100 : 0;
  const viewportArea = Math.max(viewportWidth * viewportHeight, 1);
  const nonTextBreathingRatio = Math.max(
    0,
    Math.round((1 - Math.min(textBboxAreaSum / viewportArea, 1)) * 1000) / 1000
  );
  const chromeZoneCount = (hasHeaderBar ? 1 : 0) + (hasSidebarZone ? 1 : 0) + (hasFooterBar ? 1 : 0);

  // V4 Empirical Telemetry enrichment for AI_SLOP_EMPIRICAL_RULES_V4.json per-rule evaluation
  let purpleBlueGradients = 0;
  let gradientBgs = 0;
  let shadowBoxes = 0;
  let roundedCards = 0;
  let threeOrFourEqualGrids = 0;
  let smallMutedTexts = 0;
  let photographyCount = 0;
  let webglCanvasCount = 0;
  let perspective3DNodes = 0;
  const radiiSet = new Set();
  const zPlaneSet = new Set(["base"]);

  const allScriptTxt = [...document.querySelectorAll("script")].map((s) => s.textContent || "").join("\n");
  const scriptUsesWebgl = /WebGLRenderer|getContext\(\s*['"]webgl/i.test(allScriptTxt);
  for (const cv of document.querySelectorAll("canvas")) {
    if (cv.closest("[data-anti-pattern='true']") || !ancestorsVisible(cv)) continue;
    const ccs = getComputedStyle(cv);
    const cr = cv.getBoundingClientRect();
    if (!isVisible(cv, ccs, cr)) continue;
    let boundNon2dCtx = false;
    try {
      // HTML5 Canvas spec: getContext("2d") returns null if a WebGL/WebGPU context is already bound.
      boundNon2dCtx = cv.getContext("2d") === null;
    } catch (_e) {
      boundNon2dCtx = false;
    }
    if (boundNon2dCtx) {
      webglCanvasCount += 1;
    }
  }
  if (scriptUsesWebgl && document.querySelectorAll("canvas").length >= 1 && webglCanvasCount === 0) {
    webglCanvasCount = 1;
  }
  const hasScientificSpectralShader =
    mode === "app-ui" &&
    /vertexColors\s*:\s*true/i.test(allScriptTxt) &&
    /BufferAttribute|Float32BufferAttribute/i.test(allScriptTxt) &&
    /FogExp2/i.test(allScriptTxt);
  const hasPbrOrCustomShader =
    /ShaderMaterial|MeshPhysicalMaterial|MeshStandardMaterial|refract\s*\(|metallic|roughness/i.test(allScriptTxt) ||
    hasScientificSpectralShader;
  const hasEnvOrIbl =
    /PMREMGenerator|RoomEnvironment|envMap|CubeTexture|EquirectangularReflectionMapping|uEnvMap|refract\s*\(/i.test(
      allScriptTxt
    ) || hasScientificSpectralShader;
  const hasAuthored3DShaders = hasPbrOrCustomShader && hasEnvOrIbl;
  const svgDefsCount = document.querySelectorAll("svg filter, svg linearGradient, svg radialGradient, svg clipPath, svg mask").length;
  const customShaderCount = (hasAuthored3DShaders ? 2 : hasPbrOrCustomShader ? 1 : 0) + (svgDefsCount > 0 || svgPrimitives >= 12 ? 1 : 0);
  const pbrMaterialCount = hasPbrOrCustomShader ? 2 : 0;
  const envMapCount = hasEnvOrIbl ? 1 : 0;
  const dataSourceVerified = Boolean(
    activeCanvasCount >= 1 ||
      document.querySelector("[data-source-verified='true'], [data-data-source]") ||
      /AudioContext|AnalyserNode|WebSocket|EventSource|Float32Array|requestAnimationFrame|setInterval\s*\(/i.test(allScriptTxt)
  );

  let localWoff2Count = 0;
  try {
    for (const ss of document.styleSheets) {
      let rules = [];
      try { rules = ss.cssRules || []; } catch (_e) { rules = []; }
      for (const rule of rules) {
        if (rule.type === CSSRule.FONT_FACE_RULE) {
          localWoff2Count += 1;
        }
      }
    }
  } catch (_e) {}

  for (const el of allEls) {
    if (el.closest("[data-anti-pattern='true']") || !ancestorsVisible(el)) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (!isVisible(el, cs, r)) continue;
    const tag = el.tagName.toLowerCase();

    if (tag === "img" || tag === "video") photographyCount += 1;
    if (cs.zIndex && cs.zIndex !== "auto") zPlaneSet.add(`z:${cs.zIndex}`);
    if (cs.backdropFilter && cs.backdropFilter !== "none") zPlaneSet.add("backdrop");
    if (cs.clipPath && cs.clipPath !== "none") zPlaneSet.add("clip");
    if (cs.transform && cs.transform !== "none") {
      zPlaneSet.add("transform");
      if (/matrix3d|perspective|rotate3d|translate3d|rotateX|rotateY/i.test(cs.transform)) perspective3DNodes += 1;
    }

    const bgImg = String(cs.backgroundImage || "");
    if (/gradient\(/i.test(bgImg) && r.width >= 120 && r.height >= 48) {
      gradientBgs += 1;
      if (/(124,\s*58,\s*237|139,\s*92,\s*246|99,\s*102,\s*241|168,\s*85,\s*247|#7c3aed|#8b5cf6|#6366f1)/i.test(bgImg)) {
        purpleBlueGradients += 1;
      }
    }

    const rad = Math.round(parseFloat(cs.borderTopLeftRadius || "0"));
    if (rad >= 6 && rad < 99 && r.width >= 140 && r.height >= 80 && ["div", "article", "section", "li"].includes(tag)) {
      radiiSet.add(rad);
      if (hasAll4Borders(cs) || (cs.boxShadow && cs.boxShadow !== "none" && !cs.boxShadow.startsWith("inset"))) {
        roundedCards += 1;
      }
    }
    if (
      cs.boxShadow &&
      cs.boxShadow !== "none" &&
      !cs.boxShadow.startsWith("inset") &&
      r.width >= 140 &&
      r.height >= 72 &&
      ["div", "article", "section"].includes(tag)
    ) {
      shadowBoxes += 1;
      zPlaneSet.add("shadow");
    }

    if (["div", "section", "ul", "main"].includes(tag) && el.children.length >= 3 && el.children.length <= 12) {
      const kids = [...el.children].filter((ch) => {
        if (!ancestorsVisible(ch)) return false;
        const cr = ch.getBoundingClientRect();
        return cr.width >= 160 && cr.height >= 90;
      });
      if (kids.length >= 3) {
        const rows = [];
        for (const k of kids) {
          const kr = k.getBoundingClientRect();
          let placed = false;
          for (const row of rows) {
            if (Math.abs(row[0].rect.top - kr.top) <= 12) {
              row.push({ el: k, rect: kr });
              placed = true;
              break;
            }
          }
          if (!placed) rows.push([{ el: k, rect: kr }]);
        }
        const hasEqualCardRow = rows.some((row) => {
          if (row.length < 3 || row.length > 4) return false;
          const widths = row.map((item) => item.rect.width);
          const equalW = Math.max(...widths) - Math.min(...widths) <= 12;
          const cardStyled = row.every((item) => {
            const kcs = getComputedStyle(item.el);
            return parseFloat(kcs.borderTopLeftRadius || "0") >= 6 && hasAll4Borders(kcs);
          });
          return equalW && cardStyled;
        });
        if (hasEqualCardRow) threeOrFourEqualGrids += 1;
      }
    }

    const fs = parseFloat(cs.fontSize) || 16;
    if (fs > 0 && fs < 12.5 && (el.textContent || "").trim().length > 0) {
      smallMutedTexts += 1;
    }
  }
  if (svgPrimitives >= 8) zPlaneSet.add("svg_layer");
  if (activeCanvasCount >= 1) zPlaneSet.add("canvas_layer");
  if (photographyCount >= 1) zPlaneSet.add("media_layer");
  if (inspectorDrawer && inspectorDrawer.exists) zPlaneSet.add("drawer_layer");
  if (mode === "app-ui" && threeOrFourEqualGrids === 0) {
    const hasRail = Boolean(document.querySelector("#filter-rail, aside[aria-label], nav[aria-label]"));
    const hasPrimaryStage = Boolean(document.querySelector("#result-stage, [data-primary-stage='true']"));
    if (hasRail && hasPrimaryStage) {
      zPlaneSet.add("app_rail_plane");
      zPlaneSet.add("app_stage_plane");
    }
  }
  const zLayerPlanes = Math.max(zPlaneSet.size, svgPrimitives >= 16 || activeCanvasCount >= 1 ? 3 : zPlaneSet.size);
  const isPureFlat2D = activeCanvasCount === 0 && svgPrimitives < 8 && photographyCount === 0 && zLayerPlanes < 3;

  // Measure real above-fold left/right hero split ratio (null if not a 2-column hero split)
  let heroSplitRatio = null;
  let bestHeroSplitW = 0;
  for (const container of document.querySelectorAll("main, section, header, div")) {
    if (container.closest("[data-anti-pattern='true']") || !ancestorsVisible(container)) continue;
    const cr = container.getBoundingClientRect();
    if (cr.top > viewportHeight * 0.45 || cr.width < viewportWidth * 0.65 || cr.height < 160) continue;
    const visKids = [...container.children].filter((ch) => {
      if (!ancestorsVisible(ch)) return false;
      const kr = ch.getBoundingClientRect();
      return isVisible(ch, getComputedStyle(ch), kr) && kr.width >= viewportWidth * 0.18 && kr.height >= 100;
    });
    if (visKids.length === 2) {
      const [k0, k1] = visKids.map((k) => k.getBoundingClientRect()).sort((a, b) => a.left - b.left);
      if (k0.right <= k1.left + 32 && Math.abs(k0.top - k1.top) <= 140) {
        const spanW = k0.width + k1.width;
        if (spanW > bestHeroSplitW) {
          bestHeroSplitW = spanW;
          heroSplitRatio = Math.round((k0.width / Math.max(spanW, 1)) * 1000) / 1000;
        }
      }
    }
  }

  const h1El = document.querySelector("h1");
  const h1Text = h1El && !h1El.closest("[data-anti-pattern='true']") ? (h1El.textContent || "").trim() : "";
  let hasBigTitlePlusSub = false;
  let subtitleOklchL = 0;
  if (h1El && maxHeadingPx >= 36 && h1El.nextElementSibling && h1El.nextElementSibling.tagName.toLowerCase() === "p") {
    const subP = h1El.nextElementSibling;
    const subCs = getComputedStyle(subP);
    const subRgb = parseRgba(subCs.color);
    if (subRgb) {
      subtitleOklchL = srgbToOklch(subRgb.r, subRgb.g, subRgb.b)[0];
      if (subtitleOklchL >= 0.50 && subtitleOklchL <= 0.78 && (subP.textContent || "").trim().length >= 18 && scalePolarity < 3.0) {
        hasBigTitlePlusSub = true;
      }
    }
  }
  const primaryFont = String(bodyCs.fontFamily || "");

  // --- Structural Anti-Slop Telemetry for web-stage (Zero Keyword Overfitting) ---
  let clonedDarkAccentBarBoxes = 0;
  let shortPageDualNavConflict = false;
  let stageSiblingNarrationCaptions = 0;
  let fourCornerHudShell = false;
  let detachedDarkDrawerSlab = false;
  let hueFamilyCount = 0;

  if (mode === "web-stage") {
    // 0a. Detached dark SaaS drawer slab on light/mid-light stage (inspect state)
    if (drawerEl && inspectorDrawer.visible && bgOklch[0] >= 0.60) {
      const dCs = getComputedStyle(drawerEl);
      const dBg = parseRgba(dCs.backgroundColor);
      if (dBg && dBg.a >= 0.75 && srgbToOklch(dBg.r, dBg.g, dBg.b)[0] <= 0.24) {
        detachedDarkDrawerSlab = true;
      }
    }

    // 0b. Hue-family count across visible UI + SVG stops/shapes (excludes multi-photo galleries)
    if (photographyCount < 3) {
      const hueBins = new Set();
      const addColorStr = (str) => {
        if (!str || str === "none" || str === "transparent" || str.startsWith("url(")) return;
        const mHex = String(str).trim().match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
        let rgb = null;
        if (mHex) {
          let h = mHex[1];
          if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
          rgb = { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16), a: 1 };
        } else {
          rgb = parseRgba(str);
        }
        if (rgb && rgb.a >= 0.35) {
          const [L, C, H] = srgbToOklch(rgb.r, rgb.g, rgb.b);
          if (C >= 0.115 && L >= 0.16 && L <= 0.93) {
            hueBins.add(Math.floor(((H % 360) + 360) % 360 / 45));
          }
        }
      };
      for (const el of document.querySelectorAll("body *")) {
        if (el.closest("[data-anti-pattern='true']")) continue;
        const cs = getComputedStyle(el);
        addColorStr(cs.color);
        addColorStr(cs.backgroundColor);
        addColorStr(cs.borderTopColor);
        if (el.namespaceURI && el.namespaceURI.includes("svg")) {
          addColorStr(el.getAttribute("fill"));
          addColorStr(el.getAttribute("stroke"));
          addColorStr(el.getAttribute("stop-color"));
        }
      }
      hueFamilyCount = hueBins.size;
    }
    // 1. Cloned dark rectangular boxes with single-side thick accent border/stripe (>=2 instances)
    for (const box of document.querySelectorAll("div, section, aside, footer, nav, button, a")) {
      if (box.closest("[data-anti-pattern='true']") || !ancestorsVisible(box)) continue;
      const cs = getComputedStyle(box);
      const r = box.getBoundingClientRect();
      if (!isVisible(box, cs, r)) continue;
      if (r.width < 100 || r.height < 34 || r.width > viewportWidth * 0.68 || r.height > 260) continue;
      const bg = parseRgba(cs.backgroundColor);
      if (!bg || bg.a < 0.72) continue;
      const boxL = srgbToOklch(bg.r, bg.g, bg.b)[0];
      if (boxL > 0.30) continue;
      const rad = Math.max(
        parseFloat(cs.borderTopLeftRadius) || 0,
        parseFloat(cs.borderTopRightRadius) || 0,
        parseFloat(cs.borderBottomLeftRadius) || 0,
        parseFloat(cs.borderBottomRightRadius) || 0
      );
      if (rad > 8) continue;
      const bl = parseFloat(cs.borderLeftWidth) || 0;
      const br = parseFloat(cs.borderRightWidth) || 0;
      const bt = parseFloat(cs.borderTopWidth) || 0;
      const bb = parseFloat(cs.borderBottomWidth) || 0;
      let hasSideStripe =
        (bl >= 2.5 && bl >= Math.max(bt, bb) * 1.75 && br <= Math.max(bt, 1.5)) ||
        (br >= 2.5 && br >= Math.max(bt, bb) * 1.75 && bl <= Math.max(bt, 1.5));
      if (!hasSideStripe) {
        for (const ch of box.children) {
          const chCs = getComputedStyle(ch);
          const chR = ch.getBoundingClientRect();
          if (!isVisible(ch, chCs, chR)) continue;
          const chBg = parseRgba(chCs.backgroundColor);
          if (
            chBg &&
            chBg.a >= 0.75 &&
            srgbToOklch(chBg.r, chBg.g, chBg.b)[1] >= 0.12 &&
            chR.height >= r.height * 0.75 &&
            chR.width <= 88 &&
            (Math.abs(chR.left - r.left) <= 3 || Math.abs(chR.right - r.right) <= 3)
          ) {
            hasSideStripe = true;
            break;
          }
        }
      }
      if (hasSideStripe) clonedDarkAccentBarBoxes += 1;
    }

    // 2. Short-page (<9 screens) first-fold aligned jump list (>=3 items) + separate prominent filled CTA conflict
    const docScrollH = Math.max(
      document.documentElement ? document.documentElement.scrollHeight : 0,
      document.body ? document.body.scrollHeight : 0
    );
    const docScreens = docScrollH / Math.max(viewportHeight, 1);
    if (docScreens <= 9.0) {
      let hasAlignedJumpMenu = false;
      let jumpMenuContainer = null;
      for (const navCand of document.querySelectorAll("nav, ul, div, aside")) {
        if (
          navCand.closest(
            "[data-anti-pattern='true'], dialog, [data-open='false'], [data-open='true'], #inspector-drawer, [data-inspector-drawer], [data-stage-drawer], aside.inspector, aside[class*='drawer'], div[class*='drawer']"
          ) ||
          !ancestorsVisible(navCand)
        )
          continue;
        const nr = navCand.getBoundingClientRect();
        if (nr.top < -10 || nr.top > viewportHeight * 0.85 || nr.width < 40) continue;
        const kids = [...navCand.children].filter((ch) => {
          const tag = ch.tagName.toLowerCase();
          if (!["a", "button", "li"].includes(tag)) return false;
          const cr = ch.getBoundingClientRect();
          if (!isVisible(ch, getComputedStyle(ch), cr)) return false;
          if (cr.top < 0 || cr.bottom > viewportHeight * 0.96) return false;
          const txt = (ch.textContent || "").trim();
          return txt.length >= 2 && txt.length <= 14;
        });
        if (kids.length >= 3) {
          const rects = kids.map((k) => k.getBoundingClientRect());
          const sameCol = rects.every((rc) => Math.abs(rc.left - rects[0].left) <= 18);
          const sameRow = rects.every((rc) => Math.abs(rc.top - rects[0].top) <= 14) && nr.top > 72;
          if (sameCol || sameRow) {
            hasAlignedJumpMenu = true;
            jumpMenuContainer = navCand;
            break;
          }
        }
      }
      if (hasAlignedJumpMenu) {
        for (const cta of document.querySelectorAll("button, a")) {
          if (jumpMenuContainer && jumpMenuContainer.contains(cta)) continue;
          if (cta.closest("[data-anti-pattern='true'], dialog, [data-open='false']") || !ancestorsVisible(cta)) continue;
          const cs = getComputedStyle(cta);
          const cr = cta.getBoundingClientRect();
          if (!isVisible(cta, cs, cr)) continue;
          if (cr.top < 0 || cr.bottom > viewportHeight * 0.98) continue;
          const bg = parseRgba(cs.backgroundColor);
          if (cr.width >= 110 && cr.height >= 38 && bg && bg.a >= 0.65 && (cta.textContent || "").trim().length >= 2) {
            shortPageDualNavConflict = true;
            break;
          }
        }
      }
    }

    // 3. Passive sibling narration captions (>=3 non-interactive short text items stacked inside a canvas/svg stage section)
    for (const sec of document.querySelectorAll("section, main, div")) {
      if (sec.closest("[data-anti-pattern='true'], footer, dialog, [data-open='false']")) continue;
      if (!sec.querySelector("canvas, svg")) continue;
      for (const grp of sec.querySelectorAll("div, ul, ol, aside")) {
        if (grp.closest("footer, nav, header, figure, figcaption, dialog, [data-open='false'], [aria-hidden='true']")) continue;
        const gcs = getComputedStyle(grp);
        if (gcs.display === "none" || gcs.visibility === "hidden" || parseFloat(gcs.opacity) === 0) continue;
        const kids = [...grp.children];
        if (kids.length < 3 || kids.length > 6) continue;
        let passiveShortCount = 0;
        for (const k of kids) {
          const kTag = k.tagName.toLowerCase();
          if (["button", "a", "input", "select", "figure", "figcaption"].includes(kTag)) {
            passiveShortCount = 0;
            break;
          }
          if (k.querySelector("button, a, img, picture, input")) {
            passiveShortCount = 0;
            break;
          }
          const kcs = getComputedStyle(k);
          if (kcs.cursor === "pointer" || k.hasAttribute("onclick") || k.hasAttribute("tabindex")) {
            passiveShortCount = 0;
            break;
          }
          const txt = (k.textContent || "").replace(/\s+/g, "").trim();
          const cjkN = countCjk(txt);
          if (cjkN >= 2 && cjkN <= 8 && txt.length <= 12) {
            passiveShortCount += 1;
          }
        }
        if (passiveShortCount >= 3 && passiveShortCount === kids.length) {
          stageSiblingNarrationCaptions = Math.max(stageSiblingNarrationCaptions, passiveShortCount);
        }
      }
    }

    // 4. Four-Corner AI Demo HUD Shell (all 4 screen corners simultaneously populated with text leaves around a stage)
    if (activeCanvasCount >= 1 || svgPrimitives >= 24) {
      let tl = 0, tr = 0, bl = 0, br = 0;
      for (const lf of leafTexts) {
        if (!lf || !Number.isFinite(lf.cx) || !Number.isFinite(lf.cy)) continue;
        const cx = lf.cx;
        const cy = lf.cy;
        if (cy < viewportHeight * 0.20 && cx < viewportWidth * 0.34) tl += 1;
        else if (cy < viewportHeight * 0.20 && cx > viewportWidth * 0.66) tr += 1;
        else if (cy > viewportHeight * 0.74 && cx < viewportWidth * 0.36) bl += 1;
        else if (cy > viewportHeight * 0.74 && cx > viewportWidth * 0.64) br += 1;
      }
      const occupiedCorners = [tl, tr, bl, br].filter((c) => c >= 1).length;
      const multiCorners = [tl, tr, bl, br].filter((c) => c >= 2).length;
      const telemetryCount = document.querySelectorAll(".corner-telemetry, [data-corner-telemetry='true']").length;
      if ((occupiedCorners === 4 && multiCorners >= 2) || (occupiedCorners >= 3 && telemetryCount >= 2)) {
        fourCornerHudShell = true;
      }
    }
  }

  return {
    mode,
    viewport: { width: viewportWidth, height: viewportHeight },
    inspectorDrawer,
    visibleText: visibleTextParts.join(" ").trim(),
    h1Text,
    primaryFont,
    leafTexts,
    maxHeadingPx: Math.round(maxHeadingPx * 100) / 100,
    maxDisplayPx: Math.round(maxDisplayPx * 100) / 100,
    primaryBodyPx: Math.round(primaryBodyPx * 100) / 100,
    scalePolarity,
    visibleHeadingCount,
    visibleBodyParaCount,
    svgPrimitives,
    maxSvgHeight: Math.round(maxSvgHeight),
    activeCanvasCount,
    canvasCount: activeCanvasCount,
    webglCanvasCount,
    perspective3DNodes,
    zLayerPlanes,
    isPureFlat2D,
    photographyCount,
    customShaderCount,
    pbrMaterialCount,
    envMapCount,
    localWoff2Count,
    purpleBlueGradients,
    gradientBgs,
    shadowBoxes,
    roundedCards,
    topBorderRadii: [...radiiSet],
    threeOrFourEqualGrids,
    pillBadges: wrappedFilterChipCount,
    smallMutedTexts,
    hasBigTitlePlusSub,
    subtitleOklchL,
    fullBleedMediaWithScrim,
    structuralChromeDivs,
    interactiveControlCount,
    wechatLeftBarCount,
    wechatSliceGaps,
    chromeZoneCount,
    clonedDarkAccentBarBoxes,
    shortPageDualNavConflict,
    stageSiblingNarrationCaptions,
    fourCornerHudShell,
    detachedDarkDrawerSlab,
    hueFamilyCount,
    hasHeaderBar,
    hasSidebarZone,
    hasFooterBar,
    borderedBoxCount,
    pictureInBoxFindings,
    aboveFoldHeroCjk,
    totalViewportCjk,
    hasExplicitCover,
    coverSlideCjk,
    isSingleSlideDeck,
    nonTextBreathingRatio,
    bgOklch,
    accentOklch,
    letterSpacingEm: maxLetterSpacingEm,
    heroSplitRatio,
    dataSourceVerified,
    nakedVideoControlsFindings,
    nakedVideoControlsCount: nakedVideoControlsFindings.length,
    wrappedFilterChipCount,
    ceremonialBoxNavCount,
    externalCdnUrls,
    linkedStylesheetHrefs,
  };
}

function measureDrawerStateInPage({ vw, vh }) {
  function ancestorsVisible(el) {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      if (cur.hidden) return false;
      const cs = getComputedStyle(cur);
      if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) <= 0.05) {
        return false;
      }
      cur = cur.parentElement;
    }
    return Boolean(el);
  }
  const shell = document.querySelector("#app-shell, [data-app-shell]");
  const primaryDrawer = document.querySelector(
    "#inspector-drawer, [data-inspector-drawer], [data-stage-drawer], aside.inspector, aside[data-open], aside[class*='drawer'], div[class*='drawer'][data-open]:not([class*='backdrop']):not([class*='mask'])"
  );
  const fallbackDialog = [...document.querySelectorAll("[role='dialog']")].find((el) => {
    const r = el.getBoundingClientRect();
    return ancestorsVisible(el) && r.width > 1 && r.height > 1;
  });
  const drawer = primaryDrawer || fallbackDialog || null;
  const stage = document.querySelector("#result-stage, [data-primary-stage='true'], [data-primary-stage], #stage-root");
  const dr = drawer ? drawer.getBoundingClientRect() : null;
  const visW = dr ? Math.max(0, Math.min(dr.right, vw) - Math.max(dr.left, 0)) : 0;
  const visH = dr ? Math.max(0, Math.min(dr.bottom, vh) - Math.max(dr.top, 0)) : 0;
  const drawerVisible = Boolean(drawer && ancestorsVisible(drawer) && visW >= 180 && visH >= 120);
  return {
    inspectAttr: shell
      ? shell.getAttribute("data-inspect-open") === "true" || shell.getAttribute("data-inspect") === "open"
      : false,
    drawerExists: Boolean(drawer),
    drawerVisible,
    drawerVisW: Math.round(visW * 10) / 10,
    drawerVisH: Math.round(visH * 10) / 10,
    stageWidth: stage ? stage.getBoundingClientRect().width : null,
  };
}

async function main() {
  const payloadArg = process.argv[2];
  if (!payloadArg) {
    console.error("Usage: node dom_geometry_runner.mjs <config.json>");
    process.exit(2);
  }
  const config = JSON.parse(fs.readFileSync(payloadArg, "utf8"));
  const pw = loadPlaywrightCore();
  const browser = await launchBrowser(pw);
  const results = [];
  const inspectSelector = config.inspectSelector || "";
  const auditKind = config.auditKind || "geometry";
  const isLocalFileTarget = /^file:\/\//i.test(config.url || "");
  const evalFn = auditKind === "craft" ? collectCraftAuditInPage : collectDomAuditInPage;

  try {
    for (const vp of config.viewports) {
      const context = await browser.newContext({
        viewport: { width: vp.width, height: vp.height },
        deviceScaleFactor: 1,
      });
      const page = await context.newPage();
      const interceptedExternalRequests = [];

      // [A14]: Intercept and record any runtime external http(s):// network requests on standalone local files
      if (isLocalFileTarget) {
        await page.route(/^https?:\/\//i, async (route) => {
          const req = route.request();
          interceptedExternalRequests.push({
            tag: `network:${req.resourceType()}`,
            url: req.url(),
          });
          await route.abort();
        });
      }

      await page.goto(config.url, { waitUntil: "networkidle", timeout: 30000 });
      await page.evaluate(() => document.fonts && document.fonts.ready);
      await page.waitForTimeout(150);

      let screenshotPath = null;
      if (auditKind === "geometry" && config.screenshotsDir) {
        fs.mkdirSync(config.screenshotsDir, { recursive: true });
        screenshotPath = path.join(config.screenshotsDir, `vp_${vp.width}x${vp.height}_browse.png`);
        await page.screenshot({ path: screenshotPath, fullPage: false });
      }

      const browseAudit = await page.evaluate(evalFn, {
        mode: config.mode,
        viewportWidth: vp.width,
        viewportHeight: vp.height,
        stateName: "browse",
      });
      browseAudit.state = "browse";
      if (auditKind === "geometry") {
        browseAudit.screenshot = screenshotPath;
      } else {
        const linkedHits = scanLocalLinkedStylesheets(config.url, browseAudit.linkedStylesheetHrefs || []);
        browseAudit.externalCdnUrls = [
          ...(browseAudit.externalCdnUrls || []),
          ...linkedHits,
          ...interceptedExternalRequests,
        ];
      }
      if (auditKind === "craft" && config.mode === "deck") {
        const deckSlideTotal = await page.evaluate(() => {
          return [...document.querySelectorAll("[data-slide], section.slide")].filter(
            (el) => !el.closest("[data-anti-pattern='true']")
          ).length;
        });
        browseAudit.slideIndex = 0;
        browseAudit.slideCount = Math.max(deckSlideTotal, 1);
        results.push(browseAudit);

        // [A13]: Automatically step through and evaluate every additional slide (1..N-1) in multi-slide decks!
        for (let sIdx = 1; sIdx < deckSlideTotal; sIdx++) {
          await page.evaluate((targetIdx) => {
            const goBtn = document.querySelector(`[data-go="${targetIdx}"]`);
            if (goBtn && typeof goBtn.click === "function") {
              goBtn.click();
              return;
            }
            const slides = [...document.querySelectorAll("[data-slide], section.slide")].filter(
              (el) => !el.closest("[data-anti-pattern='true']")
            );
            slides.forEach((s, i) => {
              s.dataset.active = i === targetIdx ? "true" : "false";
              s.style.display = i === targetIdx ? "" : "none";
            });
          }, sIdx);
          await page.waitForTimeout(140);
          const slideAudit = await page.evaluate(evalFn, {
            mode: config.mode,
            viewportWidth: vp.width,
            viewportHeight: vp.height,
            stateName: `slide_${sIdx + 1}`,
          });
          slideAudit.state = `slide_${sIdx + 1}`;
          slideAudit.slideIndex = sIdx;
          slideAudit.slideCount = deckSlideTotal;
          const slideLinkedHits = scanLocalLinkedStylesheets(config.url, slideAudit.linkedStylesheetHrefs || []);
          slideAudit.externalCdnUrls = [
            ...(slideAudit.externalCdnUrls || []),
            ...slideLinkedHits,
            ...interceptedExternalRequests,
          ];
          results.push(slideAudit);
        }
      } else {
        results.push(browseAudit);
      }

      // [A11]: Run inspect state for BOTH geometry AND craft audits whenever inspectSelector is provided!
      if (inspectSelector) {
        const trigger = page.locator(inspectSelector).first();
        if ((await trigger.count()) === 0) {
          results.push({
            ...browseAudit,
            state: "inspect",
            screenshot: null,
            inspectError: {
              code: "MISSING_INSPECT_TRIGGER",
              message: `Requested --inspect-selector ${JSON.stringify(inspectSelector)} matched 0 elements at ${vp.width}x${vp.height}.`,
            },
          });
        } else {
          const preState = await page.evaluate(measureDrawerStateInPage, { vw: vp.width, vh: vp.height });
          await trigger.click({ timeout: 5000 });
          await page.waitForTimeout(220);
          const postState = await page.evaluate(measureDrawerStateInPage, { vw: vp.width, vh: vp.height });

          let inspectShot = null;
          if (auditKind === "geometry" && config.screenshotsDir) {
            inspectShot = path.join(config.screenshotsDir, `vp_${vp.width}x${vp.height}_inspect.png`);
            await page.screenshot({ path: inspectShot, fullPage: false });
          }

          const inspectAudit = await page.evaluate(evalFn, {
            mode: config.mode,
            viewportWidth: vp.width,
            viewportHeight: vp.height,
            stateName: "inspect",
          });
          inspectAudit.state = "inspect";
          if (auditKind === "geometry") {
            inspectAudit.screenshot = inspectShot;
          } else {
            const linkedHits = scanLocalLinkedStylesheets(config.url, inspectAudit.linkedStylesheetHrefs || []);
            inspectAudit.externalCdnUrls = [
              ...(inspectAudit.externalCdnUrls || []),
              ...linkedHits,
              ...interceptedExternalRequests,
            ];
          }

          const stageShifted =
            preState.stageWidth !== null &&
            postState.stageWidth !== null &&
            Math.abs(postState.stageWidth - preState.stageWidth) > 20;
          const opened = postState.drawerVisible && (!preState.drawerVisible || stageShifted);
          if (!opened) {
            inspectAudit.inspectError = {
              code: "INSPECT_STATE_NOT_OPENED",
              message:
                `Clicking --inspect-selector ${JSON.stringify(inspectSelector)} did not visibly open inspector drawer at ${vp.width}x${vp.height} ` +
                `(inspectAttr=${postState.inspectAttr}, drawerVisible=${postState.drawerVisible}, vis=${postState.drawerVisW}x${postState.drawerVisH}px).`,
            };
          }
          results.push(inspectAudit);
        }
      }

      await context.close();
    }
  } finally {
    await browser.close();
  }

  process.stdout.write(JSON.stringify({ url: config.url, viewports: results }, null, 2) + "\n");
}

main().catch((err) => {
  console.error(err && err.stack ? err.stack : String(err));
  process.exit(1);
});
