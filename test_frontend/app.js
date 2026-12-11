// Minimal test frontend for the DOG Python backend. No build step, no dependencies.
// Serve it on an origin the backend allows:  python -m http.server 4173   (then open http://localhost:4173)
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const S = { base: localStorage.dogBase || "http://localhost:8000", token: localStorage.dogToken || "", client: null, ws: null, alarms: [] };

// ---------- helpers ----------
// All times are shown on the 24-hour clock.
const fmtTime = (d) => new Date(d).toLocaleTimeString("en-GB", { hour12: false });
const fmtDateTime = (d) => new Date(d).toLocaleString("en-GB", { hour12: false });
// "8:30" -> "08:30"; empty stays empty; anything else is passed on so the backend can reject it.
const hhmm = (v) => { v = v.trim(); const m = v.match(/^(\d{1,2}):(\d{2})$/); return m ? m[1].padStart(2, "0") + ":" + m[2] : v; };
function say(text, ok = false) { const m = $("#msg"); m.textContent = text; m.className = ok ? "ok" : ""; }
function log(line) {
  const el = $("#log");
  el.textContent = `${fmtTime(Date.now())}  ${line}\n` + el.textContent.slice(0, 6000);
}
async function api(method, path, body, rawType) {  // rawType: send `body` as-is with this Content-Type
  const r = await fetch(S.base + "/api" + path, {
    method,
    headers: { ...(rawType ? { "Content-Type": rawType } : body !== undefined ? { "Content-Type": "application/json" } : {}),
               ...(S.token ? { Authorization: "Bearer " + S.token } : {}) },
    body: body === undefined ? undefined : rawType ? body : JSON.stringify(body),
  });
  let data = null;
  try { data = await r.json(); } catch { /* empty body */ }
  log(`${method} ${path} -> ${r.status}`);
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail : data?.detail ? JSON.stringify(data.detail) : "HTTP " + r.status);
  return data;
}
const run = (fn) => async (...a) => { try { say(""); await fn(...a); } catch (e) { say(e.message); } };
const wsBase = () => S.base.replace(/^http/, "ws");

// ---------- backend status ----------
async function refreshStatus() {
  try {
    const s = await (await fetch(S.base + "/api/status")).json();
    const v = s.services.vision, d = s.services.database, r = s.services.robot;
    const pill = (label, state, good = ["ok"]) => `<span class="pill ${good.includes(state) ? "ok" : "bad"}">${esc(label)}: ${esc(state)}</span>`;
    $("#pills").innerHTML = pill("api", "up") + pill("db", d.state) + pill("vision", v.state) + pill("robot", r.state, ["ok", "none"]);
    $("#status").textContent = JSON.stringify(s, null, 2);
  } catch {
    $("#pills").innerHTML = `<span class="pill bad">api: unreachable</span>`;
    $("#status").textContent = "Cannot reach " + S.base;
  }
}

// ---------- profile ----------
function renderWho() {
  $("#who").textContent = S.client ? `Logged in as ${S.client.name} (id ${S.client.id})` : "Not logged in";
  document.querySelectorAll("[data-auth]").forEach((el) => el.classList.toggle("off", !S.client));
}
async function afterLogin() {
  renderWho();
  connectClientWs();
  await Promise.all([loadExercises(), loadSchedules(), loadLogs()]);
}
async function restore() {
  if (!S.token) return renderWho();
  try { S.client = await api("GET", "/me"); await afterLogin(); }
  catch { S.token = ""; delete localStorage.dogToken; renderWho(); }
}
$("#create").onclick = run(async () => {
  const c = await api("POST", "/clients", { name: $("#name").value });
  say(`Created ${c.name}`, true);
});
$("#login").onclick = run(async () => {
  const r = await api("POST", "/auth/login", { name: $("#name").value });
  S.token = r.token; localStorage.dogToken = r.token; S.client = r.client;
  await afterLogin();
});
$("#logout").onclick = run(async () => {
  try { await api("POST", "/auth/logout"); } finally {
    S.token = ""; S.client = null; delete localStorage.dogToken;
    if (S.ws) S.ws.close();
    renderWho();
    for (const id of ["ex-list", "md-list", "logs"]) $("#" + id).innerHTML = "";
  }
});

