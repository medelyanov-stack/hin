// Чаты в стиле Telegram: слева список (общий чат и личные), справа переписка.
// Нажмите на сообщение: реакции, ответ, жалоба. Стикеры и реакции - картинки.

const FLOWERS = [["sakura", "Сакура"], ["ume", "Умэ"], ["kiku", "Хризантема"], ["tsubaki", "Камелия"], ["ayame", "Ирис"], ["fuji", "Глициния"], ["hasu", "Лотос"], ["tulip", "Тюльпан"], ["hin", "Хин"]];
const STICKER_IMG_RE = /^\[sk:([a-z_]+)\]$/;
let stickerPacks = null;

const chatTimers = [];
function stopChats() { chatTimers.splice(0).forEach((t) => (typeof t === "object" ? t.dispose() : clearInterval(t))); document.body.classList.remove("chats"); }

function msgSig(list) { return JSON.stringify(list.map((m) => [m.id, m.text, m.reactions, m.read])); }

async function pageChats(peer) {
  if (!me) return needLogin();
  peer = peer ? decodeURIComponent(peer) : "";
  const list = h("div", { class: "tg-list" });
  const pane = h("div", { class: "tg-pane" });
  const root = h("div", { class: "tg" + (peer ? " open" : "") }, list, pane);
  put(view, root);
  document.body.classList.add("chats");

  async function drawList() {
    let d;
    try { d = await api.get("/api/dm/threads"); } catch (e) { return; }
    let last = null, rooms = { mine: [], can_create: false };
    try { const c = await api.get("/api/chat"); last = c.messages[c.messages.length - 1]; } catch (e) {}
    try { rooms = await api.get("/api/rooms"); } catch (e) {}
    const to = h("input", { placeholder: "Найти человека по имени", maxlength: 20, "aria-label": "Имя пользователя" });
    to.addEventListener("keydown", (e) => { if (e.key === "Enter" && to.value.trim()) location.hash = "#/chats/" + encodeURIComponent(to.value.trim()); });
    const item = (href, av, title, sub, extra, on) => h("a", { class: "tg-item" + (on ? " on" : ""), href },
      av, h("div", { class: "grow" }, h("b", {}, title), h("div", { class: "muted clip" }, sub)), extra);
    put(list, h("div", { class: "tg-head" }, h("h2", {}, "Чаты"), to),
      h("div", { class: "tg-acts" },
        h("button", { class: "ghost small", onclick: () => { if (!rooms.can_create) { toast("Каналы и закрытые чаты доступны с премиумом", "bad"); location.hash = "#/premium"; } else createRoomDialog((id) => { location.hash = "#/chats/room-" + id; }); } }, icon("plus"), "Создать"),
        h("button", { class: "ghost small", onclick: () => joinRoomDialog((id) => { location.hash = "#/chats/room-" + id; }) }, icon("lock"), "По коду"),
        h("a", { class: "btn ghost small", href: "#/chats/catalog" }, icon("channel"), "Каналы")),
      item("#/chats/all", h("span", { class: "av emo" }, ico("sakura", 40, "stk")), "Общий чат", last ? last.user + ": " + (STICKER_IMG_RE.test(last.text) ? "стикер" : last.text) : "Здесь все хины и их хозяева", null, !peer || peer === "all"),
      rooms.mine.map((r) => item("#/chats/room-" + r.id, h("span", { class: "av emo" }, icon(r.kind === "channel" ? "channel" : "lock")), r.name, (r.kind === "channel" ? "Канал" : "Закрытый чат") + " · " + r.members + " участн.", null, peer === "room-" + r.id)),
      d.items.map((t) => item("#/chats/" + encodeURIComponent(t.user), avatar(t.user, "", t.avatar),
        h("span", {}, prefixTag(t.prefix), t.user, t.online ? h("i", { class: "dot", title: "в сети" }) : null),
        (t.mine ? "Вы: " : "") + t.last, h("div", { class: "side" }, h("span", { class: "muted" }, ago(t.ts)), t.unread ? h("span", { class: "badge" }, t.unread) : null), peer === t.user)),
      d.items.length ? null : h("p", { class: "muted pad" }, "Личных диалогов пока нет. Откройте профиль человека в общем чате или найдите по имени."));
  }

  const general = !peer || peer === "all";
  await drawList();
  if (general) await generalChat(pane);
  else if (peer === "catalog") await channelCatalog(pane);
  else if (/^room-\d+$/.test(peer)) await roomChat(pane, Number(peer.slice(5)));
  else await dmChat(pane, peer);
  chatTimers.push(setInterval(drawList, 8000));
}

