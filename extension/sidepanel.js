// J.A.R.V.I.S. — Unified AI Command Center

const SERVER = "http://localhost:5000";

// ═══════════════════════════════════════════════════
// Unified State
// ═══════════════════════════════════════════════════

const STATE = {
  mode: "idle",             // 'idle' | 'streaming' | 'agent' | 'playwright'
  sessionId: null,
  abortController: null,
  stepCount: 0,
  maxSteps: 20,
  pendingAttachment: null,
  pollingInterval: null,
  youtubeContext: null,
  currentPageType: "generic",
};

// ═══════════════════════════════════════════════════
// DOM References
// ═══════════════════════════════════════════════════

const DOM = {
  app: document.querySelector(".app"),
  commandInput: document.getElementById("commandInput"),
  commandInputContainer: document.getElementById("commandInputContainer"),
  heroInputArea: document.getElementById("heroInputArea"),
  sendBtn: document.getElementById("sendBtn"),
  attachBtn: document.getElementById("attachBtn"),
  fileInput: document.getElementById("fileInput"),
  attachmentPreview: document.getElementById("attachmentPreview"),
  micBtn: document.getElementById("micBtn"),
  modelSelect: document.getElementById("modelSelect"),
  commandPalette: document.getElementById("commandPalette"),
  commandList: document.getElementById("commandList"),
  contextStrip: document.getElementById("contextStrip"),
  contextIcon: document.getElementById("contextIcon"),
  contextText: document.getElementById("contextText"),
  actionChips: document.getElementById("actionChips"),
  executionFeed: document.getElementById("executionFeed"),
  welcomeState: document.getElementById("welcomeState"),
  stopBar: document.getElementById("stopBar"),
  stopBtn: document.getElementById("stopBtn"),
  settingsPanel: document.getElementById("settingsPanel"),
  settingsBtn: document.getElementById("settingsBtn"),
  settingsClose: document.getElementById("settingsClose"),
  historyBtn: document.getElementById("historyBtn"),
  closeBtn: document.getElementById("closeBtn"),
  clearHistory: document.getElementById("clearHistory"),
  autoHeadless: document.getElementById("autoHeadless"),
  autoScreenshots: document.getElementById("autoScreenshots"),
  statusDot: document.getElementById("statusDot"),
  statusText: document.getElementById("statusText"),
};

// ═══════════════════════════════════════════════════
// Markdown Rendering
// ═══════════════════════════════════════════════════

if (typeof marked !== "undefined") {
  marked.setOptions({ breaks: true, gfm: true });
}

function renderMarkdown(text) {
  if (!text) return "";
  try {
    if (typeof marked !== "undefined" && typeof DOMPurify !== "undefined") {
      const html = marked.parse(text);
      return DOMPurify.sanitize(html, { ADD_ATTR: ["target"] });
    }
  } catch (e) { /* fallback */ }
  return text
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.*?)\*/g, "<em>$1</em>")
    .replace(/`(.*?)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br>");
}

// ═══════════════════════════════════════════════════
// Utilities
// ═══════════════════════════════════════════════════

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function setStatus(text, state = "") {
  DOM.statusText.textContent = text;
  DOM.statusDot.className = "status-dot" + (state ? " " + state : "");
}

// ═══════════════════════════════════════════════════
// Execution State Management
// ═══════════════════════════════════════════════════

function setExecutionMode(mode) {
  STATE.mode = mode;
  const running = mode !== "idle";

  // Toggle running class for glow effect
  DOM.app.classList.toggle("running", running);

  // Toggle stop bar
  DOM.stopBar.style.display = running ? "flex" : "none";

  // Toggle input
  DOM.commandInput.disabled = running;
  DOM.sendBtn.disabled = running;
}

// ═══════════════════════════════════════════════════
// Welcome State
// ═══════════════════════════════════════════════════

function updateWelcomeState() {
  if (!DOM.welcomeState) return;
  // Count persistent content (exclude transient typing indicators)
  const nodes = DOM.executionFeed.querySelectorAll(".msg:not(.typing-msg), .sources-wrapper, .agent-step-card");
  const hasContent = nodes.length > 0;
  DOM.welcomeState.style.display = hasContent ? "none" : "flex";
}

// ═══════════════════════════════════════════════════
// Message Rendering (unified feed)
// ═══════════════════════════════════════════════════

function addMessage(html, className) {
  const div = document.createElement("div");
  div.className = "msg " + className;
  div.innerHTML = html;
  DOM.executionFeed.appendChild(div);
  DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;

  updateWelcomeState();

  // Copy button for jarvis messages
  if (className.includes("msg-jarvis")) {
    const actions = document.createElement("div");
    actions.className = "msg-actions";
    actions.innerHTML = '<button class="msg-action-btn copy-btn" title="Copy"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button>';
    div.appendChild(actions);
    actions.querySelector(".copy-btn").addEventListener("click", () => {
      const text = div.querySelector(".markdown-body")?.textContent || div.textContent;
      navigator.clipboard.writeText(text);
      actions.querySelector(".copy-btn").innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>';
      setTimeout(() => {
        actions.querySelector(".copy-btn").innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
      }, 2000);
    });
  }

  // Animate entry
  div.style.opacity = "0";
  div.style.transform = "translateY(8px)";
  requestAnimationFrame(() => {
    div.style.transition = "opacity 0.3s, transform 0.3s";
    div.style.opacity = "1";
    div.style.transform = "translateY(0)";
  });

  return div;
}

function showTyping(text = "Thinking...") {
  setStatus(text, "working");
  const div = document.createElement("div");
  div.className = "msg msg-jarvis typing-msg";
  div.innerHTML = `<div class="typing-indicator"><div class="typing-dots"><span></span><span></span><span></span></div><span class="typing-label">${escapeHtml(text)}</span></div>`;
  DOM.executionFeed.appendChild(div);
  DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
  return div;
}

function removeTyping() {
  const el = DOM.executionFeed.querySelector(".typing-msg");
  if (el) el.remove();
}

// ═══════════════════════════════════════════════════
// Source Citations
// ═══════════════════════════════════════════════════

function renderSources(sources) {
  if (!sources || sources.length === 0) return;

  const wrapper = document.createElement("div");
  wrapper.className = "sources-wrapper";

  const toggle = document.createElement("div");
  toggle.className = "sources-toggle";
  toggle.innerHTML = `<span class="sources-chevron">&#9654;</span> Reviewed ${sources.length} source${sources.length > 1 ? "s" : ""}`;
  toggle.addEventListener("click", () => wrapper.classList.toggle("expanded"));
  wrapper.appendChild(toggle);

  const cards = document.createElement("div");
  cards.className = "source-cards";
  for (const src of sources) {
    const card = document.createElement("a");
    card.className = "source-card";
    card.href = src.url;
    card.target = "_blank";
    card.rel = "noopener";
    card.innerHTML = `
      <img class="source-favicon" src="${escapeHtml(src.favicon)}" alt="" onerror="this.style.display='none'">
      <div class="source-info">
        <div class="source-title">${escapeHtml(src.title || src.domain)}</div>
        <div class="source-domain">${escapeHtml(src.domain)}</div>
      </div>
    `;
    cards.appendChild(card);
  }
  wrapper.appendChild(cards);

  DOM.executionFeed.appendChild(wrapper);
  DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
}

