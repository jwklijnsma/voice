// Voice web UI: microphone -> WebSocket -> live Dutch transcript + streamed Farsi translation.

const $ = (id) => document.getElementById(id);
const els = {
  transcript: $("transcript"), empty: $("empty"), mic: $("btn-mic"), micLabel: $("mic-label"),
  meter: $("meter-bar"), pillStt: $("pill-stt"), pillLlm: $("pill-llm"), toast: $("toast"),
  textForm: $("text-form"), textIn: $("text-in"), dialog: $("settings"),
  model: $("set-model"), style: $("set-style"), pause: $("set-pause"), speak: $("set-speak"),
  showPartial: $("set-showpartial"), micSel: $("set-mic"), info: $("set-info"),
};

// ---- settings (kept in this browser) ---------------------------------------
const store = {
  get(k, d) { try { const v = localStorage.getItem("voice." + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("voice." + k, JSON.stringify(v)); } catch { /* private mode */ } },
};
const prefs = {
  model: store.get("model", ""), style: store.get("style", ""), pause: store.get("pause", ""),
  speak: store.get("speak", false), showPartial: store.get("showPartial", true), mic: store.get("mic", ""),
  big: store.get("big", false),
};
let server = { tts: false, model: "", stt: {} };

// ---- WebSocket ---------------------------------------------------------------
let ws = null;
let wsReady = false;
let retry = 500;

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { wsReady = true; retry = 500; sendConfig(); };
  ws.onclose = () => {
    wsReady = false;
    setPill(els.pillStt, "offline", "bad");
    setTimeout(connect, retry);
    retry = Math.min(retry * 2, 8000);
  };
  ws.onmessage = (ev) => handle(JSON.parse(ev.data));
}

function send(obj) { if (wsReady) ws.send(JSON.stringify(obj)); }

function sendConfig() {
  send({
    type: "config",
    model: prefs.model || undefined,
    style: prefs.style || undefined,
    silence_ms: prefs.pause ? Number(prefs.pause) : undefined,
    speak: prefs.speak && server.tts,
  });
}

// ---- conversation --------------------------------------------------------------
const turns = new Map();

function turn(id) {
  let t = turns.get(id);
  if (t) return t;
  els.empty.hidden = true;
  const el = document.createElement("article");
  el.className = "turn";
  el.innerHTML = `<div class="nl partial" lang="nl"></div><div class="fa-out" lang="fa" dir="rtl"></div>
    <div class="meta"><span class="time"></span><span class="tools"></span></div>`;
  els.transcript.appendChild(el);
  t = { el, nl: el.querySelector(".nl"), fa: el.querySelector(".fa-out"), meta: el.querySelector(".time"),
        tools: el.querySelector(".tools"), nlText: "", faText: "", wav: null, at: new Date() };
  turns.set(id, t);
  return t;
}

function scrollDown() {
  const main = els.transcript.parentElement;
  if (main.scrollHeight - main.scrollTop - main.clientHeight < 240) main.scrollTop = main.scrollHeight;
}

function handle(m) {
  switch (m.type) {
    case "hello":
      server = { ...server, tts: m.tts, model: m.model, stt: m.stt };
      refreshStatus();
      break;
    case "level": {
      const pct = Math.min(100, Math.sqrt(m.rms) * 260);
      els.meter.style.width = `${pct}%`;
      els.meter.classList.toggle("speaking", m.speaking);
      break;
    }
    case "partial": {
      if (!prefs.showPartial) break;
      const t = turn(m.id);
      t.nl.textContent = m.nl;
      scrollDown();
      break;
    }
    case "final": {
      const t = turn(m.id);
      t.nlText = m.nl;
      t.nl.textContent = m.nl;
      t.nl.classList.remove("partial");
      t.fa.classList.add("pending");
      scrollDown();
      break;
    }
    case "fa_delta": {
      const t = turn(m.id);
      t.faText += m.text;
      t.fa.textContent = t.faText;
      scrollDown();
      break;
    }
    case "fa_done": {
      const t = turn(m.id);
      t.faText = m.fa;
      t.fa.textContent = m.fa;
      t.fa.classList.remove("pending");
      t.meta.textContent = `${t.at.toLocaleTimeString()} · ${m.model} · ${(m.ms / 1000).toFixed(1)} s`;
      addTools(t);
      if (prefs.speak && !server.tts) speakBrowser(m.fa);
      break;
    }
    case "tts": {
      const t = turn(m.id);
      t.wav = m.wav;
      if (prefs.speak) playWav(m.wav);
      break;
    }
    case "discard": {
      const t = turns.get(m.id);
      if (t && !t.nlText) { t.el.remove(); turns.delete(m.id); }
      if (turns.size === 0) els.empty.hidden = false;
      break;
    }
    case "error": {
      if (m.id != null) {
        const t = turn(m.id);
        t.el.classList.add("error");
        t.fa.classList.remove("pending");
        t.fa.textContent = m.message;
      } else toast(m.message);
      break;
    }
  }
}

