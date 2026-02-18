// Jarvis Browser Assistant — Service Worker
// Opens side panel on extension icon click and routes messages

chrome.action.onClicked.addListener((tab) => {
  chrome.sidePanel.open({ windowId: tab.windowId });
});

// ---- Context Menu: "Ask Jarvis about this" ----

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "jarvis-ask-selection",
    title: "Ask Jarvis about this",
    contexts: ["selection"],
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "jarvis-ask-selection" && tab?.id) {
    chrome.tabs.sendMessage(tab.id, { type: "ASK_JARVIS_SELECTION" });
  }
});

// ---- Tab Intelligence: Registry ----

const tabRegistry = new Map(); // tabId -> {url, title, domain, lastActive, openedAt}

function getDomain(url) {
  try { return new URL(url).hostname; } catch { return ""; }
}

function trackTab(tabId, tab) {
  if (!tab || !tab.url || tab.url.startsWith("chrome://") || tab.url.startsWith("chrome-extension://")) return;
  tabRegistry.set(tabId, {
    url: tab.url,
    title: tab.title || "",
    domain: getDomain(tab.url),
    lastActive: Date.now(),
    openedAt: tabRegistry.get(tabId)?.openedAt || Date.now(),
  });
}

// Track on tab updates
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status === "complete") {
    trackTab(tabId, tab);
    // Also inject content script
    try {
      await chrome.scripting.executeScript({
        target: { tabId },
        files: ["content.js"],
      });
    } catch (e) { /* expected on restricted pages */ }
  }
});

// Track on tab activation
chrome.tabs.onActivated.addListener(async (activeInfo) => {
  try {
    const tab = await chrome.tabs.get(activeInfo.tabId);
    trackTab(activeInfo.tabId, tab);
    // Inject content script
    await chrome.scripting.executeScript({
      target: { tabId: activeInfo.tabId },
      files: ["content.js"],
    });
  } catch (e) { /* chrome:// pages etc */ }
});

// Clean up on tab close
chrome.tabs.onRemoved.addListener((tabId) => {
  tabRegistry.delete(tabId);
});

// Initialize registry with existing tabs
chrome.tabs.query({}, (tabs) => {
  for (const tab of tabs) {
    if (tab.id) trackTab(tab.id, tab);
  }
});

// ---- Message Router ----

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  // Tab intelligence commands
  if (request.type === "GET_ALL_TABS") {
    const tabs = [];
    tabRegistry.forEach((info, tabId) => {
      tabs.push({ tabId, ...info });
    });
    tabs.sort((a, b) => b.lastActive - a.lastActive);
    sendResponse({ tabs });
    return true;
  }

  if (request.type === "CLOSE_TABS") {
    // request.tabIds = [id1, id2, ...]
    const ids = request.tabIds || [];
    if (ids.length > 0) {
      chrome.tabs.remove(ids);
      ids.forEach(id => tabRegistry.delete(id));
    }
    sendResponse({ closed: ids.length });
    return true;
  }

  if (request.type === "CLOSE_DUPLICATE_TABS") {
    // Close tabs with duplicate URLs, keeping the most recently active
    const urlMap = new Map(); // url -> [{tabId, lastActive}]
    tabRegistry.forEach((info, tabId) => {
      if (!urlMap.has(info.url)) urlMap.set(info.url, []);
      urlMap.get(info.url).push({ tabId, lastActive: info.lastActive });
    });
    const toClose = [];
    urlMap.forEach((entries) => {
      if (entries.length > 1) {
        entries.sort((a, b) => b.lastActive - a.lastActive);
        for (let i = 1; i < entries.length; i++) {
          toClose.push(entries[i].tabId);
        }
      }
    });
    if (toClose.length > 0) {
      chrome.tabs.remove(toClose);
      toClose.forEach(id => tabRegistry.delete(id));
    }
    sendResponse({ closed: toClose.length });
    return true;
  }

  if (request.type === "GROUP_TABS_BY_DOMAIN") {
    // Group tabs by domain
    const domainMap = new Map();
    tabRegistry.forEach((info, tabId) => {
      if (!info.domain) return;
      if (!domainMap.has(info.domain)) domainMap.set(info.domain, []);
      domainMap.get(info.domain).push(tabId);
    });
    let groupCount = 0;
    domainMap.forEach((tabIds, domain) => {
      if (tabIds.length >= 2) {
        chrome.tabs.group({ tabIds }).then(groupId => {
          chrome.tabGroups.update(groupId, { title: domain, collapsed: false });
        }).catch(() => {});
        groupCount++;
      }
    });
    sendResponse({ groups: groupCount });
    return true;
  }

  if (request.type === "SWITCH_TO_TAB") {
    // request.tabId
    if (request.tabId) {
      chrome.tabs.update(request.tabId, { active: true });
    }
    sendResponse({ ok: true });
    return true;
  }

  // Relay messages to content script
  if (request.target === "content") {
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      if (tabs[0]) {
        chrome.tabs.sendMessage(tabs[0].id, request, (response) => {
          sendResponse(response);
        });
      } else {
        sendResponse({ error: "No active tab" });
      }
    });
    return true;
  }

  return false;
});
