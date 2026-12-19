/*
 * Min Browser — Native Minimal UI & Context Menu Controller (Gecko 162 ES Module)
 * Loaded cleanly from ZenPreloadedScripts.js.
 *
 * Responsibilities:
 *  1. Collapse leading, trailing, and consecutive <menuseparator> items after
 *     CSS hides unwanted context-menu entries (zero ugly double-divider lines).
 *  2. Ensure disabled Zen feature triggers (Split View, Boosts, Share, Media)
 *     stay cleanly hidden without breaking upstream Zen module references.
 *  3. Respect live `min.minimal.*` preferences so toggling in about:config
 *     takes effect immediately.
 */

const MANAGED_POPUPS = [
  "contentAreaContextMenu",
  "tabContextMenu",
  "toolbar-context-menu",
  "placesContext",
];

function isPrefEnabled(prefName, fallback = true) {
  try {
    return Services.prefs.getBoolPref(prefName, fallback);
  } catch {
    return fallback;
  }
}

function isElementVisible(el) {
  if (!el || el.hidden || el.collapsed) {
    return false;
  }
  const style = window.getComputedStyle(el);
  return style.display !== "none" && style.visibility !== "collapse";
}

/**
 * Dynamically collapses redundant separators inside a menupopup.
 * Runs right before the menu displays (`popupshowing`).
 */
function cleanupPopupSeparators(popup) {
  if (
    !isPrefEnabled("min.minimal.enabled", true) ||
    !isPrefEnabled("min.minimal.clean-context-menu", true)
  ) {
    // Restore any separators we previously collapsed if user disabled minimal mode
    for (const sep of popup.querySelectorAll("menuseparator[data-min-hidden='true']")) {
      sep.hidden = false;
      sep.removeAttribute("data-min-hidden");
    }
    return;
  }

  const children = Array.from(popup.children);

  // First restore only separators previously hidden by us so visibility checks are fresh
  for (const el of children) {
    if (el.localName === "menuseparator" && el.getAttribute("data-min-hidden") === "true") {
      el.hidden = false;
      el.removeAttribute("data-min-hidden");
    }
  }

  let hasVisibleItemBefore = false;
  let lastVisibleSeparator = null;

  for (const el of children) {
    if (el.localName === "menuseparator") {
      if (!isElementVisible(el)) {
        continue;
      }
      if (!hasVisibleItemBefore || lastVisibleSeparator) {
        el.hidden = true;
        el.setAttribute("data-min-hidden", "true");
      } else {
        lastVisibleSeparator = el;
      }
    } else if (isElementVisible(el)) {
      hasVisibleItemBefore = true;
      lastVisibleSeparator = null;
    }
  }

  // Hide trailing separator if nothing visible follows it
  if (lastVisibleSeparator) {
    lastVisibleSeparator.hidden = true;
    lastVisibleSeparator.setAttribute("data-min-hidden", "true");
  }
}

function attachMenuCleaners() {
  for (const id of MANAGED_POPUPS) {
    const popup = document.getElementById(id);
    if (!popup || popup.dataset.minCleanerAttached === "true") {
      continue;
    }
    popup.dataset.minCleanerAttached = "true";
    popup.addEventListener("popupshowing", (event) => {
      if (event.target === popup) {
        // Defer one microtask so Firefox/Zen's own popupshowing handlers finish first
        queueMicrotask(() => cleanupPopupSeparators(popup));
      }
    });
  }
}

function applyMinimalWindowPolish() {
  if (!isPrefEnabled("min.minimal.enabled", true)) {
    return;
  }
  document.documentElement.setAttribute("min-minimal", "true");
  attachMenuCleaners();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", applyMinimalWindowPolish, { once: true });
} else {
  applyMinimalWindowPolish();
}

window.addEventListener("load", attachMenuCleaners, { once: true });
