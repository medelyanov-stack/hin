// Общие функции для сайта и админки
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "color") el.style.color = v;
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  return el;
}

// replaceChildren не раскрывает массивы, поэтому используем свою обёртку
function put(el, ...kids) {
  el.replaceChildren(...kids.flat(Infinity)
    .filter((c) => c != null && c !== false)
    .map((c) => (c.nodeType ? c : document.createTextNode(String(c)))));
}

function makeApi(storageKey) {
  const api = {
    token: localStorage.getItem(storageKey),
    setToken(t) {
      api.token = t;
      if (t) localStorage.setItem(storageKey, t);
      else localStorage.removeItem(storageKey);
    },
    async call(method, path, body) {
      const opt = { method, headers: {} };
      if (api.token) opt.headers.Authorization = "Bearer " + api.token;
      if (body instanceof FormData) opt.body = body;
      else if (body !== undefined) {
        opt.headers["Content-Type"] = "application/json";
        opt.body = JSON.stringify(body);
      }
      let r;
      try {
        r = await fetch(path, opt);
      } catch (e) {
        throw new Error("Нет связи с сервером");
      }
      let data = {};
      try { data = await r.json(); } catch (e) {}
      if (r.status === 401 && api.token) api.setToken(null);
      if (!r.ok) {
        const e = new Error(data.error || "Ошибка " + r.status);
        e.status = r.status;
        e.data = data;
        throw e;
      }
      return data;
    },
    get: (p) => api.call("GET", p),
    post: (p, b) => api.call("POST", p, b === undefined ? {} : b),
  };
  return api;
}

function fmtTime(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" }) + " " +
    d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}

function rub(kop) { return (kop / 100).toLocaleString("ru-RU") + " ₽"; }
function coinsText(n) { return h("span", { class: "coinline" }, ico("coin", 16), String(n)); }

// Картинка по имени: /static/ico/<имя>.svg (реакции, подарки, значки) или /static/stk/<имя>.svg (аватары, стикеры)
function ico(name, size, dir) {
  return h("img", { class: "ico", src: "/static/" + (dir || "ico") + "/" + encodeURIComponent(name) + ".svg", alt: "", width: size || 22, height: size || 22, loading: "lazy" });
}

// Значок рядом с именем: цветная плашка с иконкой (у премиума) или только текст (старые префиксы)
function prefixTag(p) {
  if (!p) return null;
  const el = h("span", { class: "pfx", title: p.title }, p.icon ? ico(p.icon, 14) : null, p.title);
  el.style.setProperty("--c", p.color || "#d2382b");
  return el;
}

// ---------------------------------------------------------------- интерфейсные помощники

