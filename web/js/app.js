// ============================================
// J.A.R.V.I.S. Dashboard v2 - Frontend
// ============================================

const socket = io();
const chatMessages = document.getElementById("chatMessages");
const chatInput = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const micBtn = document.getElementById("micBtn");
const typingIndicator = document.getElementById("typingIndicator");

// Configure marked for safe markdown rendering
if (typeof marked !== "undefined") {
    marked.setOptions({ breaks: true, gfm: true });
}

// --- Navigation ---

document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("panel-" + btn.dataset.panel).classList.add("active");
    });
});

// --- HUD Status Bar ---

function updateHUD() {
    // Update time locally every second
    const now = new Date();
    const timeEl = document.getElementById("hudTime");
    const dateEl = document.getElementById("hudDate");
    if (timeEl) timeEl.textContent = now.toLocaleTimeString("en-US", { hour12: false });
    if (dateEl) dateEl.textContent = now.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

function fetchHUDStatus() {
    fetch("/api/status")
        .then((r) => r.json())
        .then((data) => {
            const weatherEl = document.getElementById("hudWeather");
            const weatherDetailEl = document.getElementById("hudWeatherDetail");
            const backendEl = document.getElementById("hudBackend");
            const uptimeEl = document.getElementById("hudUptime");
            const devicesEl = document.getElementById("hudDevices");

            if (data.weather) {
                if (weatherEl) weatherEl.textContent = data.weather.temp_f + "\u00B0F";
                if (weatherDetailEl) weatherDetailEl.textContent = data.weather.condition;
            }
            if (backendEl) backendEl.textContent = data.model || data.backend;
            if (uptimeEl) uptimeEl.textContent = "up " + data.uptime;
            if (devicesEl) devicesEl.textContent = data.devices_online;
        })
        .catch(() => {});
}

// Update clock every second, fetch status every 30s
setInterval(updateHUD, 1000);
setInterval(fetchHUDStatus, 30000);
updateHUD();

// --- Socket Events ---

socket.on("connect", () => {
    const dot = document.querySelector(".status-dot");
    const text = document.querySelector(".status-text");
    dot.classList.add("connected");
    text.textContent = "Online";
    loadConfig();
    fetchHUDStatus();
});

socket.on("disconnect", () => {
    const dot = document.querySelector(".status-dot");
    const text = document.querySelector(".status-text");
    dot.classList.remove("connected");
    text.textContent = "Disconnected";
});

socket.on("status", (data) => {
    console.log("Jarvis:", data.message);
});

socket.on("typing", (data) => {
    typingIndicator.style.display = data.status ? "flex" : "none";
    if (data.status) scrollToBottom();
});

// Load saved conversation history on connect
socket.on("load_history", (data) => {
    if (!data.messages || !data.messages.length) return;
    // Clear default greeting
    chatMessages.innerHTML = "";
    data.messages.forEach((msg) => {
        addMessage(msg.role, msg.text, msg.command, msg.timestamp, false);
    });
    scrollToBottom();
});

// Non-streaming fallback
socket.on("response", (data) => {
    addMessage("jarvis", data.text, data.command, null, true);
    scrollToBottom();
    speakText(data.text);
    updateDeviceStatus(data.command);
});

// --- Streaming events ---
let streamingDiv = null;
let streamingTextEl = null;
let streamingRawText = "";

socket.on("stream_start", () => {
    typingIndicator.style.display = "none";
    streamingRawText = "";
    playActivationSound();

    streamingDiv = document.createElement("div");
    streamingDiv.className = "message jarvis streaming";
    streamingDiv.innerHTML = `
        <div class="message-avatar">J</div>
        <div class="message-content"><p class="stream-text"></p></div>
    `;
    chatMessages.appendChild(streamingDiv);
    streamingTextEl = streamingDiv.querySelector(".stream-text");
    scrollToBottom();
});

socket.on("stream_token", (data) => {
    if (streamingTextEl) {
        streamingRawText += data.token;
        streamingTextEl.textContent = streamingRawText;
        scrollToBottom();
    }
});

socket.on("stream_end", (data) => {
    if (streamingDiv) {
        streamingDiv.classList.remove("streaming");
        const contentEl = streamingDiv.querySelector(".message-content");
        if (contentEl && data.text) {
            contentEl.innerHTML = renderMarkdown(data.text);

            if (data.command) {
                const badge = document.createElement("div");
                badge.className = "command-badge";
                badge.textContent = `${data.command.device}:${data.command.action} \u2192 ${data.command.status}`;
                contentEl.appendChild(badge);
            }

            // Footer with timestamp + feedback
            const footer = document.createElement("div");
            footer.className = "message-footer";
            footer.innerHTML = `
                <div class="message-time">${new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</div>
                ${buildFeedbackButtons(data.text)}
            `;
            contentEl.appendChild(footer);
        }
    }

    scrollToBottom();
    speakText(data.text);
    updateDeviceStatus(data.command);
    chatInput.focus();

    streamingDiv = null;
    streamingTextEl = null;
    streamingRawText = "";
});

function updateDeviceStatus(command) {
    if (!command) return;
    const statusEl = document.getElementById(command.device + "-status");
    if (statusEl) {
        statusEl.textContent = command.action.toUpperCase() + " - " + command.status;
        statusEl.style.color = command.status === "success" ? "var(--success)" : "var(--danger)";
    }
}

// --- Chat ---

function sendMessage() {
    const text = chatInput.value.trim();
    if (!text) return;

    addMessage("user", text, null, null, true);
    socket.emit("chat", { message: text });
    chatInput.value = "";
    scrollToBottom();
}

function addMessage(role, text, command, timestamp, animate) {
    const div = document.createElement("div");
    div.className = "message " + role;
    if (!animate) div.style.animation = "none";

    const renderedContent = role === "jarvis" ? renderMarkdown(text) : `<p>${escapeHtml(text)}</p>`;
    let extra = "";
    if (command) {
        extra += `<div class="command-badge">${command.device}:${command.action} \u2192 ${command.status}</div>`;
    }

    const ts = timestamp || new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
    const feedbackHtml = role === "jarvis" ? buildFeedbackButtons(text) : "";

    div.innerHTML = `
        <div class="message-avatar">${role === "jarvis" ? "J" : "Y"}</div>
        <div class="message-content">
            ${renderedContent}
            ${extra}
            <div class="message-footer">
                <div class="message-time">${ts}</div>
                ${feedbackHtml}
            </div>
        </div>
    `;

    chatMessages.appendChild(div);
}

function renderMarkdown(text) {
    if (typeof marked !== "undefined") {
        try {
            return marked.parse(text);
        } catch (e) {
            return `<p>${escapeHtml(text)}</p>`;
        }
    }
    return `<p>${escapeHtml(text)}</p>`;
}

function scrollToBottom() {
    setTimeout(() => {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }, 50);
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// --- Feedback ---

function buildFeedbackButtons(text) {
    const escaped = escapeHtml(text).replace(/'/g, "\\'").substring(0, 200);
    return `
        <div class="feedback-buttons">
            <button class="feedback-btn" onclick="sendFeedback(this, '${escaped}', 'up')" title="Good response">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>
            </button>
            <button class="feedback-btn" onclick="sendFeedback(this, '${escaped}', 'down')" title="Bad response">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>
            </button>
        </div>
    `;
}

function sendFeedback(btn, text, rating) {
    const container = btn.parentElement;
    container.querySelectorAll(".feedback-btn").forEach(b => b.disabled = true);
    btn.classList.add("feedback-active");
    socket.emit("feedback", { text, rating });
}

sendBtn.addEventListener("click", sendMessage);
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") sendMessage();
});

// --- Keyboard Shortcuts ---

document.addEventListener("keydown", (e) => {
    // Ctrl+M: Toggle TTS mute
    if (e.ctrlKey && e.key === "m") {
        e.preventDefault();
        toggleTTS();
    }
    // Escape: Clear input
    if (e.key === "Escape") {
        chatInput.value = "";
        chatInput.focus();
    }
});

// --- Activation Sound ---

function playActivationSound() {
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.type = "sine";
        osc.frequency.setValueAtTime(800, ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(1200, ctx.currentTime + 0.08);
        osc.frequency.exponentialRampToValueAtTime(900, ctx.currentTime + 0.15);
        gain.gain.setValueAtTime(0.06, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.2);
        osc.start(ctx.currentTime);
        osc.stop(ctx.currentTime + 0.2);
    } catch (e) {}
}

// --- Voice Input (Web Speech API) with Wake Word ---

let recognition = null;
let isRecording = false;
let wakeWordMode = false;  // Continuous listening for "Jarvis"
let wakeWordRecognition = null;

if ("webkitSpeechRecognition" in window || "SpeechRecognition" in window) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    // Manual recording (mic button)
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = "en-US";

    recognition.onresult = (event) => {
        let transcript = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
            transcript += event.results[i][0].transcript;
        }
        chatInput.value = transcript;
        if (event.results[event.results.length - 1].isFinal) {
            stopRecording();
            sendMessage();
        }
    };
    recognition.onerror = () => stopRecording();
    recognition.onend = () => stopRecording();

    // Wake word listener (continuous)
    wakeWordRecognition = new SpeechRecognition();
    wakeWordRecognition.continuous = true;
    wakeWordRecognition.interimResults = true;
    wakeWordRecognition.lang = "en-US";

    wakeWordRecognition.onresult = (event) => {
        for (let i = event.resultIndex; i < event.results.length; i++) {
            const transcript = event.results[i][0].transcript.toLowerCase().trim();
            // Check if wake word "jarvis" is spoken
            if (transcript.includes("jarvis")) {
                // Extract command after "jarvis" if any
                const jarvisIndex = transcript.indexOf("jarvis");
                const afterWake = transcript.substring(jarvisIndex + 6).trim();

                // Stop wake word listener, switch to command mode
                try { wakeWordRecognition.stop(); } catch (e) {}
                playActivationSound();

                if (afterWake && event.results[i].isFinal) {
                    // User said "Jarvis, do something" — send it directly
                    chatInput.value = afterWake;
                    sendMessage();
                    // Restart wake word after a delay
                    setTimeout(() => { if (wakeWordMode) startWakeWordListener(); }, 3000);
                } else {
                    // User just said "Jarvis" — start listening for command
                    micBtn.classList.add("wake-active");
                    chatInput.placeholder = "Listening for command...";
                    startRecording();
                    // When recording ends, restart wake word
                    const origOnEnd = recognition.onend;
                    recognition.onend = () => {
                        origOnEnd();
                        setTimeout(() => { if (wakeWordMode) startWakeWordListener(); }, 1000);
                        recognition.onend = origOnEnd;
                    };
                }
                return;
            }
        }
    };

    wakeWordRecognition.onerror = (e) => {
        if (e.error !== "no-speech" && e.error !== "aborted") {
            console.log("Wake word error:", e.error);
        }
    };

    wakeWordRecognition.onend = () => {
        // Restart if wake word mode is still on
        if (wakeWordMode && !isRecording) {
            setTimeout(() => { if (wakeWordMode) startWakeWordListener(); }, 500);
        }
    };
}