// ═══════════════════════════════════════════════════
// Agent Step Cards + Thinking Orb
// ═══════════════════════════════════════════════════

function showAgentThinking() {
  const el = document.createElement("div");
  el.className = "agent-thinking";
  el.innerHTML = `
    <div class="agent-thinking-orb">
      <div class="agent-orbit-dots"><span></span><span></span><span></span></div>
    </div>
    <span class="agent-thinking-label">Thinking...</span>
  `;
  DOM.executionFeed.appendChild(el);
  DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
  return el;
}

function removeAgentThinking() {
  const el = DOM.executionFeed.querySelector(".agent-thinking");
  if (el) el.remove();
}

function addAgentStep(stepNum, thought, actions) {
  const card = document.createElement("div");
  card.className = "agent-step-card active";

  let actionsHtml = "";
  if (actions && actions.length > 0) {
    actionsHtml = `<div class="agent-step-actions">${actions.map(a => `<div class="agent-step-action">${escapeHtml(a)}</div>`).join("")}</div>`;
  }

  card.innerHTML = `
    <div class="agent-step-header">
      <span class="agent-step-num">${stepNum}</span>
      <span class="agent-step-thought">${escapeHtml(thought || "Processing...")}</span>
    </div>
    ${actionsHtml}
  `;

  // Deactivate previous active cards
  DOM.executionFeed.querySelectorAll(".agent-step-card.active").forEach(c => c.classList.remove("active"));

  DOM.executionFeed.appendChild(card);
  DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
  return card;
}

function showConfirmation(message) {
  return new Promise((resolve) => {
    const div = addMessage(`
      ${escapeHtml(message)}
      <div class="confirm-buttons">
        <button class="confirm-btn allow">Allow</button>
        <button class="confirm-btn deny">Deny</button>
      </div>
    `, "msg-confirm");

    div.querySelector(".allow").addEventListener("click", () => {
      div.querySelector(".confirm-buttons").remove();
      resolve(true);
    });
    div.querySelector(".deny").addEventListener("click", () => {
      div.querySelector(".confirm-buttons").remove();
      resolve(false);
    });
  });
}

// ═══════════════════════════════════════════════════
// Page Context (4-Tier Fallback)
// ═══════════════════════════════════════════════════

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab || null;
}

function minimalContext(tab) {
  return {
    url: tab?.url || "",
    title: tab?.title || "",
    visibleText: "",
    interactiveElements: [],
    limited: true,
  };
}

async function getPageContext() {
  let tab;
  try {
    tab = await getActiveTab();
  } catch (e) {
    return { url: "", title: "", visibleText: "", interactiveElements: [], limited: true };
  }
  if (!tab || !tab.id) return minimalContext(tab);

  // Tier 1: Content script already loaded
  try {
    const ctx = await chrome.tabs.sendMessage(tab.id, { type: "GET_PAGE_CONTEXT" });
    if (ctx && ctx.url) return ctx;
  } catch (e) { /* not loaded */ }

  // Tier 2: Inject file + retry
  try {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
    await sleep(150);
    try {
      const ctx = await chrome.tabs.sendMessage(tab.id, { type: "GET_PAGE_CONTEXT" });
      if (ctx && ctx.url) return ctx;
    } catch (e) { /* still failed */ }
  } catch (e) { /* can't inject */ }

  // Tier 3: Inline script
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => ({
        url: window.location.href,
        title: document.title,
        visibleText: (document.body?.innerText || "").slice(0, 8000),
        interactiveElements: [],
      }),
    });
    if (results?.[0]?.result) return results[0].result;
  } catch (e) { /* can't run scripts */ }

  // Tier 4: Tabs API
  return minimalContext(tab);
}

async function executeActionInTab(action) {
  try {
    const tab = await getActiveTab();
    if (!tab || !tab.id) return { success: false, error: "No active tab" };
    try {
      return await chrome.tabs.sendMessage(tab.id, { type: "EXECUTE_ACTION", action });
    } catch (e) {
      try {
        await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
        await sleep(150);
        return await chrome.tabs.sendMessage(tab.id, { type: "EXECUTE_ACTION", action });
      } catch (e2) {
        return { success: false, error: "Cannot execute actions on this page" };
      }
    }
  } catch (e) {
    return { success: false, error: e.message };
  }
}

async function serverFetch(endpoint, body) {
  const resp = await fetch(SERVER + endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) throw new Error(`Server error: ${resp.status}`);
  return resp.json();
}

