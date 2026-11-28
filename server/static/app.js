const api = makeApi("hin_token");
const view = document.getElementById("view");
let me = null;
let timer = null;

const PAGES = [
  ["#/", "Главная", "home"], ["#/feed", "Лента", "video"], ["#/chats", "Чаты", "chat"], ["#/gallery", "Галерея", "gallery"],
  ["#/premium", "Премиум", "crown"], ["#/shop", "Магазин", "gift"], ["#/care", "Уход", "care"], ["#/pets", "Питомцы", "paw"], ["#/quiz", "Викторина", "quiz"], ["#/polls", "Опросы", "polls"],
  ["#/top", "Топ", "star"], ["#/rates", "Курс", "exchange"], ["#/support", "Поддержка", "support"], ["#/donate", "Донат", "donate"],
];
const BOTTOM = ["#/", "#/feed", "#/chats", "#/premium"];
const REASONS = { spam: "Спам или реклама", abuse: "Оскорбления", adult: "Неприемлемое содержание", other: "Другое" };

function note(text, kind) { return h("div", { class: "msg " + (kind || "") }, text); }

async function loadMe() {
  me = null;
  if (api.token) {
    try { me = await api.get("/api/me"); } catch (e) {}
  }
  drawHeader();
}

function drawHeader() {
  let cur = location.hash || "#/";
  if (cur.startsWith("#/chats")) cur = "#/chats";
  const NAVN = 8, moreSheet = () => { const close = sheet(h("h3", {}, "Разделы"), PAGES.slice(NAVN).map(([href, name, ic]) => h("p", {}, h("a", { href, class: "btn ghost", onclick: () => close() }, icon(ic), name)))); };
  put(document.getElementById("nav"), PAGES.slice(0, NAVN).map(([href, name]) => h("a", { href, class: href === cur ? "on" : "" }, name)),
    h("a", { href: "#", class: PAGES.slice(NAVN).some(([href]) => href === cur) ? "on" : "", onclick: (e) => { e.preventDefault(); moreSheet(); } }, "Ещё"));
  const rest = PAGES.filter(([href]) => !BOTTOM.includes(href));
  put(document.getElementById("btabs"),
    PAGES.filter(([href]) => BOTTOM.includes(href)).map(([href, name, ic]) => h("a", { href, class: href === cur ? "on" : "" }, icon(ic), name)),
    h("button", { class: rest.some(([href]) => href === cur) ? "on" : "", onclick: () => {
      const close = sheet(h("h3", {}, "Разделы"), rest.map(([href, name, ic]) =>
        h("p", {}, h("a", { href, class: "btn ghost", onclick: () => close() }, icon(ic), name))));
    } }, icon("more"), "Ещё"));
  const who = document.getElementById("who");
  if (me) {
    put(who, h("a", { href: "#/profile" }, prefixTag(me.prefix), me.username), h("a", { class: "coins", href: "#/rates", title: "Курс монет" }, ico("coin", 18), String(me.coins)));
  } else {
    put(who, h("button", { class: "small", onclick: () => authModal() }, "Войти"));
  }
  who.prepend(h("button", { class: "ghost small iconbtn", "aria-label": "Поиск по сайту", title: "Поиск (клавиша /)", onclick: () => openSearch() }, icon("search")));
}

function setOnline(ok) { document.getElementById("offline").hidden = ok; }
window.addEventListener("offline", () => setOnline(false));
window.addEventListener("online", () => setOnline(true));

const AVATARS = ["hin", "hin_happy", "hin_love", "hin_sleep", "hin_wow", "hin_cool", "sakura", "ume", "kiku", "tsubaki", "ayame", "hasu", "koi", "daruma", "onigiri", "mount"];

function avatarPicker(current) {
  let value = current || "";
  const box = h("div", { class: "avpick", role: "radiogroup", "aria-label": "Аватар" });
  const draw = () => put(box, AVATARS.map((a) => h("button", { type: "button", class: "ghost" + (a === value ? " on" : ""), role: "radio", "aria-checked": String(a === value), "aria-label": a,
    onclick: () => { value = a; draw(); } }, ico(a, 40, "stk"))));
  draw();
  return { el: box, get value() { return value; } };
}

