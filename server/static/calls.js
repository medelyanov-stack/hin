// Голосовые сообщения и звонки. Звонок идёт напрямую между устройствами (WebRTC), сервер передаёт только служебные данные соединения.
const ICE = { iceServers: [{ urls: "stun:stun.l.google.com:19302" }, { urls: "stun:stun1.l.google.com:19302" }] };
let callUi = null, callPoll = 0, inCall = false;

function micOk() {
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder !== undefined) return true;
  toast("Микрофон доступен только на защищённом адресе (https). Подробности в инструкции, раздел «Звонки и голосовые».", "bad");
  return false;
}

// ---- голосовые сообщения

function voiceRecorder(peer, onSent) {
  let rec = null, chunks = [], t0 = 0, tick = 0, cancelled = false, stream = null;
  const label = h("span", { class: "rec-time" }, "0:00");
  const bar = h("div", { class: "rec-bar", hidden: true }, h("i", { class: "rec-dot" }), label,
    h("button", { class: "ghost small", onclick: () => stop(true) }, "Отмена"), h("button", { class: "small", onclick: () => stop(false) }, "Отправить"));
  const btn = h("button", { class: "ghost round", "aria-label": "Записать голосовое сообщение", onclick: start }, icon("mic"));
  function stopTracks() { if (stream) stream.getTracks().forEach((x) => x.stop()); stream = null; }
  async function start() {
    if (rec || !micOk()) return;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { return toast("Нет доступа к микрофону. Разрешите его в настройках браузера.", "bad"); }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
    rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined); chunks = []; cancelled = false;
    rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    rec.onstop = async () => {
      clearInterval(tick); bar.hidden = true; btn.hidden = false; stopTracks();
      const dur = Math.max(1, Math.round((Date.now() - t0) / 1000)); const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" }); rec = null;
      if (cancelled || dur < 1 || !blob.size) return;
      const fd = new FormData(); fd.append("file", blob, "voice"); fd.append("dur", String(dur));
      try { const r = await api.call("POST", "/api/dm/" + encodeURIComponent(peer) + "/voice", fd); onSent(); }
      catch (e) { toast(e.message, "bad"); }
    };
    rec.start(); t0 = Date.now(); btn.hidden = true; bar.hidden = false;
    tick = setInterval(() => { const s = Math.round((Date.now() - t0) / 1000); label.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); if (s >= 60) stop(false); }, 500);
  }
  function stop(cancel) { cancelled = cancel; if (rec && rec.state !== "inactive") rec.stop(); }
  return { btn, bar, dispose() { cancelled = true; clearInterval(tick); if (rec && rec.state !== "inactive") rec.stop(); stopTracks(); } };
}

function voiceBubble(m) {
  let audio = null, loading = false;
  const bars = h("div", { class: "wave" }, Array.from({ length: 22 }, (_, i) => { const b = h("i"); b.style.height = (6 + ((i * 37 + (m.id || 3) * 11) % 17)) + "px"; return b; }));
  const play = h("button", { class: "round small", "aria-label": "Воспроизвести" }, icon("play"));
  const time = h("span", { class: "muted" }, (m.dur || 0) + " с");
  play.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (audio) { if (audio.paused) audio.play(); else audio.pause(); return; }
    if (loading) return; loading = true;
    try {
      const r = await fetch(m.voice, { headers: { Authorization: "Bearer " + api.token } });
      if (!r.ok) throw new Error("Запись недоступна");
      audio = new Audio(URL.createObjectURL(await r.blob()));
      audio.onplay = () => { put(play, icon("pause")); }; audio.onpause = () => { put(play, icon("play")); };
      audio.onended = () => { put(play, icon("play")); time.textContent = (m.dur || 0) + " с"; };
      audio.ontimeupdate = () => { time.textContent = Math.floor(audio.currentTime) + " / " + (m.dur || 0) + " с"; };
      audio.play();
    } catch (x) { toast(x.message, "bad"); } finally { loading = false; }
  });
  return h("div", { class: "voice" }, play, bars, time);
}

// ---- звонки

function callOverlay(name, avatarEmoji, status) {
  closeCallUi();
  const st = h("p", { class: "muted" }, status), tm = h("p", { class: "call-time" });
  const mute = h("button", { class: "ghost round big-btn", "aria-label": "Выключить микрофон" }, icon("mic"));
  const end = h("button", { class: "round big-btn end", "aria-label": "Завершить звонок" }, icon("phone"));
  const acc = h("button", { class: "round big-btn ok", "aria-label": "Принять", hidden: true }, icon("phone"));
  const el = h("div", { class: "callbox", role: "dialog", "aria-label": "Звонок" },
    h("div", { class: "call-card" }, avatar(name, "", avatarEmoji), h("h2", {}, name), st, tm, h("div", { class: "row center" }, mute, acc, end)));
  document.body.append(el);
  callUi = { el, st, tm, mute, end, acc, t0: 0, tick: 0 };
  return callUi;
}
function closeCallUi() { if (callUi) { clearInterval(callUi.tick); callUi.el.remove(); callUi = null; } }