function addTools(t) {
  t.tools.innerHTML = "";
  const copy = document.createElement("button");
  copy.textContent = "copy";
  copy.onclick = () => navigator.clipboard.writeText(t.faText).then(() => toast("Copied"));
  t.tools.append(copy);
  if (server.tts || hasBrowserFarsiVoice()) {
    const say = document.createElement("button");
    say.textContent = " · speak";
    say.onclick = () => (t.wav ? playWav(t.wav) : speakBrowser(t.faText));
    t.tools.append(say);
  }
}

// ---- speech output -----------------------------------------------------------------
let audioOut = null;
function playWav(b64) {
  if (audioOut) audioOut.pause();
  audioOut = new Audio(`data:audio/wav;base64,${b64}`);
  audioOut.play().catch(() => {});
}
function farsiVoice() {
  return (window.speechSynthesis?.getVoices() || []).find((v) => v.lang.toLowerCase().startsWith("fa"));
}
function hasBrowserFarsiVoice() { return !!farsiVoice(); }
function speakBrowser(text) {
  const v = farsiVoice();
  if (!v || !text) return;
  const u = new SpeechSynthesisUtterance(text);
  u.voice = v; u.lang = v.lang;
  speechSynthesis.speak(u);
}

// ---- microphone ------------------------------------------------------------------
let audioCtx = null;
let stream = null;
let node = null;
let recording = false;

async function startMic() {
  if (!navigator.mediaDevices?.getUserMedia) {
    toast("The microphone needs https:// or http://localhost");
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        deviceId: prefs.mic ? { exact: prefs.mic } : undefined,
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
      },
    });
  } catch (e) {
    toast(`Microphone: ${e.message}`);
    return;
  }
  audioCtx = new AudioContext();
  await audioCtx.audioWorklet.addModule("/static/worklet.js");
  const src = audioCtx.createMediaStreamSource(stream);
  node = new AudioWorkletNode(audioCtx, "pcm-sender");
  node.port.onmessage = (ev) => { if (wsReady && recording) ws.send(ev.data); };
  src.connect(node);
  recording = true;
  els.mic.setAttribute("aria-pressed", "true");
  els.micLabel.textContent = "Stop";
  listMics();
}

function stopMic() {
  recording = false;
  send({ type: "flush" });
  node?.disconnect();
  stream?.getTracks().forEach((t) => t.stop());
  audioCtx?.close();
  audioCtx = stream = node = null;
  els.mic.setAttribute("aria-pressed", "false");
  els.micLabel.textContent = "Start";
  els.meter.style.width = "0";
}

async function listMics() {
  try {
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput");
    els.micSel.innerHTML = `<option value="">Default</option>` +
      devs.map((d) => `<option value="${d.deviceId}">${escapeHtml(d.label || "Microphone")}</option>`).join("");
    els.micSel.value = prefs.mic;
  } catch { /* ignore */ }
}

// ---- status ----------------------------------------------------------------------
function setPill(el, text, cls) { el.textContent = text; el.className = `pill ${cls || ""}`; }