// ---------- exercises ----------
async function loadExercises() {
  const list = await api("GET", "/exercises");
  $("#ex-list").innerHTML = list.map((e) =>
    `<li><span><b>${esc(e.name)}</b> &times;${e.repetitions} ${esc(e.time_of_day || "")}<br><small>${esc(e.instructions)}</small></span>
     <button class="grey small" data-edit="${e.id}" data-reps="${e.repetitions}">Edit reps</button>
     <button class="red small" data-del="${e.id}">Delete</button></li>`).join("") || `<li class="muted">none</li>`;
}
$("#ex-add").onclick = run(async () => {
  await api("POST", "/exercises", { name: $("#ex-name").value, instructions: $("#ex-text").value,
    repetitions: Number($("#ex-reps").value), time_of_day: hhmm($("#ex-time").value) || null });
  await loadExercises();
});
$("#ex-list").onclick = run(async (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  if (b.dataset.del) await api("DELETE", "/exercises/" + b.dataset.del);
  if (b.dataset.edit) {
    const n = prompt("Repetitions", b.dataset.reps); if (n === null) return;
    await api("PATCH", "/exercises/" + b.dataset.edit, { repetitions: Number(n) });
  }
  await loadExercises();
});

// ---------- medication schedules ----------
async function loadSchedules() {
  const list = await api("GET", "/medication-schedules");
  $("#md-list").innerHTML = list.map((m) =>
    `<li><span><b>${esc(m.time_of_day)}</b> ${esc(m.medication_name)} <small>${esc(m.dosage)}</small> ${m.active ? "" : "<small>(inactive)</small>"}</span>
     <button class="grey small" data-toggle="${m.id}" data-active="${m.active}">${m.active ? "Pause" : "Resume"}</button>
     <button class="red small" data-del="${m.id}">Delete</button></li>`).join("") || `<li class="muted">none</li>`;
}
const addMed = (time) => run(async () => {
  await api("POST", "/medication-schedules", { medication_name: $("#md-name").value, dosage: $("#md-dose").value, time_of_day: time() });
  await loadSchedules();
});
$("#md-add").onclick = addMed(() => hhmm($("#md-time").value));
$("#md-soon").onclick = addMed(() => {
  const d = new Date(Date.now() + 60000);
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
});
$("#md-list").onclick = run(async (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  if (b.dataset.del) await api("DELETE", "/medication-schedules/" + b.dataset.del);
  if (b.dataset.toggle) await api("PATCH", "/medication-schedules/" + b.dataset.toggle, { active: b.dataset.active !== "true" });
  await loadSchedules();
});

// ---------- dose log ----------
async function loadLogs() {
  const logs = await api("GET", "/medication-logs?limit=30");
  const btn = (l, st, label) => `<button class="grey small" data-log="${l.id}" data-st="${st}">${label}</button>`;
  $("#logs").innerHTML = `<tr><th>Due</th><th>Medication</th><th>Status</th><th>Answered</th><th>Answer via REST</th></tr>` +
    logs.map((l) => `<tr><td>${esc(fmtDateTime(l.due_at))}</td><td>${esc(l.medication_name)} <small>${esc(l.dosage)}</small></td>
      <td class="st-${l.status}">${l.status}</td><td>${l.responded_at ? esc(fmtTime(l.responded_at)) : ""}</td>
      <td>${l.status === "pending" || l.status === "missed" ? btn(l, "taken", "Taken") + " " + btn(l, "not_taken", "Not taken") : ""}</td></tr>`).join("");
}
$("#logs-refresh").onclick = run(loadLogs);
$("#logs").onclick = run(async (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  await api("POST", `/medication-logs/${b.dataset.log}/respond`, { status: b.dataset.st });
  await loadLogs();
});