// ═══════════════════════════════════════════════════
// Server Connectivity
// ═══════════════════════════════════════════════════

async function checkServer() {
  try {
    const resp = await fetch(SERVER + "/api/status", { method: "GET" });
    if (resp.ok) {
      setStatus("Connected");
      return true;
    }
  } catch (e) { /* ignore */ }
  setStatus("Server offline", "error");
  return false;
}

// ═══════════════════════════════════════════════════
// Intent Auto-Detection
// ═══════════════════════════════════════════════════

// Agent mode = manipulate the CURRENT open tab only (no navigation to new sites)
const AGENT_PATTERNS = [
  /\b(click|tap)\s+(on\s+)?/i,
  /\b(fill|type|enter|input)\s+(in\s+|into\s+)?/i,
  /\bsubmit\b/i,
  /\b(scroll|swipe)\s+(up|down|to)\b/i,
  /\bselect\s+(the\s+)?/i,
  /\bopen\s+(the\s+)?(menu|dropdown|modal|dialog)\b/i,
];

// Playwright mode = anything requiring real browser navigation or external sites
const PLAYWRIGHT_PATTERNS = [
  // Explicit navigation to somewhere
  /\b(navigate|go)\s+to\b/i,
  /\bopen\s+(https?:\/\/|\w+\.(com|org|net|io|gov|co))/i,
  /\bvisit\b/i,
  /\bsearch\s+(on|for\s+.+\s+on)\b/i,
  // Contains a URL
  /https?:\/\//i,
  // External site names that require navigation
  /\b(google|maps|amazon|youtube|twitter|facebook|instagram|linkedin|reddit|github|netflix|spotify|airbnb|uber|doordash|yelp|tripadvisor|booking|hotels|expedia)\b/i,
  // Tasks requiring cross-site work
  /\b(sign\s*(in|up|out)|log\s*(in|out))\b/i,
  /\b(book|reserve|order|purchase|buy|checkout)\b/i,
  /\badd\s+to\s+cart\b/i,
  // Explicit automation keywords
  /\bautonomously\b/i,
  /\bbrowse\s+multiple\b/i,
  /\bscrape\b/i,
  /\bcrawl\b/i,
  /\bplaywright\b/i,
  /\bautomated?\s+brows/i,
  /\bmulti[- ]?page\b/i,
  /\bheadless\b/i,
  /\bfor\s+me\s+online\b/i,
];

function classifyIntent(message) {
  // Slash commands
  if (message.startsWith("/")) return "command";

  // Tab commands
  for (const { pattern } of TAB_COMMAND_PATTERNS) {
    if (pattern.test(message)) return "tab";
  }

  // Playwright first — navigation/external site tasks (more specific, checked before agent)
  for (const p of PLAYWRIGHT_PATTERNS) {
    if (p.test(message)) return "playwright";
  }

  // Agent — current-page DOM interaction only
  for (const p of AGENT_PATTERNS) {
    if (p.test(message)) return "agent";
  }

  // Default: streaming chat
  return "chat";
}

// ═══════════════════════════════════════════════════
// Tab Intelligence: Local Commands
// ═══════════════════════════════════════════════════

const TAB_COMMAND_PATTERNS = [
  { pattern: /^(list|show|what are)\s*(my\s*)?(open\s*)?tabs/i, action: "list" },
  { pattern: /close\s*(all\s*)?duplicate\s*tabs/i, action: "close_duplicates" },
  { pattern: /group\s*(my\s*)?(open\s*)?tabs/i, action: "group" },
];

async function handleTabCommand(message) {
  for (const { pattern, action } of TAB_COMMAND_PATTERNS) {
    if (!pattern.test(message)) continue;

    if (action === "list") {
      const resp = await chrome.runtime.sendMessage({ type: "GET_ALL_TABS" });
      const tabs = resp?.tabs || [];
      if (tabs.length === 0) return "No tracked tabs.";
      let html = `<strong>${tabs.length} open tabs:</strong><br><br>`;
      tabs.forEach((t, i) => {
        html += `${i + 1}. <strong>${escapeHtml(t.title || "Untitled")}</strong><br><span style="color:var(--text-muted);font-size:11px;">${escapeHtml(t.domain)}</span><br>`;
      });
      return html;
    }

    if (action === "close_duplicates") {
      const resp = await chrome.runtime.sendMessage({ type: "CLOSE_DUPLICATE_TABS" });
      const count = resp?.closed || 0;
      return count > 0
        ? `Closed <strong>${count}</strong> duplicate tab${count > 1 ? "s" : ""}.`
        : "No duplicate tabs found.";
    }

    if (action === "group") {
      const resp = await chrome.runtime.sendMessage({ type: "GROUP_TABS_BY_DOMAIN" });
      const count = resp?.groups || 0;
      return count > 0
        ? `Grouped tabs into <strong>${count}</strong> domain group${count > 1 ? "s" : ""}.`
        : "Not enough tabs to group.";
    }
  }
  return null;
}

// ═══════════════════════════════════════════════════
// Execution Path 1: Streaming Chat
// ═══════════════════════════════════════════════════

