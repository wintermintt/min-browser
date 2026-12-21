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

function setupWindowControlsHotspot() {
  if (Services.appinfo.OS === "Darwin") {
    return;
  }
  if (!isPrefEnabled("zen.view.hide-window-controls", true)) {
    return;
  }
  if (document.getElementById("min-window-controls-hotspot")) {
    return;
  }
  const navbar = document.getElementById("zen-appcontent-navbar-wrapper");
  if (!navbar) {
    return;
  }

  const hotspot = document.createElementNS("http://www.w3.org/1999/xhtml", "div");
  hotspot.id = "min-window-controls-hotspot";
  document.documentElement.appendChild(hotspot);

  let hideTimer = null;

  const showControls = () => {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
    navbar.setAttribute("zen-has-hover", "true");
    hotspot.setAttribute("data-expanded", "true");
  };

  const scheduleHideControls = () => {
    if (hideTimer) {
      clearTimeout(hideTimer);
    }
    hideTimer = setTimeout(() => {
      hideTimer = null;
      if (navbar.hasAttribute("has-popup-menu")) {
        return;
      }
      navbar.removeAttribute("zen-has-hover");
      hotspot.removeAttribute("data-expanded");
    }, 220);
  };

  hotspot.addEventListener("mouseenter", showControls);
  navbar.addEventListener("mouseenter", showControls);
  navbar.addEventListener("mouseleave", scheduleHideControls);

  navbar.addEventListener("mouseup", event => {
    if (event.target?.closest?.(".titlebar-button")) {
      scheduleHideControls();
    }
  });
}

function applyMinimalWindowPolish() {
  if (!isPrefEnabled("min.minimal.enabled", true)) {
    return;
  }
  document.documentElement.setAttribute("min-minimal", "true");
  attachMenuCleaners();
  setupWindowControlsHotspot();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", applyMinimalWindowPolish, { once: true });
} else {
  applyMinimalWindowPolish();
}

window.addEventListener("load", () => {
  attachMenuCleaners();
  setupWindowControlsHotspot();
}, { once: true });