// ---------- events ----------
async function loadEvents() {
  const type = $("#ev-type").value;
  const ev = await api("GET", "/events?limit=20" + (type ? "&type=" + type : ""));
  $("#events").innerHTML = `<tr><th>#</th><th>Time</th><th>Source</th><th>Type</th><th>Payload</th></tr>` +
    ev.map((e) => `<tr><td>${e.id}</td><td>${esc(fmtTime(e.ts))}</td><td>${esc(e.source)}</td><td>${esc(e.type)}</td><td>${esc(JSON.stringify(e.payload))}</td></tr>`).join("");
}
$("#ev-refresh").onclick = run(loadEvents);
$("#ev-type").onchange = run(loadEvents);

// ---------- client websocket + alarm ----------
function beep() {
  try {
    const c = new AudioContext(), o = c.createOscillator();
    o.connect(c.destination); o.frequency.value = 880; o.start(); o.stop(c.currentTime + 0.4);
  } catch { /* audio may be blocked until a click */ }
}
function connectClientWs() {
  if (S.ws) { S.ws.onclose = null; S.ws.close(); }
  if (!S.token) return;
  const ws = new WebSocket(`${wsBase()}/api/ws/client?token=${encodeURIComponent(S.token)}`);
  S.ws = ws;
  ws.onopen = () => log("client ws: open");
  ws.onclose = () => { log("client ws: closed"); if (S.ws === ws && S.token) setTimeout(connectClientWs, 2000); };
  ws.onmessage = (e) => {
    log("client ws <- " + e.data);
    const m = JSON.parse(e.data);
    if (m.type === "medication_alarm") { S.alarms.push(m.payload); showAlarm(); beep(); loadLogs().catch(() => {}); }
    if (m.type === "medication_missed") { S.alarms = S.alarms.filter((a) => a.log_id !== m.payload.log_id); showAlarm(); loadLogs().catch(() => {}); say(`Missed: ${m.payload.medication_name}`); }
    if (m.type === "medication_logged") loadLogs().catch(() => {});
    if (m.type === "error") say(m.message);
  };
}
function showAlarm() {
  const a = S.alarms[0];
  $("#alarm").hidden = !a;
  if (!a) return stopAlarmListening();
  $("#alarm-text").textContent = `${a.medication_name} ${a.dosage}`.trim();
  $("#alarm-more").textContent = S.alarms.length > 1 ? `+${S.alarms.length - 1} more waiting` : "";
  if (alarmFor !== a.log_id) startAlarmListening();   // new first alarm: listen for its answer
}
function answer(status) {
  const a = S.alarms.shift();
  if (a && S.ws && S.ws.readyState === 1) {
    const msg = { type: "medication_response", log_id: a.log_id, status };
    log("client ws -> " + JSON.stringify(msg));
    S.ws.send(JSON.stringify(msg));
  }
  showAlarm();
}
$("#taken").onclick = () => answer("taken");
$("#not-taken").onclick = () => answer("not_taken");

// ---------- transcript (everything said, by the user and by DOG) ----------
function addTranscript(who, text, src = "") {   // who: "you" | "dog" | "sys"
  const box = $("#transcript");
  const name = { you: "You", dog: "DOG", sys: "" }[who];
  const row = document.createElement("div");
  row.className = "tl " + who;
  row.innerHTML = `<span class="t">${fmtTime(Date.now())}</span>${name ? `<span class="who">${name}</span>` : " "}` +
    `${src ? `<span class="src">(${esc(src)})</span>` : ""}${esc(text)}`;
  box.appendChild(row);
  box.scrollTop = box.scrollHeight;
}
$("#tr-clear").onclick = () => { $("#transcript").innerHTML = ""; };