function strength(pw) {
  let s = 0;
  if (pw.length >= 8) s++;
  if (pw.length >= 12) s++;
  if (/[a-zа-я]/.test(pw) && /[A-ZА-Я]/.test(pw)) s++;
  if (/\d/.test(pw)) s++;
  if (/[^\w\s]/.test(pw)) s++;
  return Math.min(s, 4);
}

function refStart() {
  try {
    const q = new URLSearchParams(location.search).get("ref");
    if (q && /^[A-Za-z0-9]{5,10}$/.test(q)) localStorage.setItem("hin_ref", q.toUpperCase());
    return localStorage.getItem("hin_ref") || "";
  } catch (e) { return ""; }
}

function authModal(after) {
  let mode = "login", need = false, saved = { u: "", p: "" };
  const box = h("div");
  let close = null;
  const draw = () => {
    const reg = mode === "register";
    const name = h("input", { autocomplete: "username", maxlength: 20 });
    const pw = h("input", { type: "password", autocomplete: reg ? "new-password" : "current-password" });
    name.value = saved.u; pw.value = saved.p;
    const eye = h("button", { type: "button", class: "ghost small", onclick: () => { pw.type = pw.type === "password" ? "text" : "password"; } }, "Показать");
    const meter = h("div", { class: "meter" }, h("i"), h("i"), h("i"), h("i"));
    pw.addEventListener("input", () => { const s = strength(pw.value); [...meter.children].forEach((x, i) => x.classList.toggle("on", i < s)); });
    const pet = { n: h("input", { maxlength: 30, placeholder: "Кличка хина (если есть)" }), a: h("input", { maxlength: 20, placeholder: "Возраст" }), c: h("input", { maxlength: 30, placeholder: "Окрас" }) };
    const bio = h("input", { maxlength: 200, placeholder: "Пара слов о себе" });
    const refIn = h("input", { maxlength: 10, placeholder: "Код приглашения (необязательно)", autocapitalize: "characters", value: refStart() });
    const av = avatarPicker(AVATARS[0]);
    const rules = h("input", { type: "checkbox" });
    const out = h("div");
    const codeIn = h("input", { inputmode: "numeric", autocomplete: "one-time-code", maxlength: 12, placeholder: "Код из приложения или резервный код" });
    const go = async () => {
      try {
        if (reg && !rules.checked) throw new Error("Нужно согласиться с правилами сообщества");
        saved = { u: name.value, p: pw.value };
        const data = { username: name.value, password: pw.value };
        if (reg) Object.assign(data, { avatar: av.value, pet_name: pet.n.value, pet_age: pet.a.value, pet_color: pet.c.value, bio: bio.value, rules: true, ref: refIn.value.trim() });
        if (need) data.code = codeIn.value;
        let r;
        try { r = await api.post("/api/" + mode, data); }
        catch (e) { if (e.data && e.data.need_code) { need = true; draw(); put(out, note(e.message, e.message.startsWith("Введите") ? "" : "bad")); return; } throw e; }
        api.setToken(r.token);
        close();
        await loadMe();
        route();
        if (after) after();
        if (reg) toast("Добро пожаловать! Вам начислены стартовые монеты", "good");
      } catch (e) { put(out, note(e.message, "bad")); }
    };
    pw.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    put(box,
      h("h2", {}, reg ? "Создать аккаунт" : "Вход"),
      h("label", {}, "Имя (латиница, цифры, _)"), name,
      h("label", {}, reg ? "Пароль (от 8 символов)" : "Пароль"), h("div", { class: "row nowrap" }, pw, eye), reg ? meter : null,
      reg ? [h("label", {}, "Аватар"), av.el, h("label", {}, "Ваш хин"), h("div", { class: "trio" }, pet.n, pet.a, pet.c), h("label", {}, "О себе"), bio, h("label", {}, "Код приглашения"), refIn,
        h("label", { class: "chk" }, rules, h("span", {}, "Согласен с правилами: без оскорблений, рекламы и ссылок. Нарушителям чат закрывают."))] : null,
      need ? [h("label", {}, "Код двухфакторной защиты"), codeIn] : null,
      out,
      h("div", { class: "row top-gap" }, h("button", { onclick: go }, reg ? "Создать аккаунт" : "Войти"),
        h("button", { class: "ghost", onclick: () => { mode = reg ? "login" : "register"; draw(); } }, reg ? "Уже есть аккаунт" : "Нет аккаунта"),
        h("button", { class: "ghost", onclick: () => close() }, "Закрыть")));
  };
  draw();
  close = sheet(box);
}