function startRecording() {
    if (!recognition) return;
    isRecording = true;
    micBtn.classList.add("recording");
    chatInput.placeholder = "Listening...";
    recognition.start();
}

function stopRecording() {
    if (!recognition) return;
    isRecording = false;
    micBtn.classList.remove("recording");
    micBtn.classList.remove("wake-active");
    chatInput.placeholder = "Ask Jarvis something...";
    try { recognition.stop(); } catch (e) {}
}

function startWakeWordListener() {
    if (!wakeWordRecognition || isRecording) return;
    try { wakeWordRecognition.start(); } catch (e) {}
}

function toggleWakeWord() {
    wakeWordMode = !wakeWordMode;
    const btn = document.getElementById("wakeWordToggle");
    if (wakeWordMode) {
        startWakeWordListener();
        if (btn) {
            btn.classList.add("wake-on");
            btn.title = "Wake word ON — say 'Jarvis' (click to disable)";
        }
    } else {
        try { wakeWordRecognition.stop(); } catch (e) {}
        if (btn) {
            btn.classList.remove("wake-on");
            btn.title = "Wake word OFF (click to enable)";
        }
    }
}

micBtn.addEventListener("click", () => {
    if (isRecording) {
        stopRecording();
    } else {
        startRecording();
    }
});

