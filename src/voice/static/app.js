// Voice web/phone UI: microphone -> WebSocket -> Dutch <-> Farsi, shown as a chat and spoken aloud.

const $ = (id) => document.getElementById(id);
const els = {
  transcript: $("transcript"), empty: $("empty"), mic: $("btn-mic"), micLabel: $("mic-label"),
  meter: $("meter-bar"), pillStt: $("pill-stt"), pillLlm: $("pill-llm"), dot: $("dot"), toast: $("toast"),
  textForm: $("text-form"), textIn: $("text-in"), dialog: $("settings"), more: $("more"),
  source: $("set-source"), model: $("set-model"), style: $("set-style"), pause: $("set-pause"),
  showPartial: $("set-showpartial"), micSel: $("set-mic"), info: $("set-info"),
  sayNl: $("btn-say-nl"), sayFa: $("btn-say-fa"),
};
const NAMES = { nl: "NL", fa: "FA" };

// ---- settings (kept in this browser) ---------------------------------------
const store = {
  get(k, d) { try { const v = localStorage.getItem("voice." + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("voice." + k, JSON.stringify(v)); } catch { /* private mode */ } },
};
const prefs = {
  model: store.get("model", ""), style: store.get("style", ""), pause: store.get("pause", ""),
  source: store.get("source", ""), showPartial: store.get("showPartial", true), mic: store.get("mic", ""),
  big: store.get("big", false),
  say: store.get("say", { nl: true, fa: false }), // speak translations into this language aloud
};
let server = { voices: [], model: "", stt: {}, ca: false };

// ---- WebSocket ---------------------------------------------------------------
let ws = null;
let wsReady = false;
let retry = 500;

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { wsReady = true; retry = 500; sendConfig(); setDot("ok"); };
  ws.onclose = () => {
    wsReady = false;
    setPill(els.pillStt, "offline", "bad");
    setDot("bad");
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
    source: prefs.source || undefined,
    silence_ms: prefs.pause ? Number(prefs.pause) : undefined,
    // the server speaks the languages it has a voice for; the browser does the rest
    speak: ["nl", "fa"].filter((l) => prefs.say[l] && server.voices.includes(l)),
  });
}

// ---- conversation --------------------------------------------------------------
const turns = new Map();

function turn(id, lang) {
  let t = turns.get(id);
  if (t) {
    if (lang && lang !== t.lang) setTurnLang(t, lang);
    return t;
  }
  els.empty.hidden = true;
  const el = document.createElement("article");
  el.className = "turn";
  el.innerHTML = `<div class="src partial" dir="auto"></div><div class="tr" dir="auto"></div>
    <div class="meta"><span class="time"></span><span class="tools"></span></div>`;
  els.transcript.appendChild(el);
  t = { el, src: el.querySelector(".src"), tr: el.querySelector(".tr"), meta: el.querySelector(".time"),
        tools: el.querySelector(".tools"), lang: null, srcText: "", trText: "", wav: null, at: new Date() };
  turns.set(id, t);
  setTurnLang(t, lang || "nl");
  return t;
}

function setTurnLang(t, lang) {
  t.lang = lang;
  const target = lang === "nl" ? "fa" : "nl";
  t.el.classList.toggle("from-nl", lang === "nl");
  t.el.classList.toggle("from-fa", lang === "fa");
  t.src.lang = lang;
  t.tr.lang = target;
}

function scrollDown() {
  const main = els.transcript.parentElement;
  if (main.scrollHeight - main.scrollTop - main.clientHeight < 260) main.scrollTop = main.scrollHeight;
}