function reportDialog(kind, id) {
  if (!me) return authModal();
  const why = h("select", {}, Object.entries(REASONS).map(([k, v]) => h("option", { value: k }, v)));
  const close = sheet(h("h3", {}, "Пожаловаться"), h("p", { class: "muted" }, "Модератор проверит и удалит, если это нарушение. Автор не узнает, кто пожаловался."),
    h("label", {}, "Что не так"), why,
    h("div", { class: "row end top-gap" }, h("button", { class: "ghost", onclick: () => close() }, "Отмена"),
      h("button", { onclick: async () => {
        try { await api.post("/api/report", { kind, id, reason: why.value }); close(); toast("Жалоба отправлена. Спасибо!", "good"); }
        catch (e) { toast(e.message, "bad"); }
      } }, "Отправить")));
}

function needLogin() {
  put(view, h("div", { class: "card" }, h("h2", {}, "Нужно войти"),
    h("p", {}, "Эта страница доступна после входа. Аккаунт общий для сайта, приложений и Telegram-бота."),
    h("button", { onclick: () => authModal() }, "Войти или зарегистрироваться")));
}

// ---------------------------------------------------------------- страницы

function sections(list) {
  return list.map((s) => h("section", { class: "card" }, h("h2", {}, s.title),
    s.text.map((t) => h("p", {}, t)),
    s.points && s.points.length ? h("ul", { class: "pts" }, s.points.map((p) => h("li", {}, p))) : null));
}

async function pageHome() {
  const d = await api.get("/api/info");
  let f = { fact: "" };
  try { f = await api.get("/api/fact"); } catch (e) {}
  let step = 0;
  const factText = h("p", { class: "factline" }, f.fact);
  const more = h("button", { class: "ghost small", onclick: async () => {
    step++; try { const r = await api.get("/api/fact?i=" + step); factText.textContent = r.fact; } catch (e) {}
  } }, "Ещё факт");
  const coats = {
    "Чёрно-белый": "Чёрные пятна на белом фоне, белая проточина между глаз.",
    "Красно-белый": "Рыжие, от лимонного до красного дерева, пятна на белом фоне.",
    "Трёхцветный": "Чёрно-белый с рыжими подпалинами над глазами, на щеках и лапах.",
  };
  const coatText = h("p", {}, coats["Чёрно-белый"]);
  const chips = h("div", { class: "chips" });
  const drawChips = (cur) => put(chips, Object.keys(coats).map((k) => h("button", { class: "chip" + (k === cur ? " on" : ""), onclick: () => { coatText.textContent = coats[k]; drawChips(k); } }, k)));
  drawChips("Чёрно-белый");
  const stories = await storiesBar();
  put(view,
    stories,
    h("div", { class: "hero split" }, h("div", {}, h("h1", {}, "Японский хин: маленький, как кошка"),
      h("p", {}, "Характер, уход, здоровье. А ещё галерея питомцев, голосовые и звонки, чаты как в мессенджере, премиум со своим значком и викторина."),
      h("div", { class: "row" }, h("a", { class: "btn", href: "#/gallery" }, "Смотреть галерею"),
        h("a", { class: "btn ghost", href: "#/premium" }, "Премиум"), h("a", { class: "btn ghost", href: "#/care" }, "Как ухаживать"))),
      h("img", { class: "hero-art", src: "/static/art/hero.svg", alt: "Японский хин на фоне горы и сакуры", width: 480, height: 360 })),
    h("div", { class: "duo" },
      h("div", { class: "card spot" }, h("h3", {}, "Факт дня"), factText, more),
      h("div", { class: "card spot" }, h("h3", {}, "Какие бывают окрасы"), chips, coatText)),
    h("div", { class: "quick" }, [["#/chats", "chat", "Чаты и каналы", "общий чат, личные и закрытые чаты"], ["#/feed", "video", "Лента", "короткие видео хинов"], ["#/premium", "crown", "Премиум", "свой значок, видео, каналы"], ["#/top", "star", "Топ", "лучшие фото недели"], ["#/rates", "exchange", "Курс монет", "рубли, звёзды, монеты"], ["#/quiz", "quiz", "Викторина", "проверьте знания"]]
      .map(([href, ic, a, b]) => h("a", { class: "card tile", href }, h("span", { class: "tile-ic" }, icon(ic)), h("b", {}, a), h("span", { class: "muted" }, b)))),
    h("div", { class: "facts" }, [["2-5 кг", "вес взрослой собаки"], ["10-14 лет", "живёт при хорошем уходе"], ["Квартира", "подходит для небольших домов"], ["Шерсть", "расчёсывать 2-3 раза в неделю"]]
      .map(([a, b]) => h("div", { class: "fact" }, h("b", {}, a), h("span", { class: "muted" }, b)))),
    ...sections(d.info));
}