// Nova text to speech (voice Lotte, chosen by the backend). Resolves when the audio has finished playing.
async function speak(text, { signal, onPlay } = {}) {
  const r = await fetch(S.base + "/api/voice/speak", {
    method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token }, body: JSON.stringify({ text }) });
  log(`POST /voice/speak -> ${r.status}${r.headers.get("X-TTS-Cache") === "hit" ? " (cached)" : ""}`);
  if (!r.ok) { let d = ""; try { d = (await r.json()).detail; } catch { /* no body */ } throw new Error("Text to speech failed: " + (d || r.status)); }
  const url = URL.createObjectURL(await r.blob()), audio = new Audio(url);
  try {
    return await new Promise((res, rej) => {
      if (signal && signal.aborted) return res("interrupted");
      audio.onended = () => res("done");
      audio.onerror = () => rej(new Error("Audio playback failed"));
      if (signal) signal.addEventListener("abort", () => { audio.pause(); res("interrupted"); }, { once: true });
      audio.onplaying = () => onPlay && onPlay();
      audio.play().catch(rej);
    });
  } finally { URL.revokeObjectURL(url); }
}

// ---------- voice (microphone -> speech gate -> backend -> Nova) ----------
// Windows without speech are never sent. Tune these if the gate is too strict or too loose.
const VOICE = { windowMs: 5000, totalMs: 60000, frameMs: 20, rmsThreshold: 0.012, minSpeechMs: 120,
  bargeRms: 0.05, bargeMs: 200, bargeGraceMs: 400 };  // barge-in: louder than the gate (DOG's own echo), sustained, after a short grace
const lang = () => $("#v-lang").value;

async function getMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone not available (needs http://localhost or https)");
  try { return await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); }  // asks permission
  catch (e) { throw new Error(e.name === "NotAllowedError" ? "Microphone permission was denied" : "Microphone error: " + e.message); }
}
// The backend wants 16 kHz mono 16-bit WAV (what Reva sent to Nova): decode, resample, encode.
async function blobToSamples16k(blob) {
  const ctx = new AudioContext();
  try {
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    const off = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * 16000)), 16000);
    const src = off.createBufferSource(); src.buffer = decoded; src.connect(off.destination); src.start();
    return (await off.startRendering()).getChannelData(0);
  } finally { ctx.close(); }
}
function hasSpeech(samples) {  // enough 20 ms frames that are clearly louder than background noise
  const n = 16 * VOICE.frameMs;
  let loud = 0;
  for (let i = 0; i + n <= samples.length; i += n) {
    let sum = 0; for (let k = 0; k < n; k++) sum += samples[i + k] ** 2;
    if (Math.sqrt(sum / n) >= VOICE.rmsThreshold) loud++;
  }
  return loud * VOICE.frameMs >= VOICE.minSpeechMs;
}
function encodeWav(f32, rate) {
  const buf = new ArrayBuffer(44 + f32.length * 2), v = new DataView(buf);
  const str = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); v.setUint32(4, 36 + f32.length * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, f32.length * 2, true);
  f32.forEach((s, i) => { const x = Math.max(-1, Math.min(1, s)); v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true); });
  return new Blob([buf], { type: "audio/wav" });
}