// --- Text-to-Speech ---

let ttsEnabled = true;
let ttsAudio = null;

function speakText(text) {
    if (!ttsEnabled || !text) return;

    if (ttsAudio) {
        ttsAudio.pause();
        ttsAudio = null;
    }

    fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
    })
    .then((r) => {
        if (!r.ok) throw new Error("TTS failed");
        return r.blob();
    })
    .then((blob) => {
        const url = URL.createObjectURL(blob);
        ttsAudio = new Audio(url);
        ttsAudio.play();
        ttsAudio.onended = () => {
            URL.revokeObjectURL(url);
            ttsAudio = null;
        };
    })
    .catch((err) => console.error("TTS error:", err));
}

function toggleTTS() {
    ttsEnabled = !ttsEnabled;
    const btn = document.getElementById("ttsToggle");
    if (btn) {
        btn.classList.toggle("muted", !ttsEnabled);
        btn.title = ttsEnabled ? "Mute Jarvis (Ctrl+M)" : "Unmute Jarvis (Ctrl+M)";
    }
}

// --- Device Control ---

function controlDevice(deviceId, command, args) {
    args = args || [];
    fetch(`/api/devices/${deviceId}/${command}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ args }),
    })
    .then((r) => r.json())
    .then((data) => {
        const statusEl = document.getElementById(deviceId + "-status");
        if (statusEl) {
            statusEl.textContent = command.toUpperCase() + " - " + data.status;
            statusEl.style.color = data.status === "success" ? "var(--success)" : "var(--danger)";
        }

        if (command === "dim") {
            document.getElementById("brightnessValue").textContent = args[0] + "%";
        }
    })
    .catch((err) => console.error("Device error:", err));
}

// --- Settings ---

function loadConfig() {
    fetch("/api/config")
        .then((r) => r.json())
        .then((cfg) => {
            document.getElementById("settingBackend").textContent = cfg.backend;
            const modelEl = document.getElementById("settingModel");
            if (modelEl) modelEl.textContent = cfg.model || "-";
            document.getElementById("settingVoice").textContent = cfg.tts_voice;
            document.getElementById("settingWakeWord").textContent = cfg.wake_word;
            document.getElementById("settingDevices").textContent = cfg.devices.join(", ") || "None";
        });
}

function clearHistory() {
    socket.emit("clear_history");
    chatMessages.innerHTML = `
        <div class="message jarvis">
            <div class="message-avatar">J</div>
            <div class="message-content">
                <p>History cleared, Sir. Fresh start.</p>
                <div class="message-time">${new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</div>
            </div>
        </div>
    `;
}

// Auto-focus input on load
chatInput.focus();