async function pageCare() {
  const d = await api.get("/api/info");
  put(view, h("h1", {}, "Уход за японским хином"), ...sections(d.care));
}

async function pageGallery() {
  const wrap = h("div");
  const out = h("div");
  let mineOnly = false;

  async function draw() {
    const d = await api.get("/api/gallery" + (mineOnly && me ? "?mine=1" : ""));
    const grid = h("div", { class: "grid" }, d.photos.map((p) => {
      const like = h("button", { class: "ghost small", onclick: async () => {
        if (!me) return authModal();
        try { const r = await api.post("/api/gallery/" + p.id + "/like"); put(like, icon("heart"), String(r.likes)); }
        catch (e) { toast(e.message, "bad"); }
      } }, icon("heart"), String(p.likes));
      return h("div", { class: "card photo" }, h("img", { src: p.url, alt: p.caption || "Фото", loading: "lazy" }),
        h("div", { class: "cap" }, p.caption || ""),
        h("div", { class: "row sp" }, h("span", { class: "muted" }, p.user),
          h("div", { class: "row" }, p.approved ? like : h("span", { class: "tag" }, "на проверке"),
            p.approved && (!me || me.username !== p.user) ? h("button", { class: "ghost small", title: "Пожаловаться", "aria-label": "Пожаловаться", onclick: () => reportDialog("photo", p.id) }, icon("flag")) : null)));
    }));
    put(wrap, 
      h("div", { class: "row" },
        h("button", { class: mineOnly ? "ghost" : "", onclick: () => { mineOnly = false; draw(); } }, "Все фото"),
        me ? h("button", { class: mineOnly ? "" : "ghost", onclick: () => { mineOnly = true; draw(); } }, "Мои фото") : null),
      d.photos.length ? grid : h("p", { class: "muted" }, "Пока пусто."));
  }

  const file = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp" });
  const cap = h("input", { maxlength: 120, placeholder: "Подпись (необязательно)" });
  const up = h("div", { class: "card" }, h("h3", {}, "Добавить фото"), file, h("div", { class: "row" }, cap,
    h("button", { onclick: async () => {
      if (!me) return authModal();
      if (!file.files[0]) return put(out, note("Выберите файл", "bad"));
      const fd = new FormData();
      fd.append("file", file.files[0]);
      fd.append("caption", cap.value);
      try {
        const r = await api.call("POST", "/api/gallery", fd);
        put(out, note(r.approved ? "Фото опубликовано" : "Фото отправлено на проверку, скоро появится", "good"));
        file.value = ""; cap.value = "";
        draw();
      } catch (e) { put(out, note(e.message, "bad")); }
    } }, "Загрузить")), h("p", { class: "muted" }, "JPG, PNG или WEBP до 5 МБ. Все фото проходят проверку."), out);
  put(view, h("h1", {}, "Галерея"), up, videoSection(), wrap);
  await draw();
}