// Keeps the mic open for `totalMs`, cutting it into back-to-back `windowMs` recordings (a new window starts
// before the old one stops, so no word falls in a gap). A window is only sent on when it contains speech.
// onUtterance(wav) returns true when the goal is reached: the listener then closes the mic.
// extendOnSpeech: every window with speech restarts the `totalMs` clock (voice test).
class Listener {
  constructor(opts) {
    Object.assign(this, { windowMs: VOICE.windowMs, totalMs: VOICE.totalMs, extendOnSpeech: false,
      onStatus() {}, onUtterance: async () => false }, opts);
    this.active = false; this.finishing = false; this.sending = false; this.queue = Promise.resolve(); this.current = null;
    this.mutes = [];  // periods in which DOG itself was speaking
  }
  async start() {
    this.stream = await getMic();
    this.active = true; this.deadline = Date.now() + this.totalMs;
    this.ticker = setInterval(() => this.report(), 500); this.report();
    this.loop();
  }
  report() { this.onStatus({ state: this.sending ? "sending" : "listening", left: Math.max(0, Math.ceil((this.deadline - Date.now()) / 1000)) }); }
  newRecorder() {
    const mr = new MediaRecorder(this.stream), chunks = [];
    mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const startedAt = Date.now();
    mr.onstop = () => { const endedAt = Date.now(); if (this.active || this.finishing) this.queue = this.queue.then(() => this.process(new Blob(chunks), startedAt, endedAt)); };
    mr.start();
    return mr;
  }
  async loop() {
    this.current = this.newRecorder(); this.windowEnd = Date.now() + this.windowMs;
    while (this.active) {
      await new Promise((res) => { this.wake = res; setTimeout(res, Math.max(0, Math.min(this.windowEnd, this.deadline) - Date.now())); });
      if (!this.active) return;
      if (Date.now() >= this.deadline) {          // time is up: process the last window, then close the mic
        this.finishing = true; this.current.stop();
        await this.queue;
        return this.end("timeout");
      }
      if (Date.now() < this.windowEnd) continue;  // the window was restarted meanwhile (barge-in)
      this.restartWindow();
    }
  }
  restartWindow() {                               // closes the running recording and opens a new one
    const next = this.newRecorder(); this.current.stop(); this.current = next; this.windowEnd = Date.now() + this.windowMs;
  }
  // Speak `text`. If the user starts talking over DOG (and `bargeIn()` allows it) playback stops at once and a new
  // recording starts, so the interruption is heard as the next utterance. Resolves "done" or "interrupted".
  async speakInterruptible(text, bargeIn = () => true) {
    const ctrl = new AbortController(), m = { from: Date.now(), to: Infinity };
    this.mutes = this.mutes.slice(-20).concat(m);
    let stopWatching = () => {}, result = "done";
    try {
      result = await speak(text, { signal: ctrl.signal, onPlay: () => { stopWatching = this.watchForVoice(bargeIn, () => ctrl.abort()); } });
    } finally {
      stopWatching();
      m.to = Date.now() + (result === "interrupted" ? 0 : 600);   // tail for the room echo, none after an interruption
    }
    if (result === "interrupted" && this.active) this.restartWindow();   // starts after the mute ended: nothing of DOG in it
    return result;
  }
  // Calls `onVoice` once the microphone hears sustained speech louder than DOG's own (echo-cancelled) sound.
  watchForVoice(enabled, onVoice) {
    if (!this.stream) return () => {};
    const ac = new AudioContext(), an = ac.createAnalyser(), buf = new Float32Array(an.fftSize = 1024);
    ac.createMediaStreamSource(this.stream).connect(an);
    const t0 = Date.now(); let loud = 0, last = t0;
    const timer = setInterval(() => {
      const now = Date.now(), dt = now - last; last = now;
      if (!enabled() || now - t0 < VOICE.bargeGraceMs) { loud = 0; return; }
      an.getFloatTimeDomainData(buf);
      let sum = 0; for (const v of buf) sum += v * v;
      loud = Math.sqrt(sum / buf.length) >= VOICE.bargeRms ? loud + dt : 0;
      if (loud >= VOICE.bargeMs) { clearInterval(timer); onVoice(); }
    }, VOICE.frameMs);
    return () => { clearInterval(timer); ac.close().catch(() => {}); };
  }
  extend() { this.deadline = Date.now() + this.totalMs; }
  async process(blob, startedAt, endedAt) {
    if (!this.active && !this.finishing) return;
    if (this.mutes.some((m) => m.from < endedAt && m.to > startedAt)) return;
    let samples;
    try { samples = await blobToSamples16k(blob); } catch { return; }
    if (!hasSpeech(samples)) return;               // silence: nothing is sent to Nova
    if (this.extendOnSpeech) this.deadline = Date.now() + this.totalMs;
    this.sending = true; this.report();
    try { if (await this.onUtterance(encodeWav(samples, 16000))) this.end("answered"); }
    catch (e) { say(e.message); }
    finally { this.sending = false; }
  }
  stop(reason = "stopped") { this.end(reason); }
  end(reason) {                                     // closes the microphone
    if (!this.active && !this.finishing && !this.stream) return;
    this.active = false; this.finishing = false;
    clearInterval(this.ticker);
    if (this.wake) this.wake();
    try { this.current && this.current.state !== "inactive" && this.current.stop(); } catch { /* already stopped */ }
    this.stream && this.stream.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.onStatus({ state: "ended", reason });
  }
}