function handle(m) {
  switch (m.type) {
    case "hello":
      server = { ...server, voices: m.voices || [], model: m.model, stt: m.stt };
      sendConfig();
      refreshStatus();
      break;
    case "level": {
      els.meter.style.width = `${Math.min(100, Math.sqrt(m.rms) * 260)}%`;
      els.meter.classList.toggle("speaking", m.speaking);
      break;
    }
    case "partial": {
      if (!prefs.showPartial) break;
      const t = turn(m.id, m.lang);
      t.src.textContent = m.text;
      scrollDown();
      break;
    }
    case "final": {
      const t = turn(m.id, m.lang);
      t.srcText = m.text;
      t.src.textContent = m.text;
      t.src.classList.remove("partial");
      t.tr.classList.add("pending");
      scrollDown();
      break;
    }
    case "tr_delta": {
      const t = turn(m.id);
      t.trText += m.text;
      t.tr.textContent = t.trText;
      scrollDown();
      break;
    }
    case "tr_done": {
      const t = turn(m.id);
      t.trText = m.text;
      t.tr.textContent = m.text;
      t.tr.classList.remove("pending");
      t.meta.textContent = `${NAMES[t.lang]} → ${NAMES[m.lang]} · ${t.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · ${(m.ms / 1000).toFixed(1)} s`;
      addTools(t, m.id);
      // Languages without a server voice are spoken by the browser, if it has a voice for them.
      if (prefs.say[m.lang] && !server.voices.includes(m.lang)) say({ id: m.id, lang: m.lang, text: m.text });
      break;
    }
    case "tts": {
      const t = turns.get(m.id);
      if (t) t.wav = m.wav;
      if (prefs.say[m.lang]) say({ id: m.id, lang: m.lang, wav: m.wav });
      break;
    }
    case "discard": {
      const t = turns.get(m.id);
      if (t && !t.srcText) { t.el.remove(); turns.delete(m.id); }
      if (turns.size === 0) els.empty.hidden = false;
      break;
    }
    case "error": {
      if (m.id != null) {
        const t = turn(m.id);
        t.el.classList.add("error");
        t.tr.classList.remove("pending");
        t.tr.textContent = m.message;
      } else toast(m.message);
      break;
    }
  }
}

function addTools(t, id) {
  t.tools.innerHTML = "";
  const copy = document.createElement("button");
  copy.textContent = "copy";
  copy.onclick = () => navigator.clipboard.writeText(t.trText).then(() => toast("Copied"));
  t.tools.append(copy);
  const target = t.lang === "nl" ? "fa" : "nl";
  if (server.voices.includes(target) || browserVoice(target)) {
    const b = document.createElement("button");
    b.textContent = "speak";
    b.onclick = () => say({ id, lang: target, wav: t.wav, text: t.trText });
    t.tools.append(b);
  }
}

// ---- speaking aloud (half-duplex: the mic is ignored while the phone talks) ------------
let audioCtx = null;
const speech = { queue: [], busy: false };
let micMuted = false;

function ensureAudio() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === "suspended") audioCtx.resume();
  // iOS only lets a page speak after a tap: say nothing once, now, inside the tap.
  if (window.speechSynthesis && !ensureAudio.unlocked) {
    try { speechSynthesis.speak(new SpeechSynthesisUtterance("")); } catch { /* ignore */ }
    ensureAudio.unlocked = true;
  }
  return audioCtx;
}

function say(item) {
  speech.queue.push(item);
  nextSpeech();
}

function nextSpeech() {
  if (speech.busy || speech.queue.length === 0) return;
  const item = speech.queue.shift();
  speech.busy = true;
  micMuted = true;
  send({ type: "drop" });
  els.mic.classList.add("talking");
  turns.get(item.id)?.el.classList.add("speaking");
  const done = () => {
    turns.get(item.id)?.el.classList.remove("speaking");
    // a little tail, so the end of the phone's own voice and the room echo are not picked up
    setTimeout(() => {
      speech.busy = false;
      micMuted = false;
      els.mic.classList.remove("talking");
      nextSpeech();
    }, 400);
  };
  (item.wav ? playWav(item.wav) : speakBrowser(item.lang, item.text)).then(done, done);
}

async function playWav(b64) {
  const ctx = ensureAudio();
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const buf = await ctx.decodeAudioData(bytes.buffer);
  return new Promise((resolve) => {
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    src.onended = resolve;
    src.start();
  });
}

function browserVoice(lang) {
  const voices = window.speechSynthesis?.getVoices() || [];
  return voices.find((v) => v.lang.toLowerCase().replace("_", "-").startsWith(lang + "-"))
      || voices.find((v) => v.lang.toLowerCase().startsWith(lang));
}