function videoSection() {
  const box = h("div"), out = h("div");
  const file = h("input", { type: "file", accept: "video/mp4,video/webm" });
  const cap = h("input", { maxlength: 120, placeholder: "Подпись (необязательно)" });
  async function draw() {
    let d;
    try { d = await api.get("/api/videos"); } catch (e) { return put(box); }
    const premium = me && (me.premium || me.is_admin);
    const send = h("button", { onclick: async () => {
      if (!me) return authModal();
      if (!premium) return location.hash = "#/premium";
      if (!file.files[0]) return put(out, note("Выберите видео", "bad"));
      const fd = new FormData(); fd.append("file", file.files[0]); fd.append("caption", cap.value);
      try {
        const r = await api.call("POST", "/api/videos", fd);
        await loadMe(); file.value = ""; cap.value = "";
        put(out, note(r.approved ? "Видео опубликовано" : "Видео отправлено на проверку", "good")); draw();
      } catch (e) { put(out, note(e.message, "bad")); }
    } }, premium ? "Опубликовать" : "Нужен премиум");
    put(box, h("h2", {}, "Видео"),
      h("div", { class: "card" }, h("h3", {}, "Опубликовать видео"), premium ? null : h("p", {}, h("span", { class: "tag red" }, icon("crown"), "Премиум"), " Видео могут публиковать владельцы премиума. Смотреть могут все."),
        file, h("div", { class: "row" }, cap, send),
        h("p", { class: "muted" }, "MP4 или WEBM до " + d.max_mb + " МБ. Видео проходит проверку." + (d.pending_mine ? " На проверке: " + d.pending_mine + "." : "")), out),
      d.items.length ? h("div", { class: "grid" }, d.items.map((v) => h("div", { class: "card photo" }, h("video", { src: v.url, controls: "", preload: "metadata", playsinline: "" }),
        h("div", { class: "cap" }, v.caption || ""), h("div", { class: "muted" }, v.user)))) : h("p", { class: "muted" }, "Видео пока нет."));
  }
  draw();
  return box;
}

async function pageShop() {
  if (!me) return needLogin();
  const out = h("div");
  async function draw() {
    const d = await api.get("/api/shop");
    await loadMe();
    const to = h("input", { placeholder: "Имя получателя", maxlength: 20 });
    const gnote = h("input", { placeholder: "Подпись к подарку", maxlength: 100 });
    put(view, 
      h("h1", {}, "Магазин"),
      h("p", {}, "Ваш баланс: ", h("b", {}, coinsText(d.coins)), ". Пополнить можно через Telegram-бота на странице ", h("a", { href: "#/donate" }, "«Донат»"), "."),
      out,
      h("p", { class: "muted" }, "Свой значок рядом с именем теперь входит в ", h("a", { href: "#/premium" }, "премиум"), "."),
      h("h2", {}, "Подарки"),
      h("div", { class: "card" }, h("label", {}, "Кому"), to, h("label", {}, "Подпись"), gnote),
      h("div", { class: "grid" }, d.gifts.map((g) => h("div", { class: "card item" },
        h("div", { class: "big" }, ico(g.emoji, 56)), h("div", {}, g.title), h("p", { class: "price" }, coinsText(g.price)),
        h("button", { onclick: async () => {
          try {
            await api.post("/api/shop/send_gift", { gift_id: g.id, to: to.value, note: gnote.value });
            await draw();
            put(out, note("Подарок отправлен", "good"));
          } catch (e) { put(out, note(e.message, "bad")); }
        } }, "Подарить")))));
  }
  await draw();
}