// ---- alarm: listen for "taken" / "not taken" for one minute ----
let alarmL = null, alarmFor = null;
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
function stopAlarmListening() { if (alarmL) { alarmL.stop("cancelled"); alarmL = null; } alarmFor = null; $("#alarm-mic").textContent = ""; $("#alarm-voice-msg").textContent = ""; }
async function startAlarmListening() {
  stopAlarmListening();
  const a = S.alarms[0];
  if (!a || !$("#auto-listen").checked) return;
  alarmFor = a.log_id;
  const mine = () => alarmFor === a.log_id;
  const mic = (t) => { if (mine()) $("#alarm-mic").textContent = t; };
  const hint = (t) => { if (mine()) $("#alarm-voice-msg").textContent = t; };
  const ask = 'Say "ja" or "nee" (yes / no).';
  hint(ask);
  const L = alarmL = new Listener({
    onStatus: ({ state, left, reason }) => {
      if (state === "listening" || state === "sending") mic(`Mic open for: ${clock(left)}`);
      if (state === "ended") {
        mic("Mic closed");
        if (reason === "timeout") hint("No answer heard. Use the buttons.");
        if (alarmL === L) alarmL = null;
      }
    },
    onUtterance: async (wav) => {
      const r = await api("POST", `/voice/command?context=medication&log_id=${a.log_id}&lang=${lang()}`, wav, "audio/wav");
      if (r.text) addTranscript("you", r.text, `alarm: ${a.medication_name}`);
      if (r.applied || r.reason === "already_answered") {
        addTranscript("sys", `dose answered by voice: ${r.intent}`);
        alarmL = null; alarmFor = null;
        S.alarms = S.alarms.filter((x) => x.log_id !== a.log_id);
        showAlarm(); loadLogs().catch(() => {});
        say(`Heard "${r.text}" -> ${r.intent}`, true);
        return true;                                // answer found: close the mic
      }
      hint(r.text ? `Heard "${r.text}", not an answer. ${ask}` : ask);
      return false;                                 // keep listening
    },
  });
  try { await L.start(); } catch (e) { hint(e.message); mic("Mic closed"); alarmL = null; }
}

// ---- voice test: any command, answered by the assistant and spoken with Nova (Lotte) ----
let testL = null;
$("#voice-test").onclick = async () => {
  const btn = $("#voice-test");
  if (testL) return testL.stop("stopped");
  let fresh = true;                                // each mic session starts a new chat (short memory)
  const L = testL = new Listener({
    extendOnSpeech: true,
    onStatus: ({ state, left, reason }) => {
      if (state === "listening") btn.textContent = `Stop (mic open for: ${clock(left)})`;
      if (state === "sending") btn.textContent = "Stop (understanding...)";
      if (state === "ended") { btn.textContent = "Start voice test"; testL = null; addTranscript("sys", `microphone closed (${reason})`); }
    },
    onUtterance: async (wav) => {
      const r = await api("POST", `/voice/assistant?lang=${lang()}${fresh ? "&new_session=true" : ""}`, wav, "audio/wav");
      if (!r.text) return false;
      fresh = false;
      addTranscript("you", r.text, "voice test");
      addTranscript("dog", r.reply, "voice test");
      try {
        if (await L.speakInterruptible(r.reply, () => $("#barge-in").checked) === "interrupted") addTranscript("sys", "DOG interrupted");
      } catch (e) { say(e.message); addTranscript("sys", "speech failed: " + e.message); }
      L.extend();                                   // the minute starts again after DOG has spoken
      return false;                                 // stays open until stopped or a minute without speech
    },
  });
  try { say(""); addTranscript("sys", "microphone opened (voice test)"); await L.start(); }
  catch (e) { testL = null; btn.textContent = "Start voice test"; say(e.message); addTranscript("sys", e.message); }
};

