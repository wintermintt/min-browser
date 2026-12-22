/*
 * Min Browser — Unified Single-Window Settings Controller
 * Embeds Firefox core settings (Privacy & Security, Passwords & Autofill,
 * Permissions, Accessibility) directly inside the Min Settings window while
 * hiding the redundant inner sidebar (#categories) and search bar so the user
 * sees a single seamless sidebar and unified background.
 */

const EMBEDDED_PREFS_MAP = {
  "open-privacy-settings": { pane: "panePrivacy", hash: "privacy" },
  "open-passwords-settings": { pane: "panePasswordsAutofill", hash: "passwordsAutofill" },
  "open-permissions-settings": { pane: "panePermissionsData", hash: "permissionsData" },
  "open-accessibility-settings": { pane: "paneAccessibility", hash: "accessibility" },
};

const EMBEDDED_STYLE_ID = "min-embedded-prefs-style";
const EMBEDDED_CSS = `
  #categories,
  #search-container {
    display: none !important;
  }

  html,
  body,
  #preferences-body,
  #preferences-stack,
  .main-content {
    background-color: light-dark(#f3f6ee, #182019) !important;
  }

  .main-content {
    padding: 0 28px 28px !important;
    margin-inline-start: 0 !important;
    flex: 1 !important;
    min-width: 0 !important;
    overflow-y: auto !important;
  }

  #preferences-stack > hbox {
    width: 100% !important;
  }

  .pane-container {
    max-width: 100% !important;
    margin: 0 !important;
  }
`;

const HTML_NS = "http://www.w3.org/1999/xhtml";
const XUL_NS = "http://www.mozilla.org/keymaster/gatekeeper/there.is.only.xul";

function injectEmbeddedStyle(browser) {
  try {
    const doc = browser?.contentDocument;
    if (!doc || !doc.head) {
      return;
    }
    doc.documentElement?.setAttribute("min-embedded-settings", "true");
    let style = doc.getElementById(EMBEDDED_STYLE_ID);
    if (!style) {
      style = doc.createElementNS(HTML_NS, "style");
      style.id = EMBEDDED_STYLE_ID;
      doc.head.appendChild(style);
    }
    if (style.textContent !== EMBEDDED_CSS) {
      style.textContent = EMBEDDED_CSS;
    }
  } catch (err) {
    console.error("[MinUnifiedSettings] Failed to inject embedded style:", err);
  }
}

function setupAutoCloseWithBrowser() {
  if (window.__minAutoCloseAttached) {
    return;
  }
  window.__minAutoCloseAttached = true;

  const observer = {
    QueryInterface: ChromeUtils.generateQI([
      "nsIObserver",
      "nsISupportsWeakReference",
    ]),
    observe(subject, topic) {
      if (topic === "quit-application-granted") {
        window.close();
        return;
      }
      if (topic === "domwindowclosed") {
        let hasOtherBrowser = false;
        const enumerator = Services.wm.getEnumerator("navigator:browser");
        while (enumerator.hasMoreElements()) {
          const win = enumerator.getNext();
          if (win !== subject && !win.closed) {
            hasOtherBrowser = true;
            break;
          }
        }
        if (!hasOtherBrowser) {
          window.close();
        }
      }
    },
  };

  Services.obs.addObserver(observer, "domwindowclosed");
  Services.obs.addObserver(observer, "quit-application-granted");

  window.addEventListener(
    "unload",
    () => {
      try {
        Services.obs.removeObserver(observer, "domwindowclosed");
      } catch {
        // ignore if already removed
      }
      try {
        Services.obs.removeObserver(observer, "quit-application-granted");
      } catch {
        // ignore if already removed
      }
    },
    { once: true }
  );
}