async function pageQuiz() {
  if (!me) return needLogin();
  const d = await api.get("/api/quiz");
  const picks = {};
  const out = h("div");
  const blocks = d.questions.map((q) => h("div", { class: "card", "data-q": q.id }, h("h3", {}, q.q),
    q.o.map((txt, i) => h("label", { class: "opt", "data-i": i },
      h("input", { type: "radio", name: "q" + q.id, onchange: () => { picks[q.id] = i; } }), txt))));
  const btn = h("button", { onclick: async () => {
    if (Object.keys(picks).length < d.questions.length) return put(out, note("Ответьте на все вопросы", "bad"));
    try {
      const r = await api.post("/api/quiz/check", { answers: picks });
      blocks.forEach((b) => {
        const qid = b.dataset.q;
        b.querySelectorAll(".opt").forEach((o) => {
          const i = Number(o.dataset.i);
          if (i === r.right[qid]) o.classList.add("right");
          else if (i === picks[qid]) o.classList.add("wrong");
          o.querySelector("input").disabled = true;
        });
      });
      btn.disabled = true;
      put(out, note("Результат: " + r.score + " из " + r.total + ". " +
        (r.reward ? "Награда: " + r.reward + " монет." : "Награда за викторину выдаётся один раз в день."), "good"));
      loadMe();
    } catch (e) { put(out, note(e.message, "bad")); }
  } }, "Проверить");
  put(view, h("h1", {}, "Викторина"), h("p", { class: "muted" }, "Пять вопросов о породе. За каждый верный ответ - 2 монеты (раз в день)."),
    ...blocks, out, btn, " ", h("button", { class: "ghost", onclick: pageQuiz }, "Другие вопросы"));
}

async function pagePolls() {
  if (!me) return needLogin();
  const d = await api.get("/api/polls");
  put(view, h("h1", {}, "Опросы"), ...d.polls.map((p) => {
    const total = p.counts.reduce((a, b) => a + b, 0);
    const show = p.mine !== null || !p.active;
    return h("div", { class: "card" }, h("h3", {}, p.question, p.active ? null : h("span", { class: "tag" }, " закрыт")),
      p.options.map((o, i) => show
        ? h("div", {}, h("div", { class: "row" }, h("span", {}, o + (p.mine === i ? " (ваш выбор)" : "")), h("span", { class: "muted" }, p.counts[i] + " (" + (total ? Math.round(p.counts[i] * 100 / total) : 0) + "%)")),
          h("div", { class: "bar" }, h("b", { "data-w": total ? p.counts[i] * 100 / total : 0 })))
        : h("div", {}, h("button", { class: "ghost", onclick: async () => {
          try { await api.post("/api/polls/" + p.id + "/vote", { option: i }); pagePolls(); } catch (e) { toast(e.message, "bad"); }
        } }, o))));
  }));
  // ширину полос задаём через CSSOM, чтобы не нарушать CSP
  view.querySelectorAll(".bar b").forEach((b) => { b.style.width = b.dataset.w + "%"; });
}