const SVGNS = "http://www.w3.org/2000/svg";
const ICONS = {
  home: "M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z",
  shop: "M5 8h14l-1 12H6zM9 8V6a3 3 0 0 1 6 0v2",
  care: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  polls: "M5 20V10M12 20V4M19 20v-7",
  support: "M12 3a9 9 0 0 0-9 9v3a2 2 0 0 0 2 2h1v-6H4M12 3a9 9 0 0 1 9 9v3a2 2 0 0 1-2 2h-1v-6h3M18 17v1a3 3 0 0 1-3 3h-2",
  donate: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  today: "M12 8v4l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  schedule: "M7 3v3M17 3v3M4 9h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z",
  homework: "M9 11l2 2 4-4M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
  news: "M4 5h13v14H6a2 2 0 0 1-2-2V5zM17 8h3v9a2 2 0 0 1-2 2M7 9h7M7 13h7",
  library: "M5 4h6a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H5zM19 4h-6a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h6z",
  chat: "M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9l-5 4V6a1 1 0 0 1 1-1z",
  grades: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z",
  gallery: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM8 11a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM21 16l-5-5-8 8",
  quiz: "M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17v.5M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
  profile: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 20c0-3.5 3.6-6 8-6s8 2.5 8 6",
  classes: "M3 9l9-5 9 5-9 5zM7 12v5c0 1.2 2.2 2.5 5 2.5s5-1.3 5-2.5v-5",
  stats: "M5 20V10M12 20V4M19 20v-7",
  people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-3.3 2.9-5.5 6.5-5.5s6.5 2.2 6.5 5.5M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.8c2 .6 3.5 2.2 3.5 5.2",
  audit: "M9 3h6l5 5v12a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM12 12h5M12 16h5M4 8h3M4 12h3M4 16h3",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
  bell: "M6 16V11a6 6 0 1 1 12 0v5l2 2H4zM10 21h4",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  send: "M4 12l16-8-6 17-3-7z",
  back: "M15 5l-7 7 7 7",
  plus: "M12 5v14M5 12h14",
  check: "M5 12l5 5 9-10",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  flag: "M5 21V4M5 4h11l-2 4 2 4H5",
  out: "M10 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h5M15 8l4 4-4 4M19 12H9",
  mute: "M5 9v6h4l5 4V5L9 9zM18 9l4 6M22 9l-4 6",
  mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zM6 11a6 6 0 0 0 12 0M12 17v4M9 21h6",
  phone: "M6.5 3h3l1.5 4-2 1.5a11 11 0 0 0 6.5 6.5l1.5-2 4 1.5v3a2 2 0 0 1-2 2A16 16 0 0 1 4.5 5a2 2 0 0 1 2-2z",
  play: "M8 5v14l11-7z",
  pause: "M8 5v14M16 5v14",
  volume: "M5 9v6h4l5 4V5L9 9zM17 8.5a5 5 0 0 1 0 7M19.5 6a8.5 8.5 0 0 1 0 12",
  heart: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  crown: "M3 8l4.5 4L12 5l4.5 7L21 8l-2 11H5z",
  lock: "M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-3.3 2.9-5.5 6.5-5.5s6.5 2.2 6.5 5.5M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.8c2 .6 3.5 2.2 3.5 5.2",
  channel: "M4 10v4l12 5V5zM16 9a4 4 0 0 1 0 6M7 15l1 5h3l-1-4",
  smile: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8.5 14a4 4 0 0 0 7 0M9 9.5h.01M15 9.5h.01",
  video: "M4 6h11a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM16 10l5-3v10l-5-3",
  gift: "M4 10h16v10H4zM3 7h18v3H3zM12 7v13M12 7C9 7 8 3 11 3c2 0 1 4 1 4zM12 7c3 0 4-4 1-4-2 0-1 4-1 4z",
  coin: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v10M9.5 10h4a1.8 1.8 0 0 1 0 3.6h-3",
  star: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z",
  exchange: "M4 8h14l-3-3M20 16H6l3 3",
  badge: "M12 3l2.4 2.2 3.2-.3.9 3.1 2.8 1.6-1.2 3 1.2 3-2.8 1.6-.9 3.1-3.2-.3L12 21l-2.4-2.2-3.2.3-.9-3.1-2.8-1.6 1.2-3-1.2-3 2.8-1.6.9-3.1 3.2.3zM9 12l2 2 4-4",
  copy: "M9 9h10v11H9zM5 15V4h10",
  close: "M6 6l12 12M18 6L6 18",
  image: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM8 11a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM21 16l-5-5-8 8",
};
function icon(name, cls) {
  const s = document.createElementNS(SVGNS, "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("class", "ic" + (cls ? " " + cls : ""));
  s.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(SVGNS, "path");
  p.setAttribute("d", ICONS[name] || ICONS.more);
  s.append(p);
  return s;
}

function avatar(name, size, pic) {
  if (pic && /^[a-z_]+$/.test(pic)) return h("span", { class: "av emo" + (size ? " " + size : "") }, ico(pic, size === "big" ? 56 : 40, "stk"));
  const parts = String(name || "?").split(/\s+/);
  const el = h("span", { class: "av" + (size ? " " + size : "") }, ((parts[0] || "?")[0] + ((parts[1] || "")[0] || "")).toUpperCase());
  let n = 0;
  for (const ch of String(name)) n = (n * 31 + ch.charCodeAt(0)) % 360;
  el.style.background = "hsl(" + n + " 38% 40%)";
  return el;
}

function toast(text, kind) {
  let box = document.getElementById("toasts");
  if (!box) { box = h("div", { id: "toasts", role: "status", "aria-live": "polite" }); document.body.append(box); }
  const t = h("div", { class: "toast " + (kind || "") }, text);
  box.append(t);
  setTimeout(() => t.remove(), kind === "bad" ? 5000 : 2800);
}

function sheet(...kids) {
  const bg = h("div", { class: "modal-bg" });
  const close = () => { bg.remove(); document.removeEventListener("keydown", esc); };
  const esc = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", esc);
  bg.addEventListener("click", (e) => { if (e.target === bg) close(); });
  bg.append(h("div", { class: "modal", role: "dialog", "aria-modal": "true" }, kids));
  document.body.append(bg);
  const f = bg.querySelector("input,textarea,select");
  if (f) f.focus();
  return close;
}

function askConfirm(text, okLabel, danger) {
  return new Promise((res) => {
    const done = (v) => { close(); res(v); };
    const close = sheet(h("p", { class: "dlg" }, text),
      h("div", { class: "row end" }, h("button", { class: "ghost", onclick: () => done(false) }, "Отмена"),
        h("button", { class: danger ? "danger-fill" : "", onclick: () => done(true) }, okLabel || "Да")));
  });
}

function askText(title, label, value, opts) {
  opts = opts || {};
  return new Promise((res) => {
    const inp = h(opts.multiline ? "textarea" : "input", { value: value || "", placeholder: opts.placeholder || "", type: opts.type || "text", maxlength: opts.max || 200 });
    if (opts.multiline) inp.value = value || "";
    const done = (v) => { close(); res(v); };
    const close = sheet(h("h3", {}, title), label ? h("label", {}, label) : null, inp,
      h("div", { class: "row end top-gap" }, h("button", { class: "ghost", onclick: () => done(null) }, "Отмена"),
        h("button", { onclick: () => done(inp.value) }, opts.ok || "Готово")));
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter" && !opts.multiline) done(inp.value); });
  });
}

function ago(ts) {
  const s = Math.floor(Date.now() / 1000) - ts;
  if (s < 90) return "только что";
  if (s < 3600) return Math.floor(s / 60) + " мин назад";
  if (s < 86400) return Math.floor(s / 3600) + " ч назад";
  return fmtTime(ts);
}

function dayLabel(ts) {
  const d = new Date(ts * 1000), t = new Date();
  const same = (a, b) => a.toDateString() === b.toDateString();
  const y = new Date(); y.setDate(t.getDate() - 1);
  if (same(d, t)) return "Сегодня";
  if (same(d, y)) return "Вчера";
  return d.toLocaleDateString("ru-RU", { day: "numeric", month: "long" });
}
function clock(ts) { return new Date(ts * 1000).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" }); }

// Переезд сайта: если внешний адрес сменился (или задан постоянный домен), страница на старом адресе тихо переходит на новый.
(function () {
  const LAN = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/;
  if (location.protocol !== "https:" || LAN.test(location.hostname)) return;
  let busy = false;
  function go(url) {
    busy = true;
    try {
      const last = +sessionStorage.getItem("moved_at") || 0;
      if (Date.now() - last < 60000) return;  // защита от петли
      sessionStorage.setItem("moved_at", String(Date.now()));
    } catch (e) { /* без sessionStorage просто переходим */ }
    const target = url + location.pathname + location.search + location.hash;
    if (window.HinApp && window.HinApp.moved) window.HinApp.moved(url); else location.replace(target);
  }
  async function check() {
    if (busy || document.hidden) return;
    try {
      const r = await fetch("/api/public-url", { cache: "no-store" });
      if (!r.ok) return;
      const u = (await r.json()).url;
      if (u && /^https:\/\/[A-Za-z0-9.-]+$/.test(u) && u !== location.origin) go(u);
    } catch (e) { /* сеть недоступна: ничего не делаем */ }
  }
  setInterval(check, 15000);
  document.addEventListener("visibilitychange", check);
  setTimeout(check, 2000);
})();
