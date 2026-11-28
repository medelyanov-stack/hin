// Лента коротких видео (как в TikTok) и истории на 24 часа.
let feedObserver = null;

function stopFeed() { if (feedObserver) { feedObserver.disconnect(); feedObserver = null; } }

function uploadSheet(title, hint, endpoint, accept, onDone, withCaption) {
  const file = h("input", { type: "file", accept });
  const cap = h("input", { maxlength: 120, placeholder: "Подпись (необязательно)" });
  const out = h("div");
  let close = null;
  const send = h("button", { onclick: async () => {
    if (!file.files[0]) return put(out, note("Выберите файл", "bad"));
    const fd = new FormData(); fd.append("file", file.files[0]); fd.append("caption", cap.value);
    send.disabled = true;
    try { const r = await api.call("POST", endpoint, fd); close(); await loadMe(); onDone(r); }
    catch (e) { put(out, note(e.message, "bad")); send.disabled = false; }
  } }, "Опубликовать");
  close = sheet(h("div", {}, h("h2", {}, title), h("p", { class: "muted" }, hint), file, withCaption ? cap : null, out,
    h("div", { class: "row top-gap" }, send, h("button", { class: "ghost", onclick: () => close() }, "Закрыть"))));
}

// ---- истории

async function storiesBar() {
  if (!me) return h("div");
  let d;
  try { d = await api.get("/api/stories"); } catch (e) { return h("div"); }
  const row = h("div", { class: "stories", role: "list", "aria-label": "Истории" });
  const add = h("button", { class: "story add", "aria-label": "Добавить историю", onclick: () => uploadSheet("Новая история", "Фото (до 3 МБ) или видео (до 8 МБ). История исчезнет через 24 часа. Бесплатно: 2 в сутки, с премиумом: до 20.", "/api/stories",
    "image/jpeg,image/png,image/webp,video/mp4,video/webm", () => { toast("История опубликована", "good"); route(); }, true) },
    h("span", { class: "ring plus" }, "+"), h("span", { class: "sname" }, "Ваша"));
  row.append(add);
  d.groups.forEach((gr, gi) => {
    row.append(h("button", { class: "story", role: "listitem", onclick: () => openStories(d.groups, gi) },
      h("span", { class: "ring" + (gr.all_seen ? " seen" : "") }, avatar(gr.user, "", gr.avatar)),
      h("span", { class: "sname" }, gr.mine ? "Вы" : gr.user)));
  });
  return row;
}