async function executeStreamingChat(message) {
  setExecutionMode("streaming");
  setStatus("Analyzing page...", "working");

  const typing = showTyping("Analyzing page...");

  try {
    const pageContext = await getPageContext();

    // Enrich with tab summary
    try {
      const tabResp = await chrome.runtime.sendMessage({ type: "GET_ALL_TABS" });
      if (tabResp?.tabs) {
        pageContext.tabCount = tabResp.tabs.length;
        pageContext.tabSummary = tabResp.tabs.slice(0, 10).map(t => `${t.title} (${t.domain})`).join("; ");
      }
    } catch (e) { /* ignore */ }

    // Update typing text
    const typingLabel = typing.querySelector(".typing-label");
    if (typingLabel) typingLabel.textContent = "Generating response...";

    const body = {
      message: message || "Describe this image",
      page_context: pageContext || {},
    };

    const model = getSelectedModel();
    if (model) body.model = model;

    // Add attachment
    if (STATE.pendingAttachment) {
      body.attachments = [STATE.pendingAttachment];
      clearAttachment();
    }

    const hasImage = body.attachments?.some(a => a.type === "image");

    if (!hasImage) {
      // --- SSE Streaming Path ---
      removeTyping();

      const msgDiv = addMessage(
        `<div class="markdown-body"><span class="streaming-cursor"></span></div>`,
        "msg-jarvis"
      );
      const mdBody = msgDiv.querySelector(".markdown-body");
      let fullText = "";
      let streamSources = [];

      STATE.abortController = new AbortController();

      const resp = await fetch(SERVER + "/api/browser/ask/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: STATE.abortController.signal,
      });

      if (!resp.ok) throw new Error(`Server error: ${resp.status}`);

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop();

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const event = JSON.parse(line.slice(6));
            if (event.type === "token") {
              fullText += event.token;
              mdBody.innerHTML = renderMarkdown(fullText) + '<span class="streaming-cursor"></span>';
              DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
            } else if (event.type === "sources") {
              streamSources = event.sources || [];
            } else if (event.type === "error") {
              throw new Error(event.error);
            }
          } catch (parseErr) {
            if (parseErr.message && !parseErr.message.includes("JSON")) throw parseErr;
          }
        }
      }

      // Finalize
      mdBody.innerHTML = renderMarkdown(fullText);
      if (streamSources.length > 0) renderSources(streamSources);

    } else {
      // --- Non-streaming path (image attachments) ---
      const data = await serverFetch("/api/browser/ask", body);
      removeTyping();

      addMessage(
        `<div class="markdown-body">${renderMarkdown(data.response)}</div>`,
        "msg-jarvis"
      );

      if (data.sources && data.sources.length > 0) renderSources(data.sources);
    }

    saveChatHistory();
    setStatus("Ready");

  } catch (e) {
    if (e.name === "AbortError") {
      removeTyping();
      addMessage("Stopped by user.", "msg-error");
    } else {
      removeTyping();
      const errorDiv = addMessage(
        "Connection error: " + escapeHtml(e.message) +
        ' <button class="retry-btn">Retry</button>',
        "msg-error"
      );
      errorDiv.querySelector(".retry-btn")?.addEventListener("click", () => {
        errorDiv.remove();
        DOM.commandInput.value = message;
        handleSubmit();
      });
    }
    saveChatHistory();
    setStatus("Error", "error");
  } finally {
    STATE.abortController = null;
    setExecutionMode("idle");
  }
}

// ═══════════════════════════════════════════════════
// Execution Path 2: Agent Mode
// ═══════════════════════════════════════════════════

async function executeAgentTask(task) {
  setExecutionMode("agent");
  setStatus("Agent running...", "working");
  STATE.stepCount = 0;

  addMessage(`<strong>Task:</strong> ${escapeHtml(task)}`, "msg-user");

  try {
    const pageContext = await getPageContext();

    const startBody = { task, page_context: pageContext };
    const model = getSelectedModel();
    if (model) startBody.model = model;

    const startData = await serverFetch("/api/browser/agent/start", startBody);
    STATE.sessionId = startData.session_id;

    while (STATE.mode === "agent" && STATE.stepCount < STATE.maxSteps) {
      STATE.stepCount++;

      showAgentThinking();
      await sleep(300);
      if (STATE.mode !== "agent") { removeAgentThinking(); break; }

      const observation = await getPageContext();

      const stepData = await serverFetch("/api/browser/agent/step", {
        session_id: STATE.sessionId,
        observation,
      });

      removeAgentThinking();

      if (stepData.type === "finish") {
        const action = stepData.action || {};
        addMessage(`Done: ${escapeHtml(action.reason || "Task complete")}`, "msg-done agent-success");
        break;
      }

      if (stepData.type === "error") {
        addMessage(escapeHtml(stepData.message || "Unknown error"), "msg-error agent-error");
        if (stepData.requires_confirmation) {
          const confirmed = await showConfirmation(stepData.message);
          if (!confirmed) break;
          continue;
        }
        break;
      }

      if (stepData.type === "needs_confirmation") {
        const action = stepData.action || {};
        const confirmed = await showConfirmation(
          `Agent wants to: ${action.type} — ${action.reason || escapeHtml(JSON.stringify(action))}`
        );
        if (!confirmed) {
          addMessage("Action denied by user", "msg-error agent-error");
          break;
        }
        await executeActionInTab(action);
        continue;
      }

      // Normal step — execute silently, no card, no error toast
      const action = stepData.action || {};
      await executeActionInTab(action);

      await sleep(500);
    }
  } catch (e) {
    removeAgentThinking();
    addMessage("Error: " + escapeHtml(e.message), "msg-error agent-error");
  } finally {
    // Send stop to server
    if (STATE.sessionId) {
      try {
        await serverFetch("/api/browser/agent/stop", { session_id: STATE.sessionId });
      } catch (e) { /* ignore */ }
    }
    STATE.sessionId = null;
    setExecutionMode("idle");
    setStatus("Ready");
  }
}

// ═══════════════════════════════════════════════════
// Execution Path 3: Playwright Mode
// ═══════════════════════════════════════════════════