function composer(onSend, placeholder, stickerOn, extraBtn, extraBar) {
  const input = h("input", { maxlength: 1000, placeholder, autocomplete: "off", enterkeyhint: "send" });
  const bar = h("div", { class: "replybar", hidden: true });
  const packsBox = h("div", { class: "packs" });
  async function loadPacks() {
    if (!stickerPacks) { try { stickerPacks = (await api.get("/api/stickers")).packs; } catch (e) { stickerPacks = []; } }
    put(packsBox, stickerPacks.map((p) => h("div", { class: "pack" }, h("div", { class: "pack-t" }, p.title,
      p.locked ? h("a", { class: "tag red", href: "#/premium" }, icon("lock"), "премиум") : null),
      h("div", { class: "row flowers" }, p.items.map((s) => h("button", { class: "ghost fl" + (p.locked ? " lock" : ""), title: s.title, "aria-label": s.title,
        onclick: () => { if (p.locked) { location.hash = "#/premium"; return; } stk.hidden = true; onSend("[sk:" + s.id + "]"); } },
        h("img", { src: "/static/stk/" + s.id + ".svg", alt: s.title, width: 44, height: 44 })))))));
  }
  const stk = h("div", { class: "stickers", hidden: true }, packsBox);
  const send = () => { const v = input.value.trim(); if (v) { input.value = ""; onSend(v); } };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
  const el = h("div", { class: "tg-composer" }, bar, stk, h("div", { class: "composer" },
    stickerOn ? h("button", { class: "ghost round", "aria-label": "Стикеры", onclick: () => { stk.hidden = !stk.hidden; if (!stk.hidden) loadPacks(); } }, icon("smile")) : null,
    input, extraBtn || null, h("button", { class: "round", onclick: send, "aria-label": "Отправить" }, icon("send"))), extraBar || null);
  return { el, input, setReply(m) {
    if (!m) { bar.hidden = true; return; }
    put(bar, h("div", { class: "grow" }, h("b", {}, "Ответ " + m.user), h("div", { class: "muted clip" }, m.text)),
      h("button", { class: "ghost small", onclick: () => { composerReply = null; bar.hidden = true; } }, icon("close")));
    bar.hidden = false; input.focus();
  } };
}
let composerReply = null;

function bubble(m, mine, opts) {
  const flower = STICKER_IMG_RE.exec(m.text || "");
  const knownFlower = !!flower;
  const sticker = knownFlower;
  const body = h("div", { class: "bub" + (sticker ? " stk" : "") },
    !mine && opts.names ? h("span", { class: "nm" }, prefixTag(m.prefix), h("a", { href: "#/u/" + encodeURIComponent(m.user) }, m.user)) : null,
    m.reply ? h("div", { class: "quote" }, h("b", {}, m.reply.user), h("div", { class: "clip" }, m.reply.text)) : null,
    m.voice ? voiceBubble(m) : knownFlower ? h("img", { class: "skimg", src: "/static/stk/" + flower[1] + ".svg", alt: "Стикер", width: 120, height: 120 }) : m.text,
    m.reactions && m.reactions.length ? h("div", { class: "reacts" }, m.reactions.map((r) => h("button", { class: "react" + (r.mine ? " mine" : ""), onclick: (e) => { e.stopPropagation(); opts.react(m, r.e); } }, ico(r.e, 16), String(r.n)))) : null,
    h("small", {}, h("span", {}, clock(m.ts) + (mine && m.read ? " · прочитано" : ""))));
  body.addEventListener("click", () => opts.menu(m, mine));
  return h("div", { class: "line" + (mine ? " me" : "") }, mine || !opts.names ? null : avatar(m.user, "", m.avatar), body);
}

function messageMenu(m, mine, opts) {
  const close = sheet(h("h3", {}, "Сообщение"), h("p", { class: "muted clip" }, m.text),
    opts.reactions ? h("div", { class: "react-pick" }, opts.reactions.map((e) => h("button", { class: "ghost", "aria-label": e, onclick: () => { close(); opts.react(m, e); } }, ico(e, 32)))) : null,
    h("div", { class: "row top-gap" },
      opts.reply ? h("button", { class: "ghost", onclick: () => { close(); opts.reply(m); } }, "Ответить") : null,
      h("button", { class: "ghost", onclick: () => { navigator.clipboard && navigator.clipboard.writeText(m.text).then(() => toast("Скопировано")).catch(() => {}); close(); } }, "Копировать"),
      mine ? null : h("button", { class: "ghost", onclick: () => { close(); reportDialog(opts.kind, m.id); } }, "Пожаловаться")));
}