class Call {
  constructor(id) { this.id = id; this.pc = new RTCPeerConnection(ICE); this.lastIce = 0; this.queue = []; this.sendQ = []; this.done = false; this.remoteSet = false; }
  async media() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    this.stream.getTracks().forEach((t) => this.pc.addTrack(t, this.stream));
    this.audio = h("audio", { autoplay: "", playsinline: "" }); document.body.append(this.audio);
    this.pc.ontrack = (e) => { this.audio.srcObject = e.streams[0]; this.audio.play().catch(() => {}); };
    this.pc.onicecandidate = (e) => { if (e.candidate) this.sendIce(JSON.stringify(e.candidate)); };
    this.pc.onconnectionstatechange = () => {
      const s = this.pc.connectionState;
      if (s === "connected") this.connected();
      if (s === "failed") { toast("Не удалось соединиться. Возможно, сеть блокирует прямое соединение.", "bad"); this.hangup(); }
    };
    callUi.mute.onclick = () => { const on = this.stream.getAudioTracks()[0].enabled = !this.stream.getAudioTracks()[0].enabled; put(callUi.mute, icon(on ? "mic" : "mute")); };
    callUi.end.onclick = () => this.hangup();
  }
  async sendIce(c) { if (!this.id) { this.sendQ.push(c); return; } try { await api.post("/api/call/" + this.id + "/ice", { cand: c }); } catch (e) {} }
  async flush() { for (const c of this.sendQ.splice(0)) await this.sendIce(c); }
  connected() {
    if (!callUi || callUi.t0) return;
    callUi.t0 = Date.now(); callUi.st.textContent = "Разговор";
    callUi.tick = setInterval(() => { const s = Math.round((Date.now() - callUi.t0) / 1000); callUi.tm.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); }, 500);
  }
  async addIce(list) {
    for (const x of list) { this.lastIce = Math.max(this.lastIce, x.id); this.queue.push(x.cand); }
    if (!this.remoteSet) return;
    for (const c of this.queue.splice(0)) { try { await this.pc.addIceCandidate(JSON.parse(c)); } catch (e) {} }
  }
  watch(isCaller) {
    this.timer = setInterval(async () => {
      if (this.done) return;
      let d; try { d = await api.get("/api/call/" + this.id + "?after=" + this.lastIce); } catch (e) { return; }
      if (isCaller && d.answer && !this.remoteSet) {
        await this.pc.setRemoteDescription(JSON.parse(d.answer)); this.remoteSet = true;
      }
      await this.addIce(d.ice);
      if (["ended", "declined", "missed"].includes(d.state)) {
        const msg = { declined: "Звонок отклонён", missed: "Нет ответа" }[d.state];
        this.finish(msg);
      }
    }, 1000);
  }
  finish(msg) {
    if (this.done) return; this.done = true; inCall = false; clearInterval(this.timer);
    try { this.pc.close(); } catch (e) {}
    if (this.stream) this.stream.getTracks().forEach((t) => t.stop());
    if (this.audio) this.audio.remove();
    closeCallUi(); if (msg) toast(msg);
  }
  async hangup() { const id = this.id; this.finish(); if (id) { try { await api.post("/api/call/" + id + "/end"); } catch (e) {} } }
}

async function startCall(peer, avatarEmoji) {
  if (inCall) return toast("Вы уже в звонке");
  if (!micOk()) return;
  inCall = true;
  const ui = callOverlay(peer, avatarEmoji, "Вызываем...");
  const c = new Call(0);
  try {
    await c.media();
    const offer = await c.pc.createOffer(); await c.pc.setLocalDescription(offer);
    const r = await api.post("/api/call/" + encodeURIComponent(peer) + "/start", { offer: JSON.stringify(c.pc.localDescription) });
    c.id = r.id; await c.flush(); c.watch(true);
    ui.st.textContent = "Звонок...";
  } catch (e) { c.finish(); toast(e.message || "Не удалось начать звонок", "bad"); }
}

async function acceptCall(inc) {
  inCall = true;
  const ui = callOverlay(inc.from, inc.avatar, "Соединяем...");
  const c = new Call(inc.id);
  try {
    await c.media();
    await c.pc.setRemoteDescription(JSON.parse(inc.offer)); c.remoteSet = true;
    const ans = await c.pc.createAnswer(); await c.pc.setLocalDescription(ans);
    await api.post("/api/call/" + inc.id + "/answer", { answer: JSON.stringify(c.pc.localDescription) });
    c.watch(false);
  } catch (e) { c.finish(); toast(e.message || "Не удалось принять звонок", "bad"); }
}

let ringing = 0;
async function checkIncoming() {
  if (!me || inCall || ringing) return;
  let d; try { d = await api.get("/api/call/incoming"); } catch (e) { return; }
  const inc = d.call; if (!inc) return;
  ringing = inc.id;
  const ui = callOverlay(inc.from, inc.avatar, "Входящий звонок");
  ui.acc.hidden = false; ui.mute.hidden = true;
  const gone = setInterval(async () => { try { const s = await api.get("/api/call/" + inc.id); if (s.state !== "ringing") { clear(); } } catch (e) { clear(); } }, 2000);
  const clear = () => { clearInterval(gone); ringing = 0; closeCallUi(); };
  ui.end.onclick = async () => { clear(); try { await api.post("/api/call/" + inc.id + "/end"); } catch (e) {} };
  ui.acc.onclick = () => { clearInterval(gone); ringing = 0; if (!micOk()) { ui.end.onclick(); return; } acceptCall(inc); };
}
setInterval(checkIncoming, 3000);