async function executePlaywrightTask(task) {
  setExecutionMode("playwright");
  setStatus("Auto agent running...", "working");
  STATE.stepCount = 0;

  addMessage(`<strong>Task:</strong> ${escapeHtml(task)}`, "msg-user");
  showAgentThinking();

  try {
    const body = {
      task,
      headless: DOM.autoHeadless?.checked || false,
    };
    const model = getSelectedModel();
    if (model) body.model = model;

    const data = await serverFetch("/api/browser/playwright/start", body);
    STATE.sessionId = data.session_id;

    let lastStepCount = 0;

    STATE.pollingInterval = setInterval(async () => {
      if (STATE.mode !== "playwright" || !STATE.sessionId) {
        clearInterval(STATE.pollingInterval);
        STATE.pollingInterval = null;
        return;
      }

      try {
        const status = await serverFetch("/api/browser/playwright/status", {
          session_id: STATE.sessionId,
        });

        const steps = status.steps || [];
        const newSteps = steps.length > lastStepCount;

        // Show live screenshot if enabled (no step cards, just visual feedback)
        if (newSteps && DOM.autoScreenshots?.checked) {
          try {
            const ssData = await serverFetch("/api/browser/playwright/screenshot", {
              session_id: STATE.sessionId,
            });
            if (ssData.screenshot) {
              // Replace previous screenshot if any (only keep latest)
              const prev = DOM.executionFeed.querySelector(".playwright-screenshot");
              if (prev) prev.remove();
              const imgDiv = document.createElement("div");
              imgDiv.className = "playwright-screenshot";
              imgDiv.innerHTML = `<img src="data:image/jpeg;base64,${ssData.screenshot}" alt="Screenshot">`;
              DOM.executionFeed.appendChild(imgDiv);
              DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
            }
          } catch (e) { /* screenshot not available */ }
        }

        lastStepCount = steps.length;

        if (status.status === "completed") {
          removeAgentThinking();
          addMessage(
            `<div class="markdown-body">${renderMarkdown(status.result || "Task completed")}</div>`,
            "msg-done agent-success"
          );
          finishPlaywright(false);
        } else if (status.status === "error") {
          removeAgentThinking();
          addMessage("Error: " + escapeHtml(status.error || "Unknown"), "msg-error agent-error");
          finishPlaywright(false);
        }
      } catch (e) {
        // Server may be busy
      }
    }, 1200);

  } catch (e) {
    removeAgentThinking();
    addMessage("Error: " + escapeHtml(e.message), "msg-error agent-error");
    finishPlaywright(false);
  }
}

function finishPlaywright(sendStop = true) {
  if (STATE.pollingInterval) {
    clearInterval(STATE.pollingInterval);
    STATE.pollingInterval = null;
  }
  if (sendStop && STATE.sessionId) {
    serverFetch("/api/browser/playwright/stop", { session_id: STATE.sessionId }).catch(() => {});
  }
  STATE.sessionId = null;
  setExecutionMode("idle");
  setStatus("Ready");
}

// ═══════════════════════════════════════════════════
// Unified Stop
// ═══════════════════════════════════════════════════

function stopExecution() {
  const mode = STATE.mode;

  if (mode === "streaming" && STATE.abortController) {
    STATE.abortController.abort();
  } else if (mode === "agent") {
    // Break the agent loop by switching mode
    setExecutionMode("idle");
    if (STATE.sessionId) {
      serverFetch("/api/browser/agent/stop", { session_id: STATE.sessionId }).catch(() => {});
      STATE.sessionId = null;
    }
    setStatus("Stopped");
  } else if (mode === "playwright") {
    finishPlaywright(true);
    setStatus("Stopped");
  }
}

// ═══════════════════════════════════════════════════
// Unified Submit Handler
// ═══════════════════════════════════════════════════

async function handleSubmit() {
  if (STATE.mode !== "idle") return;

  const message = DOM.commandInput.value.trim();
  if (!message && !STATE.pendingAttachment) return;

  DOM.commandInput.value = "";
  DOM.commandInput.style.height = "auto";

  // Handle tab commands locally
  if (!STATE.pendingAttachment) {
    try {
      const tabResult = await handleTabCommand(message);
      if (tabResult !== null) {
        addMessage(escapeHtml(message), "msg-user");
        addMessage(`<div class="markdown-body">${tabResult}</div>`, "msg-jarvis");
        saveChatHistory();
        return;
      }
    } catch (e) { /* fallthrough */ }
  }

  // Show user message
  let userHtml = escapeHtml(message);
  if (STATE.pendingAttachment && STATE.pendingAttachment.type === "image") {
    userHtml = `<img src="data:${STATE.pendingAttachment.mime};base64,${STATE.pendingAttachment.data}" class="msg-image">${userHtml ? "<br>" + userHtml : ""}`;
  } else if (STATE.pendingAttachment) {
    userHtml = `<span class="attach-badge">📎 ${escapeHtml(STATE.pendingAttachment.filename)}</span>${userHtml ? "<br>" + userHtml : ""}`;
  }
  addMessage(userHtml, "msg-user");

  // Classify and route
  const intent = classifyIntent(message);

  if (intent === "agent") {
    await executeAgentTask(message);
  } else if (intent === "playwright") {
    await executePlaywrightTask(message);
  } else {
    await executeStreamingChat(message);
  }
}

// ═══════════════════════════════════════════════════
// Context Strip
// ═══════════════════════════════════════════════════