async function pageSupport() {
  if (!me) return needLogin();
  const out = h("div");
  const kinds = { question: "Вопрос", bug: "Сообщение об ошибке", idea: "Предложение" };

  async function list() {
    const d = await api.get("/api/tickets");
    const kind = h("select", {}, Object.entries(kinds).map(([k, v]) => h("option", { value: k }, v)));
    const subj = h("input", { maxlength: 100 });
    const text = h("textarea", { maxlength: 2000 });
    put(view, h("h1", {}, "Поддержка"),
      h("p", { class: "muted" }, "Задайте вопрос разработчику или расскажите об ошибке: что делали и что пошло не так."),
      h("div", { class: "card" }, h("label", {}, "Тип"), kind, h("label", {}, "Тема"), subj, h("label", {}, "Сообщение"), text, out,
        h("p", {}, h("button", { onclick: async () => {
          try { const r = await api.post("/api/tickets", { kind: kind.value, subject: subj.value, body: text.value }); open(r.id); }
          catch (e) { put(out, note(e.message, "bad")); } } }, "Отправить"))),
      h("h2", {}, "Мои обращения"),
      d.tickets.length ? d.tickets.map((t) => h("div", { class: "card row" },
        h("a", { href: "#", onclick: (e) => { e.preventDefault(); open(t.id); } }, t.subject),
        h("span", { class: "tag" }, kinds[t.kind]), h("span", { class: "tag" }, ({ open: "открыто", answered: "есть ответ", closed: "закрыто" })[t.status])))
        : h("p", { class: "muted" }, "Обращений пока нет."));
  }

  async function open(id) {
    const t = await api.get("/api/tickets/" + id);
    const reply = h("textarea", { maxlength: 2000 });
    const o = h("div");
    put(view, h("button", { class: "ghost small", onclick: list }, "← Назад"), h("h1", {}, t.subject),
      h("div", { class: "thread" }, t.messages.map((m) => h("div", { class: "b" + (m.from_admin ? " adm" : "") },
        h("div", { class: "muted" }, (m.from_admin ? "Разработчик" : "Вы") + " · " + fmtTime(m.ts)), m.body))),
      t.status === "closed" ? h("p", { class: "muted" }, "Обращение закрыто.") : h("div", {}, reply, o,
        h("p", {}, h("button", { onclick: async () => {
          try { await api.post("/api/tickets/" + id + "/reply", { body: reply.value }); open(id); }
          catch (e) { put(o, note(e.message, "bad")); } } }, "Ответить"))));
  }
  await list();
}

async function pageDonate() {
  const p = await api.get("/api/packs");
  const link = (start) => "https://t.me/" + p.bot + "?start=" + start;
  put(view, h("h1", {}, "Донат и пополнение"),
    h("div", { class: "card" }, h("h2", {}, "Как это работает"),
      h("p", {}, "Оплата проходит в Telegram-боте: он принимает платёж и сразу зачисляет монеты на ваш аккаунт. Если ещё не привязали Telegram, сделайте это в ", h("a", { href: "#/profile" }, "профиле"), "."),
      h("a", { class: "btn", href: link("pay"), target: "_blank", rel: "noopener" }, "Открыть бота")),
    h("h2", {}, "Монеты за звёзды Telegram"),
    h("p", { class: "muted" }, me && me.is_admin ? "Вы администратор: пакеты для вас бесплатны." : "Нужен привязанный аккаунт и подтверждённый номер телефона. В боте отправьте /stars."),
    h("div", { class: "grid" }, (p.stars || []).map((k) => h("div", { class: "card item" }, h("div", { class: "big" }, ico("tg_star", 56)),
      h("div", {}, k.title), h("p", { class: "price" }, k.stars + " звёзд"),
      me && me.is_admin ? h("button", { onclick: async () => { try { await api.post("/api/stars/free", { pack_id: k.id }); await loadMe(); toast("Начислено " + k.coins + " ◎"); } catch (e) { toast(e.message, "bad"); } } }, "Получить бесплатно")
        : h("a", { class: "btn", href: link("stars"), target: "_blank", rel: "noopener" }, "Купить в боте")))),
    h("h2", {}, "Пакеты монет картой"),
    h("div", { class: "grid" }, p.packs.map((k) => h("div", { class: "card item" }, h("div", { class: "big" }, ico("coin", 56)),
      h("div", {}, k.title), h("p", { class: "price" }, rub(k.price))))),
    h("h2", {}, "Поддержать проект"),
    h("p", { class: "muted" }, "Донат идёт на хостинг и развитие. В благодарность - монеты и значок «Покровитель»."),
    h("div", { class: "grid" }, p.donate.map((a) => h("div", { class: "card item" }, h("p", { class: "price" }, rub(a)),
      h("a", { class: "btn", href: link("donate"), target: "_blank", rel: "noopener" }, "Поддержать")))));
}