async function refreshStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    server.tts = s.tts;
    server.model = s.model;
    if (s.stt.ready) setPill(els.pillStt, `${s.stt.backend} · ${s.stt.model.split("/").pop()}`, "ok");
    else if (s.stt.error) setPill(els.pillStt, "STT error", "bad");
    else setPill(els.pillStt, "STT loading…", "");
    els.pillStt.title = s.stt.error || "Speech recognition";

    const model = prefs.model || s.model;
    const host = s.ollama.find((h) => h.up && h.models.some((m) => m === model || m === `${model}:latest`));
    if (host) setPill(els.pillLlm, `${model} @ ${new URL(host.host).hostname}`, "ok");
    else if (s.ollama.some((h) => h.up)) setPill(els.pillLlm, `${model} not pulled`, "bad");
    else setPill(els.pillLlm, "Ollama offline", "bad");

    const all = [...new Set(s.ollama.flatMap((h) => h.models))].filter((m) => !/embed/i.test(m)).sort();
    els.model.innerHTML = all.map((m) => `<option>${escapeHtml(m)}</option>`).join("");
    els.model.value = model;
    els.style.value = prefs.style || s.style;
    els.pause.value = String(prefs.pause || s.silence_ms);
    if (!els.pause.value) els.pause.value = "650";
    els.speak.disabled = !s.tts && !hasBrowserFarsiVoice();
    els.info.textContent = `voice ${s.version} · Ollama: ${s.ollama.map((h) => `${h.host} ${h.up ? "up" : "down"}`).join(", ")}` +
      (s.tts ? " · Piper speech on" : hasBrowserFarsiVoice() ? " · browser Farsi voice" : " · no Farsi voice installed");
  } catch {
    setPill(els.pillLlm, "server offline", "bad");
  }
}

// ---- UI wiring -------------------------------------------------------------------
els.mic.onclick = () => (recording ? stopMic() : startMic());
els.textForm.onsubmit = (e) => {
  e.preventDefault();
  const text = els.textIn.value.trim();
  if (text) { send({ type: "text", text }); els.textIn.value = ""; }
};
$("btn-settings").onclick = () => { refreshStatus(); listMics(); els.dialog.showModal(); };
els.dialog.addEventListener("close", () => {
  prefs.model = els.model.value; prefs.style = els.style.value; prefs.pause = els.pause.value;
  prefs.speak = els.speak.checked; prefs.showPartial = els.showPartial.checked;
  const micChanged = prefs.mic !== els.micSel.value;
  prefs.mic = els.micSel.value;
  for (const k of ["model", "style", "pause", "speak", "showPartial", "mic"]) store.set(k, prefs[k]);
  sendConfig();
  refreshStatus();
  if (micChanged && recording) { stopMic(); startMic(); }
});
els.speak.checked = prefs.speak;
els.showPartial.checked = prefs.showPartial;

function toggleBig() { prefs.big = !prefs.big; store.set("big", prefs.big); document.body.classList.toggle("big", prefs.big); }
document.body.classList.toggle("big", prefs.big);
$("btn-big").onclick = toggleBig;

function conversationText() {
  return [...turns.values()].filter((t) => t.nlText)
    .map((t) => `[${t.at.toLocaleTimeString()}]\nNL: ${t.nlText}\nFA: ${t.faText}`).join("\n\n");
}
$("btn-copy").onclick = () => navigator.clipboard.writeText(conversationText()).then(() => toast("Conversation copied"));
$("btn-save").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([conversationText()], { type: "text/plain;charset=utf-8" }));
  a.download = `voice-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.txt`;
  a.click();
};
$("btn-clear").onclick = () => {
  turns.forEach((t) => t.el.remove()); turns.clear(); els.empty.hidden = false; send({ type: "clear" });
};

document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, select, textarea") || els.dialog.open) return;
  if (e.code === "Space") { e.preventDefault(); els.mic.click(); }
  if (e.key === "f" || e.key === "F") toggleBig();
});

let toastTimer;
function toast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove("show"), 3000);
}
function escapeHtml(s) { return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

window.speechSynthesis?.addEventListener?.("voiceschanged", refreshStatus);
connect();
refreshStatus();
setInterval(refreshStatus, 15000);