function detectPageType(url) {
  if (!url) return "generic";
  if (url.includes("youtube.com/watch")) return "youtube";
  if (url.includes("github.com")) return "github";
  if (url.includes("stackoverflow.com") || url.includes("stackexchange.com")) return "code";
  if (url.includes("docs.") || url.includes("developer.") || url.includes("api.")) return "docs";
  if (url.startsWith("chrome://") || url.startsWith("chrome-extension://")) return "chrome";
  // Article heuristic: common news/blog domains or long paths
  if (/\/(article|blog|post|news|story)\//i.test(url)) return "article";
  return "generic";
}

const PAGE_TYPE_CONFIG = {
  youtube: { icon: "smart_display", label: "YouTube Video" },
  github: { icon: "code", label: "GitHub" },
  code: { icon: "terminal", label: "Code / Q&A" },
  docs: { icon: "description", label: "Documentation" },
  article: { icon: "article", label: "Article" },
  chrome: { icon: "settings", label: "Browser Page" },
  generic: { icon: "language", label: "Web Page" },
};

async function updateContextStrip() {
  try {
    const tab = await getActiveTab();
    if (!tab || !tab.url) {
      DOM.contextStrip.style.display = "none";
      return;
    }

    const pageType = detectPageType(tab.url);
    STATE.currentPageType = pageType;

    if (pageType === "chrome") {
      DOM.contextStrip.style.display = "none";
      return;
    }

    const config = PAGE_TYPE_CONFIG[pageType];
    DOM.contextIcon.textContent = config.icon;

    // Build context text
    let domain = "";
    try { domain = new URL(tab.url).hostname.replace("www.", ""); } catch (e) {}
    let text = `${config.label}: ${domain}`;
    if (tab.title && tab.title !== domain) {
      const shortTitle = tab.title.length > 50 ? tab.title.slice(0, 50) + "..." : tab.title;
      text = `${config.label}: ${shortTitle}`;
    }

    DOM.contextText.textContent = text;
    DOM.contextStrip.style.display = "flex";

    // Update action chips for this page type
    renderActionChips(pageType);
  } catch (e) {
    DOM.contextStrip.style.display = "none";
  }
}

// ═══════════════════════════════════════════════════
// Smart Action Chips
// ═══════════════════════════════════════════════════

const ACTION_CHIP_SETS = {
  generic: [
    { label: "Summarize", icon: "summarize", prompt: "Summarize this page in bullet points" },
    { label: "Extract", icon: "link", prompt: "Extract all links from this page" },
    { label: "Explain", icon: "school", prompt: "Explain what this page is about in simple terms" },
  ],
  youtube: [
    { label: "Summarize video", icon: "smart_display", prompt: null }, // filled dynamically
    { label: "Key moments", icon: "schedule", prompt: null },
    { label: "Transcript", icon: "subtitles", prompt: "Get the transcript of this YouTube video" },
  ],
  github: [
    { label: "Explain repo", icon: "code", prompt: "Explain what this GitHub repository does" },
    { label: "Summarize README", icon: "description", prompt: "Summarize the README of this page" },
    { label: "Review code", icon: "rate_review", prompt: "Review the code on this page" },
  ],
  article: [
    { label: "Summarize", icon: "summarize", prompt: "Summarize this article in bullet points" },
    { label: "Key points", icon: "lightbulb", prompt: "What are the key points of this article?" },
    { label: "Draft reply", icon: "edit", prompt: "Draft a reply or comment about this article" },
  ],
  code: [
    { label: "Explain", icon: "school", prompt: "Explain the code on this page" },
    { label: "Summarize", icon: "summarize", prompt: "Summarize this page" },
    { label: "Simplify", icon: "auto_fix_high", prompt: "Simplify the explanation on this page" },
  ],
  docs: [
    { label: "Summarize", icon: "summarize", prompt: "Summarize this documentation page" },
    { label: "Examples", icon: "code", prompt: "Show me code examples from this page" },
    { label: "Explain", icon: "school", prompt: "Explain this in simple terms" },
  ],
};

function renderActionChips(pageType) {
  const chips = ACTION_CHIP_SETS[pageType] || ACTION_CHIP_SETS.generic;
  DOM.actionChips.innerHTML = "";

  chips.forEach(chip => {
    const btn = document.createElement("button");
    btn.className = "action-chip";
    btn.innerHTML = `<span class="material-symbols-outlined">${chip.icon}</span>${escapeHtml(chip.label)}`;

    btn.addEventListener("click", () => {
      let prompt = chip.prompt;

      // YouTube dynamic prompts
      if (pageType === "youtube" && STATE.youtubeContext) {
        const ctx = STATE.youtubeContext;
        if (chip.label === "Summarize video") {
          prompt = `Summarize this YouTube video: ${ctx.title}`;
        } else if (chip.label === "Key moments") {
          prompt = `List the key moments and timestamps from this YouTube video: ${ctx.title}`;
        }
      }

      if (prompt) {
        DOM.commandInput.value = prompt;
        handleSubmit();
      }
    });

    DOM.actionChips.appendChild(btn);
  });
}

// ═══════════════════════════════════════════════════
// Slash Command Palette
// ═══════════════════════════════════════════════════

const SLASH_COMMANDS = [
  { name: "summarize", icon: "summarize", desc: "Summarize current page", template: "Summarize this page in bullet points", instant: true },
  { name: "explain", icon: "school", desc: "Explain page content simply", template: "Explain what this page is about in simple terms", instant: true },
  { name: "translate", icon: "translate", desc: "Translate page to a language", template: "Translate this page to ", instant: false },
  { name: "code", icon: "code", desc: "Explain code on this page", template: "Explain the code on this page", instant: true },
  { name: "links", icon: "link", desc: "Extract all links from page", template: "Extract all links from this page", instant: true },
  { name: "search", icon: "travel_explore", desc: "Search the web", template: "Search the web for ", instant: false },
  { name: "youtube", icon: "smart_display", desc: "Summarize YouTube video", template: "Summarize this YouTube video", instant: true },
  { name: "compare", icon: "compare", desc: "Compare open tab contents", template: "Compare the content of my open tabs", instant: true },
  { name: "remember", icon: "bookmark_add", desc: "Save a note to memory", template: "Remember: ", instant: false },
  { name: "recall", icon: "manage_search", desc: "Search your memory", template: "Recall: ", instant: false },
  { name: "clear", icon: "delete_sweep", desc: "Clear chat history", template: null, action: "clear" },
  { name: "tabs", icon: "tab", desc: "List open tabs", template: "List all my open tabs with their URLs", instant: true },
];

let paletteVisible = false;
let paletteSelectedIndex = 0;
let filteredCommands = [];

function showCommandPalette(filter = "") {
  const query = filter.toLowerCase();
  filteredCommands = query
    ? SLASH_COMMANDS.filter(c => c.name.startsWith(query))
    : [...SLASH_COMMANDS];

  if (filteredCommands.length === 0) {
    hideCommandPalette();
    return;
  }

  paletteSelectedIndex = 0;
  renderCommandList();
  DOM.commandPalette.style.display = "block";
  paletteVisible = true;
}

function hideCommandPalette() {
  DOM.commandPalette.style.display = "none";
  paletteVisible = false;
  paletteSelectedIndex = 0;
  filteredCommands = [];
}

function renderCommandList() {
  DOM.commandList.innerHTML = "";
  filteredCommands.forEach((cmd, i) => {
    const item = document.createElement("div");
    item.className = "command-item" + (i === paletteSelectedIndex ? " selected" : "");
    item.innerHTML = `
      <div class="command-item-icon"><span class="material-symbols-outlined">${cmd.icon}</span></div>
      <div class="command-item-info">
        <div class="command-item-name"><span class="cmd-highlight">/${cmd.name}</span></div>
        <div class="command-item-desc">${escapeHtml(cmd.desc)}</div>
      </div>
    `;
    item.addEventListener("click", () => selectCommand(i));
    item.addEventListener("mouseenter", () => {
      paletteSelectedIndex = i;
      updatePaletteSelection();
    });
    DOM.commandList.appendChild(item);
  });
}

function updatePaletteSelection() {
  const items = DOM.commandList.querySelectorAll(".command-item");
  items.forEach((el, i) => el.classList.toggle("selected", i === paletteSelectedIndex));
  items[paletteSelectedIndex]?.scrollIntoView({ block: "nearest" });
}

function selectCommand(index) {
  const cmd = filteredCommands[index];
  if (!cmd) return;
  hideCommandPalette();

  if (cmd.action === "clear") {
    clearChatHistory();
    DOM.commandInput.value = "";
    return;
  }

  if (cmd.instant && cmd.template) {
    DOM.commandInput.value = cmd.template;
    handleSubmit();
  } else if (cmd.template) {
    DOM.commandInput.value = cmd.template;
    DOM.commandInput.focus();
    DOM.commandInput.selectionStart = DOM.commandInput.selectionEnd = DOM.commandInput.value.length;
  }
}

// ═══════════════════════════════════════════════════
// Chat History Persistence
// ═══════════════════════════════════════════════════

const HISTORY_KEY = "jarvis_chat_history";

function saveChatHistory() {
  const messages = [];
  DOM.executionFeed.querySelectorAll(".msg.msg-user, .msg.msg-jarvis, .sources-wrapper").forEach((el) => {
    if (el.classList.contains("typing-msg")) return;
    messages.push({ html: el.outerHTML });
  });
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(messages.slice(-80)));
  } catch (e) { /* storage full */ }
}

