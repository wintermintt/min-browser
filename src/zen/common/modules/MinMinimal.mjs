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

const SVG_NS = "http://www.w3.org/2000/svg";
const HTML_NS = "http://www.w3.org/1999/xhtml";

function createSvgIcon(shapes) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 12 12");
  svg.setAttribute("width", "12");
  svg.setAttribute("height", "12");
  svg.setAttribute("aria-hidden", "true");
  for (const [tag, attrs] of shapes) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      el.setAttribute(k, v);
    }
    svg.appendChild(el);
  }
  return svg;
}

function setupWindowControlsDock() {
  if (Services.appinfo.OS === "Darwin") {
    return;
  }
  if (document.documentElement.hasAttribute("popup-window")) {
    return;
  }
  if (document.getElementById("min-window-controls-dock")) {
    return;
  }

  const dock = document.createElementNS(HTML_NS, "div");
  dock.id = "min-window-controls-dock";

  const bar = document.createElementNS(HTML_NS, "div");
  bar.id = "min-window-controls-bar";

  const makeBtn = (className, label) => {
    const btn = document.createElementNS(HTML_NS, "button");
    btn.type = "button";
    btn.className = `min-wc-btn ${className}`;
    btn.title = label;
    btn.setAttribute("aria-label", label);
    return btn;
  };

  const minBtn = makeBtn("min-wc-min", "Minimize");
  minBtn.appendChild(createSvgIcon([["path", { d: "M1.5 6h9" }]]));
  minBtn.addEventListener("click", event => {
    event.preventDefault();
    event.stopPropagation();
    window.minimize();
  });

  const maxBtn = makeBtn("min-wc-max", "Maximize");
  const maxIcon = createSvgIcon([
    ["rect", { x: "1.5", y: "1.5", width: "9", height: "9", rx: "1" }],
  ]);
  const restoreIcon = createSvgIcon([
    ["rect", { x: "1.5", y: "3.5", width: "7", height: "7", rx: "0.8" }],
    ["path", { d: "M3.5 3.5V2a.8.8 0 0 1 .8-.8h5.7a.8.8 0 0 1 .8.8v5.7a.8.8 0 0 1-.8.8H8.5" }],
  ]);

  const syncMaxState = () => {
    const isMaximized = window.windowState === window.STATE_MAXIMIZED;
    const label = isMaximized ? "Restore" : "Maximize";
    maxBtn.title = label;
    maxBtn.setAttribute("aria-label", label);
    maxBtn.replaceChildren(isMaximized ? restoreIcon : maxIcon);
  };
  syncMaxState();

  maxBtn.addEventListener("click", event => {
    event.preventDefault();
    event.stopPropagation();
    if (window.windowState === window.STATE_MAXIMIZED) {
      window.restore();
    } else {
      window.maximize();
    }
  });

  const closeBtn = makeBtn("min-wc-close", "Close");
  closeBtn.appendChild(createSvgIcon([["path", { d: "M2 2l8 8M10 2l-8 8" }]]));
  closeBtn.addEventListener("click", event => {
    event.preventDefault();
    event.stopPropagation();
    const cmd = document.getElementById("cmd_closeWindow");
    if (cmd) {
      cmd.doCommand();
    } else if (window.BrowserCommands?.tryToCloseWindow) {
      window.BrowserCommands.tryToCloseWindow();
    } else {
      window.close();
    }
  });

  bar.append(minBtn, maxBtn, closeBtn);
  dock.appendChild(bar);
  document.documentElement.appendChild(dock);

  let hideTimer = null;

  const cancelHide = () => {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
  };

  const openDock = () => {
    cancelHide();
    dock.setAttribute("data-open", "true");
  };

  const closeDockNow = () => {
    cancelHide();
    dock.removeAttribute("data-open");
  };

  const scheduleCloseDock = () => {
    cancelHide();
    hideTimer = setTimeout(() => {
      hideTimer = null;
      dock.removeAttribute("data-open");
    }, 240);
  };

  dock.addEventListener("mouseenter", openDock);
  dock.addEventListener("mouseleave", scheduleCloseDock);

  window.addEventListener("sizemodechange", () => {
    syncMaxState();
    closeDockNow();
  });
  window.addEventListener("deactivate", closeDockNow);
}

function applyMinimalWindowPolish() {
  if (!isPrefEnabled("min.minimal.enabled", true)) {
    return;
  }
  document.documentElement.setAttribute("min-minimal", "true");
  attachMenuCleaners();
  setupWindowControlsDock();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", applyMinimalWindowPolish, { once: true });
} else {
  applyMinimalWindowPolish();
}

window.addEventListener("load", () => {
  attachMenuCleaners();
  setupWindowControlsDock();
}, { once: true });