function speakBrowser(lang, text) {
  return new Promise((resolve) => {
    const v = browserVoice(lang);
    if (!v || !text) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = v; u.lang = v.lang; u.rate = 1.0;
    u.onend = resolve; u.onerror = resolve;
    speechSynthesis.speak(u);
    setTimeout(resolve, 2000 + text.length * 150); // never stay muted if onend never comes
  });
}

// ---- microphone ------------------------------------------------------------------
let stream = null;
let node = null;
let recording = false;
let wakeLock = null;

async function startMic() {
  if (!navigator.mediaDevices?.getUserMedia) {
    toast("The microphone needs https:// - see Settings › install the certificate");
    return;
  }
  // iOS: record and play at the same time, through the loudspeaker
  try { if (navigator.audioSession) navigator.audioSession.type = "play-and-record"; } catch { /* ignore */ }
  const ctx = ensureAudio();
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
  if (!startMic.loaded) { await ctx.audioWorklet.addModule("/static/worklet.js"); startMic.loaded = true; }
  const src = ctx.createMediaStreamSource(stream);
  node = new AudioWorkletNode(ctx, "pcm-sender");
  node.port.onmessage = (ev) => { if (wsReady && recording && !micMuted) ws.send(ev.data); };
  src.connect(node);
  recording = true;
  els.mic.setAttribute("aria-pressed", "true");
  els.micLabel.textContent = "Stop";
  keepAwake();
  listMics();
}

function stopMic() {
  recording = false;
  send({ type: "flush" });
  node?.disconnect();
  stream?.getTracks().forEach((t) => t.stop());
  stream = node = null;
  els.mic.setAttribute("aria-pressed", "false");
  els.micLabel.textContent = "Start";
  els.meter.style.width = "0";
  wakeLock?.release().catch(() => {});
  wakeLock = null;
}

async function keepAwake() {
  // Keep the screen on during a conversation (otherwise the phone locks and the mic stops).
  try { wakeLock = await navigator.wakeLock?.request("screen"); } catch { /* not supported */ }
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && recording) keepAwake();
});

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
function setDot(cls, title) { els.dot.className = `dot ${cls || ""}`; if (title) els.dot.title = title; }

async function refreshStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    server.voices = s.voices || [];
    server.model = s.model;
    server.ca = s.ca;
    let problem = "";
    if (s.stt.ready) setPill(els.pillStt, `${s.stt.backend} · ${s.stt.model.split("/").pop()}`, "ok");
    else if (s.stt.error) { setPill(els.pillStt, "STT error", "bad"); problem = s.stt.error; }
    else { setPill(els.pillStt, "STT loading…", ""); problem = "Speech recognition is loading"; }
    els.pillStt.title = s.stt.error || "Speech recognition";

    const model = prefs.model || s.model;
    const host = s.ollama.find((h) => h.up && h.models.some((m) => m === model || m === `${model}:latest`));
    if (host) setPill(els.pillLlm, `${model} @ ${new URL(host.host).hostname}`, "ok");
    else if (s.ollama.some((h) => h.up)) { setPill(els.pillLlm, `${model} not pulled`, "bad"); problem ||= `${model} is not on the Ollama server`; }
    else { setPill(els.pillLlm, "Ollama offline", "bad"); problem ||= "Ollama is offline"; }
    setDot(problem ? (s.stt.error || !host ? "bad" : "") : "ok", problem || "Ready");

    const all = [...new Set(s.ollama.flatMap((h) => h.models))].filter((m) => !/embed/i.test(m)).sort();
    els.model.innerHTML = all.map((m) => `<option>${escapeHtml(m)}</option>`).join("");
    els.model.value = model;
    els.style.value = prefs.style || s.style;
    els.source.value = prefs.source || s.source || "auto";
    els.pause.value = String(prefs.pause || s.silence_ms);
    if (!els.pause.value) els.pause.value = "650";
    const sayWith = (l) => (server.voices.includes(l) ? "Piper" : browserVoice(l) ? "phone voice" : "no voice");
    els.info.textContent = `voice ${s.version} · Ollama: ${s.ollama.map((h) => `${h.host} ${h.up ? "up" : "down"}`).join(", ")}` +
      ` · Dutch speech: ${sayWith("nl")} · Farsi speech: ${sayWith("fa")}`;
    showInstall();
  } catch {
    setPill(els.pillLlm, "server offline", "bad");
    setDot("bad", "Server offline");
  }
}