function restoreChatHistory() {
  try {
    const saved = localStorage.getItem(HISTORY_KEY);
    if (!saved) return;
    const messages = JSON.parse(saved);
    for (const msg of messages) {
      const temp = document.createElement("div");
      temp.innerHTML = msg.html;
      const el = temp.firstElementChild;
      if (el) DOM.executionFeed.appendChild(el);
    }
    DOM.executionFeed.scrollTop = DOM.executionFeed.scrollHeight;
  } catch (e) { /* corrupt data */ }
}

function clearChatHistory() {
  // Remove all messages but keep welcome state
  const children = Array.from(DOM.executionFeed.children);
  children.forEach(el => {
    if (el.id !== "welcomeState") el.remove();
  });
  localStorage.removeItem(HISTORY_KEY);
  updateWelcomeState();
}

// ═══════════════════════════════════════════════════
// Model Selector
// ═══════════════════════════════════════════════════

const MODEL_KEY = "jarvis_selected_model";

function getSelectedModel() {
  return DOM.modelSelect?.value || "";
}

// Restore saved model
try {
  const saved = localStorage.getItem(MODEL_KEY);
  if (saved && DOM.modelSelect) {
    DOM.modelSelect.value = saved;
  }
} catch (e) { /* ignore */ }

if (DOM.modelSelect) {
  DOM.modelSelect.addEventListener("change", () => {
    localStorage.setItem(MODEL_KEY, DOM.modelSelect.value);
  });
}

// ═══════════════════════════════════════════════════
// Textarea Auto-resize
// ═══════════════════════════════════════════════════

if (DOM.commandInput) {
  DOM.commandInput.addEventListener("input", function () {
    this.style.height = "auto";
    this.style.height = Math.min(this.scrollHeight, 120) + "px";
  });
}

// ═══════════════════════════════════════════════════
// Voice Input
// ═══════════════════════════════════════════════════

let recognition = null;
let isRecording = false;

function initVoiceInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    if (DOM.micBtn) DOM.micBtn.style.display = "none";
    return;
  }

  recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  recognition.onresult = (event) => {
    let transcript = "";
    for (let i = 0; i < event.results.length; i++) {
      transcript += event.results[i][0].transcript;
    }
    DOM.commandInput.value = transcript;
  };

  recognition.onend = () => {
    isRecording = false;
    DOM.micBtn.classList.remove("recording");
  };

  recognition.onerror = () => {
    isRecording = false;
    DOM.micBtn.classList.remove("recording");
  };
}

if (DOM.micBtn) {
  DOM.micBtn.addEventListener("click", () => {
    if (!recognition) {
      initVoiceInput();
      if (!recognition) return;
    }
    if (isRecording) {
      recognition.stop();
      isRecording = false;
      DOM.micBtn.classList.remove("recording");
    } else {
      recognition.start();
      isRecording = true;
      DOM.micBtn.classList.add("recording");
    }
  });
}

// ═══════════════════════════════════════════════════
// Attachment Handling
// ═══════════════════════════════════════════════════