async function generalChat(pane) {
  const box = h("div", { class: "chat" });
  let sig = "", replyTo = null, reactions = [], premium = [], owned = false;
  const comp = composer(async (text) => {
    try { await api.post("/api/chat", { text, reply_to: replyTo ? replyTo.id : undefined }); replyTo = null; comp.setReply(null); await pull(true); }
    catch (e) { toast(e.message, "bad"); }
  }, "Написать в общий чат", true);
  const opts = {
    names: true, kind: "chat", get reactions() { return reactions.concat(owned ? premium : []); },
    react: async (m, e) => { try { await api.post("/api/chat/" + m.id + "/react", { emoji: e }); await pull(); } catch (x) { toast(x.message, "bad"); } },
    reply: (m) => { replyTo = m; comp.setReply(m); },
    menu: (m, mine) => messageMenu(m, mine, opts),
  };
  async function pull(force) {
    let d;
    try { d = await api.get("/api/chat"); } catch (e) { return; }
    reactions = d.reactions; premium = d.premium || []; owned = !!d.premium_owned;
    const s = msgSig(d.messages);
    if (s === sig && !force) return;
    sig = s;
    const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 80 || force;
    box.replaceChildren();
    let day = "";
    for (const m of d.messages) {
      const dl = dayLabel(m.ts);
      if (dl !== day) { day = dl; box.append(h("div", { class: "day" }, dl)); }
      box.append(bubble(m, m.user === me.username, opts));
    }
    if (!d.messages.length) box.append(h("div", { class: "empty" }, "В чате пока тихо. Расскажите про своего хина первым."));
    if (stick) box.scrollTop = box.scrollHeight;
  }
  put(pane, h("div", { class: "tg-top" }, h("a", { class: "back", href: "#/chats", "aria-label": "К списку чатов" }, icon("back")),
    h("span", { class: "av emo" }, ico("sakura", 40, "stk")), h("div", { class: "grow" }, h("b", {}, "Общий чат"), h("div", { class: "muted" }, "Правила: без оскорблений, рекламы и ссылок"))),
    box, comp.el);
  await pull(true);
  chatTimers.push(setInterval(pull, 3000));
}

async function dmChat(pane, peer) {
  const box = h("div", { class: "chat" });
  const headBox = h("div", { class: "tg-top" });
  const footBox = h("div");
  let last = 0, day = "", can = null, items = [];
  const vr = voiceRecorder(peer, async () => { await pull(); box.scrollTop = box.scrollHeight; });
  chatTimers.push({ dispose: () => vr.dispose() });
  const comp = composer(async (text) => {
    try { await api.post("/api/dm/" + encodeURIComponent(peer), { text }); await pull(); box.scrollTop = box.scrollHeight; }
    catch (e) { toast(e.message, "bad"); }
  }, "Сообщение", true, vr.btn, vr.bar);
  const opts = { names: false, kind: "dm", menu: (m, mine) => messageMenu(m, mine, opts) };
  async function pull(first) {
    let d;
    try { d = await api.get("/api/dm/" + encodeURIComponent(peer) + "?after=" + last); }
    catch (e) { if (first) put(pane, note(e.message, "bad"), h("p", {}, h("a", { class: "btn ghost", href: "#/chats" }, "К списку чатов"))); return; }
    put(headBox, h("a", { class: "back", href: "#/chats", "aria-label": "К списку чатов" }, icon("back")), avatar(d.peer.user, "", d.peer.avatar),
      h("div", { class: "grow" }, h("a", { href: "#/u/" + encodeURIComponent(d.peer.user), class: "plain" }, h("b", {}, prefixTag(d.peer.prefix), d.peer.user)),
        h("div", { class: "muted" }, d.peer.online ? "в сети" : "не в сети")),
      h("button", { class: "ghost round", "aria-label": "Позвонить", title: "Позвонить", onclick: () => startCall(peer, d.peer.avatar) }, icon("phone")));
    const stick = first || box.scrollTop + box.clientHeight >= box.scrollHeight - 80;
    box.querySelector(".empty")?.remove();
    for (const m of d.items) {
      last = Math.max(last, m.id);
      const dl = dayLabel(m.ts);
      if (dl !== day) { day = dl; box.append(h("div", { class: "day" }, dl)); }
      box.append(bubble({ id: m.id, text: m.text, ts: m.ts, read: m.read, user: peer, voice: m.voice, dur: m.dur }, m.mine, opts));
    }
    if (d.items.length && stick) box.scrollTop = box.scrollHeight;
    if (can !== d.can_write) { can = d.can_write; put(footBox, can ? comp.el : note("Писать этому человеку сейчас нельзя.", "bad")); }
  }
  put(pane, headBox, box, footBox);
  await pull(true);
  if (!last) box.append(h("div", { class: "empty" }, "Сообщений пока нет. Напишите первым или отправьте стикер."));
  chatTimers.push(setInterval(pull, 3000));
}