// ---- install as app -------------------------------------------------------------
let installEvent = null;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvent = e; showInstall(); });
const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone;
function showInstall() {
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const btn = $("btn-install");
  btn.hidden = !installEvent || standalone();
  $("install-ios").hidden = !ios || standalone();
  $("install-ca").hidden = !server.ca;
  $("install").hidden = btn.hidden && $("install-ios").hidden && $("install-ca").hidden;
}
$("btn-install").onclick = async () => {
  if (!installEvent) return;
  installEvent.prompt();
  await installEvent.userChoice;
  installEvent = null;
  showInstall();
};
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

// ---- UI wiring -------------------------------------------------------------------
els.mic.onclick = () => (recording ? stopMic() : startMic());
els.textForm.onsubmit = (e) => {
  e.preventDefault();
  ensureAudio();
  const text = els.textIn.value.trim();
  if (text) { send({ type: "text", text }); els.textIn.value = ""; }
};

function renderSay() {
  els.sayNl.setAttribute("aria-pressed", String(!!prefs.say.nl));
  els.sayFa.setAttribute("aria-pressed", String(!!prefs.say.fa));
}
for (const [lang, btn] of [["nl", els.sayNl], ["fa", els.sayFa]]) {
  btn.onclick = () => {
    ensureAudio();
    prefs.say = { ...prefs.say, [lang]: !prefs.say[lang] };
    store.set("say", prefs.say);
    renderSay();
    sendConfig();
    if (prefs.say[lang] && !server.voices.includes(lang) && !browserVoice(lang)) {
      toast(`This phone has no ${lang === "nl" ? "Dutch" : "Farsi"} voice - see Settings`);
    }
  };
}
renderSay();

$("btn-settings").onclick = () => { refreshStatus(); listMics(); els.dialog.showModal(); };
els.dialog.addEventListener("close", () => {
  prefs.model = els.model.value; prefs.style = els.style.value; prefs.pause = els.pause.value;
  prefs.source = els.source.value; prefs.showPartial = els.showPartial.checked;
  const micChanged = prefs.mic !== els.micSel.value;
  prefs.mic = els.micSel.value;
  for (const k of ["model", "style", "pause", "source", "showPartial", "mic"]) store.set(k, prefs[k]);
  sendConfig();
  refreshStatus();
  if (micChanged && recording) { stopMic(); startMic(); }
});
els.showPartial.checked = prefs.showPartial;

function toggleBig() {
  prefs.big = !prefs.big;
  store.set("big", prefs.big);
  document.body.classList.toggle("big", prefs.big);
  const main = els.transcript.parentElement;
  requestAnimationFrame(() => { main.scrollTop = main.scrollHeight; });
}
document.body.classList.toggle("big", prefs.big);
$("btn-big").onclick = toggleBig;

function conversationText() {
  return [...turns.values()].filter((t) => t.srcText)
    .map((t) => `[${t.at.toLocaleTimeString()}] ${NAMES[t.lang]}: ${t.srcText}\n${" ".repeat(11)}${NAMES[t.lang === "nl" ? "fa" : "nl"]}: ${t.trText}`)
    .join("\n\n");
}
$("btn-more").onclick = () => els.more.showModal();
els.more.addEventListener("close", () => {
  const v = els.more.returnValue;
  if (v === "copy") navigator.clipboard.writeText(conversationText()).then(() => toast("Conversation copied"));
  if (v === "save") {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([conversationText()], { type: "text/plain;charset=utf-8" }));
    a.download = `voice-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.txt`;
    a.click();
  }
  if (v === "clear") {
    turns.forEach((t) => t.el.remove()); turns.clear(); els.empty.hidden = false; send({ type: "clear" });
  }
});

document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, select, textarea") || els.dialog.open || els.more.open) return;
  if (e.code === "Space") { e.preventDefault(); els.mic.click(); }
  if (e.key === "f" || e.key === "F") toggleBig();
});

let toastTimer;
function toast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove("show"), 3500);
}
function escapeHtml(s) { return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

window.speechSynthesis?.addEventListener?.("voiceschanged", refreshStatus);
connect();
refreshStatus();
setInterval(refreshStatus, 15000);