if (DOM.attachBtn && DOM.fileInput) {
  DOM.attachBtn.addEventListener("click", () => DOM.fileInput.click());

  DOM.fileInput.addEventListener("change", async () => {
    const file = DOM.fileInput.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = () => {
      const base64 = reader.result.split(",")[1];
      STATE.pendingAttachment = {
        type: file.type.startsWith("image/") ? "image" : "file",
        data: base64,
        filename: file.name,
        mime: file.type,
      };

      DOM.attachmentPreview.style.display = "flex";
      if (STATE.pendingAttachment.type === "image") {
        DOM.attachmentPreview.innerHTML = `
          <img src="${reader.result}" class="attach-thumb">
          <span class="attach-name">${escapeHtml(file.name)}</span>
          <button class="attach-remove" title="Remove">&times;</button>
        `;
      } else {
        DOM.attachmentPreview.innerHTML = `
          <span class="attach-icon">📎</span>
          <span class="attach-name">${escapeHtml(file.name)}</span>
          <button class="attach-remove" title="Remove">&times;</button>
        `;
      }

      DOM.attachmentPreview.querySelector(".attach-remove").addEventListener("click", clearAttachment);
    };
    reader.readAsDataURL(file);
    DOM.fileInput.value = "";
  });
}

function clearAttachment() {
  STATE.pendingAttachment = null;
  DOM.attachmentPreview.style.display = "none";
  DOM.attachmentPreview.innerHTML = "";
}

// ═══════════════════════════════════════════════════
// Event Wiring
// ═══════════════════════════════════════════════════

// Send button
DOM.sendBtn.addEventListener("click", handleSubmit);

// Input keydown
DOM.commandInput.addEventListener("keydown", (e) => {
  // Command palette keyboard navigation
  if (paletteVisible) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      paletteSelectedIndex = (paletteSelectedIndex + 1) % filteredCommands.length;
      updatePaletteSelection();
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      paletteSelectedIndex = (paletteSelectedIndex - 1 + filteredCommands.length) % filteredCommands.length;
      updatePaletteSelection();
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      selectCommand(paletteSelectedIndex);
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      hideCommandPalette();
      DOM.commandInput.value = "";
      return;
    }
    if (e.key === "Tab") {
      e.preventDefault();
      selectCommand(paletteSelectedIndex);
      return;
    }
  }

  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    handleSubmit();
  }
});

// Slash command detection on input
DOM.commandInput.addEventListener("input", () => {
  const val = DOM.commandInput.value;
  if (val.startsWith("/")) {
    const filter = val.slice(1).split(" ")[0];
    if (!val.includes(" ")) {
      showCommandPalette(filter);
    } else {
      hideCommandPalette();
    }
  } else {
    if (paletteVisible) hideCommandPalette();
  }
});

// Dismiss palette on click outside
document.addEventListener("click", (e) => {
  if (paletteVisible && !DOM.commandPalette.contains(e.target) && e.target !== DOM.commandInput) {
    hideCommandPalette();
  }
});

// Stop button
DOM.stopBtn.addEventListener("click", stopExecution);

// Close button
if (DOM.closeBtn) {
  DOM.closeBtn.addEventListener("click", () => window.close());
}

// Settings panel
if (DOM.settingsBtn) {
  DOM.settingsBtn.addEventListener("click", () => {
    DOM.settingsPanel.style.display = "flex";
  });
}
if (DOM.settingsClose) {
  DOM.settingsClose.addEventListener("click", () => {
    DOM.settingsPanel.style.display = "none";
  });
}
// Close settings on overlay click
if (DOM.settingsPanel) {
  DOM.settingsPanel.addEventListener("click", (e) => {
    if (e.target === DOM.settingsPanel) DOM.settingsPanel.style.display = "none";
  });
}

// Clear history
if (DOM.clearHistory) {
  DOM.clearHistory.addEventListener("click", () => {
    clearChatHistory();
    DOM.settingsPanel.style.display = "none";
  });
}

// History button — scroll to top / show welcome
if (DOM.historyBtn) {
  DOM.historyBtn.addEventListener("click", () => {
    DOM.executionFeed.scrollTop = 0;
  });
}

// ═══════════════════════════════════════════════════
// Chrome Message Listener
// ═══════════════════════════════════════════════════

chrome.runtime.onMessage.addListener((request, _sender, sendResponse) => {
  if (request.type === "YOUTUBE_CONTEXT") {
    STATE.youtubeContext = request;
    STATE.currentPageType = "youtube";
    renderActionChips("youtube");

    // Update context strip
    DOM.contextIcon.textContent = "smart_display";
    DOM.contextText.textContent = `YouTube: ${request.title || "Video"}`;
    DOM.contextStrip.style.display = "flex";

    sendResponse({ ok: true });
  } else if (request.type === "HIGHLIGHT_TO_SIDEBAR") {
    DOM.commandInput.value = request.text;
    handleSubmit();
    sendResponse({ ok: true });
  } else if (request.type === "HIGHLIGHT_RESPONSE") {
    addMessage(escapeHtml(request.question), "msg-user");
    addMessage(`<div class="markdown-body">${renderMarkdown(request.response)}</div>`, "msg-jarvis");
    saveChatHistory();
    sendResponse({ ok: true });
  }
  return true;
});

// Tab switch / page load listeners
chrome.tabs.onActivated?.addListener(() => {
  setTimeout(updateContextStrip, 500);
});
chrome.tabs.onUpdated?.addListener((_tabId, changeInfo) => {
  if (changeInfo.status === "complete") setTimeout(updateContextStrip, 500);
});

// ═══════════════════════════════════════════════════
// Init
// ═══════════════════════════════════════════════════

initVoiceInput();
restoreChatHistory();
updateWelcomeState();
checkServer();
setInterval(checkServer, 30000);
updateContextStrip();
renderActionChips("generic");
