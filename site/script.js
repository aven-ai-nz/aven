// ---------- Config ----------
// After deploying the Supabase function, paste its URL here. No secrets belong in this file.
// Looks like: https://YOUR-PROJECT-REF.supabase.co/functions/v1/chat
const FUNCTION_URL = "https://YOUR-PROJECT-REF.supabase.co/functions/v1/chat";

// ---------- Elements ----------
const messagesEl = document.getElementById("messages");
const form = document.getElementById("chatForm");
const input = document.getElementById("input");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearBtn");
const statusDot = document.getElementById("statusDot");

// ---------- State ----------
const HISTORY = "chatty.history.v2";
let history = []; // [{role: "user"|"assistant", content: "..."}]
let busy = false;
const configured = !FUNCTION_URL.includes("YOUR-PROJECT-REF");
statusDot.classList.toggle("online", configured);

function loadHistory() {
  try { history = JSON.parse(localStorage.getItem(HISTORY) || "[]"); } catch (_) { history = []; }
}
function saveHistory() {
  try { localStorage.setItem(HISTORY, JSON.stringify(history.slice(-40))); } catch (_) {}
}

// ---------- UI helpers ----------
function addMessage(role, text, extraClass = "") {
  const div = document.createElement("div");
  div.className = `msg ${role} ${extraClass}`.trim();
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}
function showTyping() {
  const div = document.createElement("div");
  div.className = "msg bot";
  div.innerHTML = '<span class="typing"><span></span><span></span><span></span></span>';
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}
function setBusy(v) { busy = v; sendBtn.disabled = v; }
function autoGrow() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 140) + "px";
}

// ---------- Offline fallback (used only until FUNCTION_URL is set) ----------
function localReply() {
  return "I'm not connected to the AI yet. The site owner needs to set FUNCTION_URL in script.js.";
}

// ---------- AI call ----------
async function aiReply() {
  const res = await fetch(FUNCTION_URL, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ messages: history }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error || `Request failed (${res.status})`);
  if (!data?.reply) throw new Error("Empty response from server");
  return data.reply;
}

// ---------- Send flow ----------
async function handleSend(text) {
  addMessage("user", text);
  history.push({ role: "user", content: text });
  setBusy(true);
  const typing = showTyping();

  try {
    const reply = configured ? await aiReply() : localReply();
    typing.remove();
    addMessage("bot", reply);
    history.push({ role: "assistant", content: reply });
  } catch (err) {
    typing.remove();
    history.pop(); // keep history valid after a failed turn
    addMessage("bot", "⚠ " + err.message, "error");
  } finally {
    saveHistory();
    setBusy(false);
    input.focus();
  }
}

// ---------- Events ----------
form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || busy) return;
  input.value = "";
  autoGrow();
  handleSend(text);
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});
input.addEventListener("input", autoGrow);

clearBtn.addEventListener("click", () => {
  history = [];
  saveHistory();
  messagesEl.innerHTML = "";
  greet();
});

// ---------- Init ----------
function greet() {
  addMessage("bot", "Hi, I'm Aven,");
}

loadHistory();
if (history.length) {
  history.forEach((m) => addMessage(m.role === "user" ? "user" : "bot", m.content));
} else {
  greet();
}
input.focus();