function openStories(groups, start) {
  let gi = start, ii = 0, timer = 0, vid = null;
  const bars = h("div", { class: "sbars" }), media = h("div", { class: "smedia" }), meta = h("div", { class: "smeta" }), foot = h("div", { class: "sfoot" });
  const el = h("div", { class: "sview", role: "dialog", "aria-label": "История" }, bars, meta, media, foot,
    h("button", { class: "sclose", "aria-label": "Закрыть", onclick: () => end() }, "×"),
    h("button", { class: "snav left", "aria-label": "Назад", onclick: () => step(-1) }),
    h("button", { class: "snav right", "aria-label": "Дальше", onclick: () => step(1) }));
  document.body.append(el);
  const onKey = (e) => { if (e.key === "Escape") end(); if (e.key === "ArrowRight") step(1); if (e.key === "ArrowLeft") step(-1); };
  document.addEventListener("keydown", onKey);
  function end() { clearTimeout(timer); document.removeEventListener("keydown", onKey); el.remove(); if (typeof route === "function" && location.hash.match(/^#\/?$/)) route(); }
  function step(k) {
    clearTimeout(timer);
    const gr = groups[gi];
    ii += k;
    if (ii < 0) { gi = Math.max(0, gi - 1); ii = 0; }
    else if (ii >= gr.items.length) { gi++; ii = 0; if (gi >= groups.length) return end(); }
    show();
  }
  function show() {
    clearTimeout(timer);
    const gr = groups[gi], it = gr.items[ii];
    put(bars, gr.items.map((_, i) => { const b = h("i", { class: i < ii ? "full" : "" }); if (i === ii) b.append(h("b")); return b; }));
    put(meta, avatar(gr.user, "sm", gr.avatar), h("b", {}, gr.mine ? "Вы" : gr.user), h("span", { class: "muted" }, ago(it.ts)));
    const prog = bars.querySelector("b");
    const go = (ms) => { prog.style.transition = "width " + ms + "ms linear"; requestAnimationFrame(() => requestAnimationFrame(() => { prog.style.width = "100%"; })); timer = setTimeout(() => step(1), ms); };
    if (it.kind === "video") {
      vid = h("video", { src: it.url, autoplay: "", playsinline: "", muted: "" }); vid.muted = true;
      vid.addEventListener("loadedmetadata", () => go(Math.min(15000, (vid.duration || 8) * 1000)));
      vid.addEventListener("click", () => { vid.muted = !vid.muted; });
      put(media, vid);
    } else { put(media, h("img", { src: it.url, alt: it.caption || "История" })); go(5000); }
    put(foot, it.caption ? h("p", { class: "scap" }, it.caption) : null,
      gr.mine ? h("div", { class: "row" }, h("span", { class: "muted" }, "Просмотров: " + it.views),
        h("button", { class: "ghost small", onclick: async () => { try { await api.call("DELETE", "/api/stories/" + it.id); toast("Удалено"); end(); route(); } catch (e) { toast(e.message, "bad"); } } }, "Удалить"))
        : h("button", { class: "ghost small", onclick: () => { clearTimeout(timer); reportDialog("story", it.id); } }, "Пожаловаться"));
    if (!it.seen) { it.seen = true; api.post("/api/stories/" + it.id + "/seen").catch(() => {}); }
  }
  show();
}

// ---- лента

async function pageFeed() {
  stopFeed();
  const list = h("div", { class: "feed" });
  let last = 0, loading = false, done = false;
  const up = h("button", { class: "feed-up", onclick: async () => {
    if (!me) return authModal();
    if (!me.premium) { toast("Видео публикуют владельцы премиума", "bad"); location.hash = "#/premium"; return; }
    const info = await api.get("/api/videos");
    uploadSheet("Своё видео в ленту", "MP4 или WEBM до " + info.max_mb + " МБ. Публикуют владельцы премиума. Видео сначала проверяет модератор.",
      "/api/videos", "video/mp4,video/webm", (r) => toast(r.approved ? "Видео опубликовано" : "Отправлено на проверку", "good"), true);
  } }, icon("plus"), "Видео");
  const card = (v) => {
    const like = h("button", { class: "fbtn" + (v.liked ? " on" : ""), "aria-label": "Нравится" }, h("span", { class: "heart" }, icon("heart")), h("span", {}, String(v.likes)));
    like.addEventListener("click", async () => {
      if (!me) return authModal();
      try { const r = await api.post("/api/feed/" + v.id + "/like"); v.liked = r.liked; like.classList.toggle("on", r.liked); like.lastChild.textContent = String(r.likes); } catch (e) { toast(e.message, "bad"); }
    });
    const video = h("video", { src: v.url, loop: "", playsinline: "", preload: "metadata" }); video.muted = true;
    const mute = h("button", { class: "fbtn", "aria-label": "Звук" }, icon("mute"));
    mute.addEventListener("click", () => { video.muted = !video.muted; put(mute, icon(video.muted ? "mute" : "volume")); });
    video.addEventListener("click", () => { if (video.paused) video.play(); else video.pause(); });
    return h("section", { class: "fitem", "data-id": v.id }, video,
      h("div", { class: "fside" }, like, mute,
        v.mine ? h("button", { class: "fbtn", "aria-label": "Удалить", onclick: async () => { if (await askConfirm("Удалить видео?", "Удалить", true)) { try { await api.call("DELETE", "/api/feed/" + v.id); toast("Удалено"); pageFeed(); } catch (e) { toast(e.message, "bad"); } } } }, icon("trash"))
          : h("button", { class: "fbtn", "aria-label": "Пожаловаться", onclick: () => reportDialog("video", v.id) }, icon("flag"))),
      h("div", { class: "fcap" }, h("b", {}, "@" + v.user), v.caption ? h("p", {}, v.caption) : null, h("span", { class: "muted" }, v.views + " просмотров")));
  };
  async function more() {
    if (loading || done) return; loading = true;
    try {
      const d = await api.get("/api/feed" + (last ? "?before=" + last : ""));
      if (!d.items.length) { done = true; if (!last) list.append(h("div", { class: "empty" }, "Видео пока нет. Опубликуйте первое!")); }
      d.items.forEach((v) => { last = v.id; list.append(card(v)); });
      list.querySelectorAll(".fitem:not([data-w])").forEach((n) => { n.setAttribute("data-w", "1"); feedObserver && feedObserver.observe(n); });
    } catch (e) { toast(e.message, "bad"); }
    loading = false;
  }
  feedObserver = new IntersectionObserver((es) => es.forEach((en) => {
    const v = en.target.querySelector("video");
    if (en.isIntersecting && en.intersectionRatio > 0.6) {
      v.play().catch(() => {});
      if (!en.target.dataset.viewed) { en.target.dataset.viewed = "1"; api.post("/api/feed/" + en.target.dataset.id + "/view").catch(() => {}); }
      if (en.target === list.lastElementChild) more();
    } else v.pause();
  }), { threshold: [0.6] });
  put(view, h("div", { class: "feed-wrap" }, up, list));
  await more();
}
