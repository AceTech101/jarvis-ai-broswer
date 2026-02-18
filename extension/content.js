// Jarvis Browser Assistant — Content Script
// Injected into every page. Extracts DOM context and executes actions.

(() => {
  if (window.__jarvisContentLoaded) return;
  window.__jarvisContentLoaded = true;
  "use strict";

  // ---- Page Context Extraction ----

  function getVisibleText() {
    return (document.body.innerText || "").slice(0, 8000);
  }

  function getUniqueSelector(el) {
    if (el.id) return "#" + CSS.escape(el.id);

    // Try data-testid
    const testId = el.getAttribute("data-testid");
    if (testId) return `[data-testid="${CSS.escape(testId)}"]`;

    // Try aria-label
    const ariaLabel = el.getAttribute("aria-label");
    if (ariaLabel) return `${el.tagName.toLowerCase()}[aria-label="${CSS.escape(ariaLabel)}"]`;

    // Build path with nth-of-type
    const parts = [];
    let current = el;
    while (current && current !== document.body && parts.length < 5) {
      let selector = current.tagName.toLowerCase();
      if (current.id) {
        parts.unshift("#" + CSS.escape(current.id));
        break;
      }
      // Count same-tag siblings before this element
      let nth = 1;
      let sib = current.previousElementSibling;
      while (sib) {
        if (sib.tagName === current.tagName) nth++;
        sib = sib.previousElementSibling;
      }
      // Check if there are siblings of same tag
      const totalSame = current.parentElement
        ? current.parentElement.querySelectorAll(":scope > " + current.tagName.toLowerCase()).length
        : 1;
      if (totalSame > 1) selector += `:nth-of-type(${nth})`;
      parts.unshift(selector);
      current = current.parentElement;
    }
    return parts.join(" > ");
  }

  function getInteractiveElements() {
    const elements = [];
    const selectors = "a[href], button, input, select, textarea, [role='button'], [onclick]";
    const allEls = document.querySelectorAll(selectors);

    for (const el of allEls) {
      if (elements.length >= 100) break;

      // Skip hidden
      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") continue;
      if (el.type === "hidden") continue;

      // Skip tiny elements (likely icons or spacers)
      const rect = el.getBoundingClientRect();
      if (rect.width < 5 && rect.height < 5) continue;

      const text = (el.innerText || el.value || el.placeholder || el.title || el.getAttribute("aria-label") || "").trim().slice(0, 80);
      if (!text && el.tagName !== "INPUT" && el.tagName !== "SELECT" && el.tagName !== "TEXTAREA") continue;

      elements.push({
        tag: el.tagName.toLowerCase(),
        type: el.type || "",
        text: text,
        href: el.href || "",
        selector: getUniqueSelector(el),
        name: el.name || "",
      });
    }
    return elements;
  }

  function getPageContext() {
    return {
      url: window.location.href,
      title: document.title,
      visibleText: getVisibleText(),
      interactiveElements: getInteractiveElements(),
    };
  }

  // ---- Action Execution ----

  function executeAction(action) {
    try {
      switch (action.type) {
        case "click": {
          const el = document.querySelector(action.selector);
          if (!el) return { success: false, error: `Element not found: ${action.selector}` };
          el.scrollIntoView({ behavior: "smooth", block: "center" });
          el.click();
          return { success: true };
        }

        case "type": {
          const el = document.querySelector(action.selector);
          if (!el) return { success: false, error: `Element not found: ${action.selector}` };
          el.scrollIntoView({ behavior: "smooth", block: "center" });
          el.focus();
          // Clear existing value
          el.value = "";
          el.dispatchEvent(new Event("input", { bubbles: true }));
          // Type new value
          el.value = action.text || "";
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
          if (action.press_enter) {
            el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true }));
            el.dispatchEvent(new KeyboardEvent("keypress", { key: "Enter", code: "Enter", bubbles: true }));
            el.dispatchEvent(new KeyboardEvent("keyup", { key: "Enter", code: "Enter", bubbles: true }));
            // Also try form submit
            const form = el.closest("form");
            if (form) form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
          }
          return { success: true };
        }

        case "scroll": {
          const dir = action.direction || "down";
          const px = action.pixels || 500;
          if (dir === "top") window.scrollTo({ top: 0, behavior: "smooth" });
          else if (dir === "bottom") window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
          else if (dir === "down") window.scrollBy({ top: px, behavior: "smooth" });
          else if (dir === "up") window.scrollBy({ top: -px, behavior: "smooth" });
          return { success: true };
        }

        case "navigate": {
          window.location.href = action.url;
          return { success: true };
        }

        case "extract": {
          const target = action.selector ? document.querySelector(action.selector) : document.body;
          if (!target) return { success: false, error: `Element not found: ${action.selector}` };
          return { success: true, content: (target.innerText || "").slice(0, 5000) };
        }

        default:
          return { success: false, error: `Unknown action type: ${action.type}` };
      }
    } catch (e) {
      return { success: false, error: e.message };
    }
  }

  // ---- Highlight & Explain: Selection Toolbar ----

  const SERVER = "http://localhost:5000";
  let activeToolbar = null;
  let activePopup = null;

  function removeToolbar() {
    if (activeToolbar) { activeToolbar.remove(); activeToolbar = null; }
  }

  function removePopup() {
    if (activePopup) { activePopup.remove(); activePopup = null; }
  }

  function createToolbar(rect, selectedText) {
    removeToolbar();

    const toolbar = document.createElement("div");
    toolbar.className = "jarvis-selection-toolbar";

    const buttons = [
      { label: "Explain", icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 015.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>', prompt: "Explain this briefly:" },
      { label: "Summarize", icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="14" y2="12"/><line x1="4" y1="18" x2="18" y2="18"/></svg>', prompt: "Summarize this concisely:" },
      { label: "Ask Jarvis", icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>', prompt: null },
    ];

    buttons.forEach(btn => {
      const el = document.createElement("button");
      el.className = "jarvis-toolbar-btn";
      el.innerHTML = btn.icon + btn.label;
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        removeToolbar();
        if (btn.prompt) {
          askJarvis(btn.prompt + "\n\n" + selectedText, rect);
        } else {
          // Send to sidebar
          chrome.runtime.sendMessage({
            type: "HIGHLIGHT_TO_SIDEBAR",
            text: selectedText,
            url: window.location.href,
            title: document.title,
          });
        }
      });
      toolbar.appendChild(el);
    });

    // Position toolbar above selection
    toolbar.style.left = Math.max(0, rect.left + window.scrollX + (rect.width / 2) - 140) + "px";
    toolbar.style.top = (rect.top + window.scrollY - 44) + "px";

    document.body.appendChild(toolbar);
    activeToolbar = toolbar;
  }

  async function askJarvis(message, rect) {
    removePopup();

    // Create popup with loading state
    const popup = document.createElement("div");
    popup.className = "jarvis-popup";
    popup.innerHTML = `
      <div class="jarvis-popup-header">
        <div class="jarvis-popup-title">
          <svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>
          J.A.R.V.I.S.
        </div>
        <div class="jarvis-popup-actions">
          <button class="jarvis-popup-action-btn jarvis-close-popup" title="Close">&times;</button>
        </div>
      </div>
      <div class="jarvis-popup-body">
        <div class="jarvis-popup-loading">
          <div class="jarvis-loading-dots"><span></span><span></span><span></span></div>
          Analyzing...
        </div>
      </div>
    `;

    // Position near selection
    const viewW = window.innerWidth;
    const viewH = window.innerHeight;
    let left = Math.min(rect.left, viewW - 440);
    let top = rect.bottom + 8;
    if (top + 300 > viewH) top = Math.max(8, rect.top - 320);
    left = Math.max(8, left);

    popup.style.left = left + "px";
    popup.style.top = top + "px";

    document.body.appendChild(popup);
    activePopup = popup;

    popup.querySelector(".jarvis-close-popup").addEventListener("click", removePopup);

    // Call server
    try {
      const resp = await fetch(SERVER + "/api/browser/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          page_context: { url: window.location.href, title: document.title, visibleText: "" },
        }),
      });
      const data = await resp.json();
      const body = popup.querySelector(".jarvis-popup-body");
      // Basic markdown → HTML
      let html = (data.response || "No response")
        .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*(.*?)\*/g, "<em>$1</em>")
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\n/g, "<br>");
      body.innerHTML = html;

      // Add footer
      const footer = document.createElement("div");
      footer.className = "jarvis-popup-footer";
      footer.innerHTML = `
        <button class="jarvis-popup-footer-btn jarvis-copy-btn">📋 Copy</button>
        <button class="jarvis-popup-footer-btn jarvis-send-sidebar-btn">💬 Send to chat</button>
      `;
      popup.appendChild(footer);

      footer.querySelector(".jarvis-copy-btn").addEventListener("click", () => {
        navigator.clipboard.writeText(data.response || "");
        footer.querySelector(".jarvis-copy-btn").textContent = "✓ Copied";
      });
      footer.querySelector(".jarvis-send-sidebar-btn").addEventListener("click", () => {
        chrome.runtime.sendMessage({
          type: "HIGHLIGHT_RESPONSE",
          question: message,
          response: data.response,
        });
        removePopup();
      });
    } catch (e) {
      const body = popup.querySelector(".jarvis-popup-body");
      body.innerHTML = `<span style="color:#ef4444;">Failed to connect to Jarvis server.</span>`;
    }
  }

  // Selection listener
  document.addEventListener("mouseup", (e) => {
    // Ignore clicks inside our own UI
    if (e.target.closest(".jarvis-selection-toolbar, .jarvis-popup")) return;

    setTimeout(() => {
      const sel = window.getSelection();
      const text = (sel ? sel.toString().trim() : "");
      if (text.length > 10) {
        const range = sel.getRangeAt(0);
        const rect = range.getBoundingClientRect();
        createToolbar(rect, text);
      } else {
        removeToolbar();
      }
    }, 10);
  });

  // Click outside to dismiss
  document.addEventListener("mousedown", (e) => {
    if (!e.target.closest(".jarvis-selection-toolbar")) removeToolbar();
    if (!e.target.closest(".jarvis-popup")) removePopup();
  });

  // Escape to dismiss
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { removeToolbar(); removePopup(); }
  });

  // ---- YouTube Detection ----

  function detectYouTube() {
    if (!window.location.hostname.includes("youtube.com")) return;
    const params = new URLSearchParams(window.location.search);
    const videoId = params.get("v");
    if (!videoId) return;

    // Extract metadata from page
    const title = document.querySelector('yt-formatted-string.ytd-watch-metadata, h1.ytd-watch-metadata, #title h1')?.textContent?.trim() || document.title;
    const channel = document.querySelector('#channel-name a, ytd-channel-name a')?.textContent?.trim() || "";
    const description = document.querySelector('#description-inner, #description .content')?.textContent?.trim()?.slice(0, 500) || "";

    chrome.runtime.sendMessage({
      type: "YOUTUBE_CONTEXT",
      videoId,
      url: window.location.href,
      title,
      channel,
      description,
    });
  }

  // Run YouTube detection after page settles
  if (window.location.hostname.includes("youtube.com")) {
    // YouTube is an SPA — watch for URL changes
    let lastUrl = window.location.href;
    const ytObserver = new MutationObserver(() => {
      if (window.location.href !== lastUrl) {
        lastUrl = window.location.href;
        setTimeout(detectYouTube, 1500);
      }
    });
    ytObserver.observe(document.body, { childList: true, subtree: true });
    setTimeout(detectYouTube, 2000);
  }

  // ---- Message Listener ----

  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.type === "GET_PAGE_CONTEXT") {
      sendResponse(getPageContext());
    } else if (request.type === "EXECUTE_ACTION") {
      const result = executeAction(request.action);
      sendResponse(result);
    } else if (request.type === "ASK_JARVIS_SELECTION") {
      // Triggered from context menu
      const sel = window.getSelection();
      const text = sel ? sel.toString().trim() : "";
      if (text.length > 0) {
        const range = sel.getRangeAt(0);
        const rect = range.getBoundingClientRect();
        askJarvis("Explain this:\n\n" + text, rect);
      }
      sendResponse({ ok: true });
    }
    return true; // keep channel open
  });
})();