function initUnifiedSettings() {
  setupAutoCloseWithBrowser();
  const main = document.getElementById("zen-settings-main");
  const panes = document.getElementById("zen-settings-panes");
  const titleEl = document.getElementById("zen-settings-title");
  if (!main || !panes) {
    return;
  }

  // Ensure comfortable window size only after load (avoid squashing height during DOMContentLoaded)
  window.addEventListener(
    "load",
    () => {
      try {
        const targetW = Math.min(920, Math.max(760, (window.screen?.availWidth || 1280) - 40));
        const targetH = Math.min(780, Math.max(560, (window.screen?.availHeight || 900) - 40));
        if (window.outerWidth < targetW - 20 || window.outerHeight < 520) {
          window.resizeTo(
            Math.max(window.outerWidth, targetW),
            Math.max(window.outerHeight, targetH)
          );
        }
      } catch {
        // ignore resize restrictions if any
      }
    },
    { once: true }
  );

  // Remove external-arrow attribute from the 4 unified Firefox categories
  for (const action of Object.keys(EMBEDDED_PREFS_MAP)) {
    for (const btn of document.querySelectorAll(`[data-action="${action}"]`)) {
      btn.removeAttribute("data-opens-preferences");
      btn.setAttribute("aria-selected", "false");
    }
  }

  // Create wrapper container inside #zen-settings-main right after #zen-settings-panes
  let wrapper = document.getElementById("min-embedded-prefs-wrapper");
  if (!wrapper) {
    wrapper = document.createElementNS(HTML_NS, "div");
    wrapper.id = "min-embedded-prefs-wrapper";
    wrapper.hidden = true;
    main.appendChild(wrapper);
  }

  let embeddedBrowser = null;
  let browserReady = false;
  let pendingPane = null;

  function clearEmbeddedSelection() {
    for (const action of Object.keys(EMBEDDED_PREFS_MAP)) {
      for (const btn of document.querySelectorAll(`[data-action="${action}"]`)) {
        btn.setAttribute("aria-selected", "false");
      }
    }
  }

  function showNativeView() {
    wrapper.hidden = true;
    panes.hidden = false;
    document.documentElement.classList.remove("min-embedded-active");
    clearEmbeddedSelection();
  }

  function ensureBrowser(initialHash) {
    if (embeddedBrowser) {
      return embeddedBrowser;
    }
    const browser = document.createElementNS(XUL_NS, "browser");
    browser.id = "min-embedded-prefs";
    browser.setAttribute("type", "content");
    browser.setAttribute("disablehistory", "true");
    browser.setAttribute("maychangeremoteness", "false");
    browser.setAttribute("flex", "1");
    browser.setAttribute("src", `about:preferences#${initialHash}`);

    browser.addEventListener("DOMContentLoaded", () => {
      injectEmbeddedStyle(browser);
    });
    browser.addEventListener("load", () => {
      injectEmbeddedStyle(browser);
      browserReady = true;
      if (pendingPane) {
        const target = pendingPane;
        pendingPane = null;
        try {
          browser.contentWindow?.gotoPref?.(target.pane);
        } catch {
          browser.setAttribute("src", `about:preferences#${target.hash}`);
        }
      }
    });

    wrapper.appendChild(browser);
    embeddedBrowser = browser;
    return browser;
  }

  function showEmbeddedPane(action, btn) {
    const entry = EMBEDDED_PREFS_MAP[action];
    if (!entry) {
      return;
    }

    // Clear native sidebar selection and mark this embedded item active
    for (const cat of document.querySelectorAll(".zen-settings-category")) {
      cat.setAttribute("aria-selected", cat === btn ? "true" : "false");
    }

    // Update header title cleanly
    const labelSpan = btn.querySelector("[data-l10n-id]");
    if (titleEl && labelSpan?.dataset?.l10nId) {
      document.l10n.setAttributes(titleEl, labelSpan.dataset.l10nId);
    }

    panes.hidden = true;
    wrapper.hidden = false;
    document.documentElement.classList.add("min-embedded-active");

    const browser = ensureBrowser(entry.hash);
    if (browserReady) {
      injectEmbeddedStyle(browser);
      try {
        if (typeof browser.contentWindow?.gotoPref === "function") {
          browser.contentWindow.gotoPref(entry.pane);
          return;
        }
      } catch {
        // fallback below
      }
      browser.setAttribute("src", `about:preferences#${entry.hash}`);
    } else {
      pendingPane = entry;
    }
  }

  // Intercept clicks on the 4 Firefox categories in capture phase so Zen doesn't close this window
  document.addEventListener(
    "click",
    event => {
      const target = event.target?.closest?.("[data-action]");
      const action = target?.dataset?.action;
      if (!action || !(action in EMBEDDED_PREFS_MAP)) {
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      showEmbeddedPane(action, target);
    },
    { capture: true }
  );

  // Restore native Settings view whenever user picks a native pane or searches
  const settingsWin = window.gZenSettingsWindow;
  if (settingsWin && typeof settingsWin.showPane === "function" && !settingsWin.__minWrappedShowPane) {
    const origShowPane = settingsWin.showPane.bind(settingsWin);
    settingsWin.showPane = (...args) => {
      showNativeView();
      return origShowPane(...args);
    };
    settingsWin.__minWrappedShowPane = true;
  }

  const filterInput = document.getElementById("zen-settings-filter");
  if (filterInput) {
    filterInput.addEventListener("input", () => {
      if (filterInput.value && !wrapper.hidden) {
        showNativeView();
      }
    });
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initUnifiedSettings, { once: true });
} else {
  initUnifiedSettings();
}