async function voiceStatus() {
  let mic = "";
  try { mic = " | mic: " + (await navigator.permissions.query({ name: "microphone" })).state; } catch { /* not supported */ }
  try { const s = await (await fetch(S.base + "/api/voice/status")).json(); $("#voice-state").textContent = (s.configured ? "Nova key set" : "Nova key MISSING (DOG_NOVA_API_KEY)") + mic; }
  catch { $("#voice-state").textContent = "backend unreachable"; }
}

// ---------- vision simulator ----------
const V = { ws: null, seq: 0, hb: null, posture: "unknown", present: false };
const vsend = (type, payload) => {
  if (!V.ws || V.ws.readyState !== 1) return say("Vision simulator is not connected");
  const m = { v: 1, type, ts: Date.now(), seq: V.seq++, source: "vision", payload };
  if (type !== "heartbeat") log("vision -> " + JSON.stringify(m));  // heartbeats would flood the log
  V.ws.send(JSON.stringify(m));
};
$("#v-connect").onclick = () => {
  if (V.ws) V.ws.close();
  V.seq = 0;
  const ws = new WebSocket(`${wsBase()}/api/ws/services/vision`);
  V.ws = ws;
  ws.onopen = () => {
    $("#v-state").textContent = "connected";
    vsend("hello", { service: "vision", version: "sim", protocol: 1, camera: { device: "simulated", width: 640, height: 480 } });
    clearInterval(V.hb);
    V.hb = setInterval(() => vsend("heartbeat", { state: "ok", camera_state: "streaming", camera_fps: 25, inference_fps: 5, message: "" }), 1000);
  };
  ws.onmessage = (e) => { log("vision <- " + e.data); say("Backend rejected a message: " + e.data); };
  ws.onclose = (e) => { clearInterval(V.hb); $("#v-state").textContent = `disconnected (${e.code})`; };
};
$("#v-disconnect").onclick = () => V.ws && V.ws.close();
document.querySelectorAll(".v-send").forEach((b) => b.addEventListener("click", () => {
  const [kind, value] = b.dataset.ev.split(":");
  if (kind === "present") { V.present = value === "true"; if (!V.present) V.posture = "unknown"; vsend("person_present", { present: V.present }); }
  else if (kind === "posture") { vsend("posture_changed", { posture: value, previous: V.posture, confidence: 0.9, torso_angle: value === "lying" ? 80 : 5 }); V.posture = value; }
  else if (kind === "fault") vsend("fault", { code: "test_fault", message: "simulated fault" });
  else vsend("posture_changed", { posture: "flying", previous: "upright", confidence: 2 });  // invalid on purpose
  setTimeout(() => loadEvents().catch(() => {}), 300);
}));

// ---------- backend URL ----------
$("#base").value = S.base;
$("#save-base").onclick = () => { S.base = $("#base").value.replace(/\/+$/, ""); localStorage.dogBase = S.base; location.reload(); };
$("#log-clear").onclick = () => { $("#log").textContent = ""; };

// ---------- start ----------
refreshStatus(); setInterval(refreshStatus, 3000); voiceStatus();
renderWho(); restore(); loadEvents().catch(() => {});