async function pageProfile() {
  if (!me) return needLogin();
  await loadMe();
  const out = h("div");
  const tg = h("div");
  put(view, h("h1", {}, prefixTag(me.prefix), me.username, me.donor ? h("span", { class: "tag" }, " покровитель") : null),
    bonusCard(() => pageProfile()),
    await pageProfileEdit(out),
    appearanceCard(),
    await securityCard(),
    await tfaCard(),
    h("div", { class: "card" }, h("p", {}, "Монеты: ", h("b", {}, coinsText(me.coins)), " ", h("a", { href: "#/rates" }, "курс"), me.premium && me.premium_until ? [" · премиум до ", new Date(me.premium_until * 1000).toLocaleDateString("ru-RU")] : me.premium ? " · премиум без срока" : [" · ", h("a", { href: "#/premium" }, "получить премиум")]),
      h("h3", {}, "Telegram"),
      me.tg_linked ? h("div", {}, h("p", {}, "Бот привязан к аккаунту."),
        me.phone ? h("p", {}, "Номер подтверждён: ", h("b", {}, me.phone)) : h("p", { class: "muted" }, "Номер не подтверждён. Откройте бота и отправьте /phone, тогда заработает оплата звёздами."),
        h("a", { class: "btn ghost", href: "https://t.me/" + (me.bot || "") + "?start=phone", target: "_blank", rel: "noopener" }, "Открыть бота")) : h("div", {},
        h("p", {}, "Привяжите бота, чтобы пополнять баланс и оплачивать покупки."),
        h("button", { onclick: async () => {
          try {
            const r = await api.post("/api/tg/link_code");
            put(tg, note("Отправьте боту @" + r.bot + " команду: /link " + r.code + " (код действует 10 минут)", "good"));
          } catch (e) { put(tg, note(e.message, "bad")); }
        } }, "Получить код"), tg),
      out),
    h("h2", {}, "Подарки"),
    me.gifts.length ? h("div", { class: "grid" }, me.gifts.map((g) => h("div", { class: "card item" }, h("div", { class: "big" }, ico(g.emoji, 56)),
      h("div", {}, g.title), h("div", { class: "muted" }, "от " + g.sender), g.note ? h("div", { class: "muted" }, g.note) : null)))
      : h("p", { class: "muted" }, "Подарков пока нет."),
    h("p", {}, h("button", { class: "ghost", onclick: async () => { try { await api.post("/api/logout"); } catch (e) {} api.setToken(null); await loadMe(); location.hash = "#/"; route(); } }, "Выйти")),
    window.HinApp ? h("p", {}, h("button", { class: "ghost", onclick: () => window.HinApp.changeServer() }, "Сменить сервер")) : null);
}

// ---------------------------------------------------------------- роутер

const ROUTES = {
  "": pageHome, "/": pageHome, "/care": pageCare, "/gallery": pageGallery, "/shop": pageShop,
  "/quiz": pageQuiz, "/polls": pagePolls, "/support": pageSupport, "/donate": pageDonate, "/profile": pageProfile,
  "/chats": () => pageChats(), "/messages": () => pageChats(), "/chat": () => pageChats("all"), "/top": pageTop, "/pets": pagePets, "/premium": pagePremium, "/perks": pagePremium, "/rates": pageRates, "/feed": pageFeed,
};

async function route() {
  clearInterval(timer);
  if (typeof stopChats === "function") stopChats();
  if (typeof stopFeed === "function") stopFeed();
  drawHeader();
  const path = (location.hash || "#/").slice(1);
  let fn = ROUTES[path];
  if (!fn && path.startsWith("/chats/")) fn = () => pageChats(path.slice(7));
  else if (!fn && path.startsWith("/messages/")) fn = () => pageChats(path.slice(10));
  else if (!fn && path.startsWith("/u/")) fn = () => pageUser(decodeURIComponent(path.slice(3)));
  fn = fn || pageHome;
  try { await fn(); } catch (e) {
    if (e.status === 401) { await loadMe(); return needLogin(); }
    put(view, note(e.message, "bad"));
  }
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", route);
loadSite().then(loadMe).then(route);

if ("serviceWorker" in navigator && location.protocol !== "file:") navigator.serviceWorker.register("/sw.js").catch(() => {});
