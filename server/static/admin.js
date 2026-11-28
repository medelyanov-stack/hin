const api = makeApi("hin_admin_token");
const view = document.getElementById("view");
const who = document.getElementById("who");
const body = (...a) => put(view, ...a);
const note = (t, k) => h("div", { class: "msg " + (k || "") }, t);

const GIFT_ICONS = ["paw", "cookie", "bow", "blossom", "bell", "crown", "heart", "star", "gem", "flame", "clover", "leaf"];
function iconSelect(cur) {
  const s = h("select", { "aria-label": "Иконка" }, GIFT_ICONS.map((n) => h("option", { value: n }, n)));
  s.value = GIFT_ICONS.includes(cur) ? cur : "blossom";
  return s;
}
const TABS = [
  ["stats", "Сводка"], ["reports", "Жалобы"], ["users", "Пользователи"], ["photos", "Фото"], ["videos", "Видео"], ["rooms", "Каналы"], ["site", "Сайт"], ["tickets", "Поддержка"],
  ["subs", "Подписки"], ["polls", "Опросы"], ["shop", "Магазин"], ["content", "Контент"], ["chat", "Чат"], ["words", "Слова"], ["backup", "Копия"],
];
let tab = "stats";

function login(msg) {
  put(who);
  const name = h("input", { autocomplete: "username" });
  const pw = h("input", { type: "password", autocomplete: "current-password" });
  const out = h("div", {}, msg ? note(msg, "bad") : null);
  const go = async () => {
    try {
      const r = await api.post("/api/admin/login", { username: name.value, password: pw.value });
      api.setToken(r.token);
      shell();
    } catch (e) { put(out, note(e.message, "bad")); }
  };
  pw.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  body(h("div", { class: "card", id: "login" }, h("h2", {}, "Вход для администратора"),
    h("label", {}, "Логин"), name, h("label", {}, "Пароль"), pw, out, h("p", {}, h("button", { onclick: go }, "Войти"))));
}

async function guard(fn) {
  try { return await fn(); } catch (e) {
    if (e.status === 401 || e.status === 403) { api.setToken(null); login("Сессия закончилась, войдите снова"); return null; }
    throw e;
  }
}

function shell() {
  put(who, h("button", { class: "ghost small", onclick: async () => {
    try { await api.post("/api/logout"); } catch (e) {} api.setToken(null); login(); } }, "Выйти"));
  show(tab);
}

async function show(t) {
  tab = t;
  const holder = h("div");
  body(h("div", { class: "tabs" }, TABS.map(([k, n]) => h("button", { class: k === t ? "on" : "", onclick: () => show(k) }, n))), holder);
  await guard(async () => {
    try { await VIEWS[t](holder); } catch (e) { put(holder, note(e.message, "bad")); }
  });
}

const VIEWS = {
  async stats(el) {
    const s = await api.get("/api/admin/stats");
    const names = {
      users: "Пользователей", new_today: "Новых за сутки", messages: "Сообщений в чате", photos_pending: "Фото на проверке",
      tickets_open: "Открытых обращений", reports_open: "Жалоб ждут решения", revenue_rub: "Оплаты, ₽", coins_total: "Монет у пользователей",
    };
    const ser = await api.get("/api/admin/series");
    const chart = (title, arr, total) => {
      const mx = Math.max(1, ...arr);
      return h("div", { class: "card" }, h("h3", {}, title), h("p", { class: "muted" }, "За 14 дней: " + total),
        h("div", { class: "bars", role: "img", "aria-label": title }, arr.map((v, i) => {
          const b = h("span", { title: ser.days[i] + ": " + v, class: v ? "" : "z" });
          b.style.height = Math.max(3, Math.round(v / mx * 100)) + "%";
          return b;
        })), h("div", { class: "axis" }, h("span", {}, ser.days[0]), h("span", {}, ser.days[ser.days.length - 1])));
    };
    const sum = (a) => a.reduce((x, y) => x + y, 0);
    put(el, h("div", { class: "grid" }, Object.entries(names).map(([k, n]) =>
      h("div", { class: "card item" }, h("div", { class: "big" }, s[k]), h("div", { class: "muted" }, n)))),
      h("h2", {}, "Активность"),
      h("div", { class: "cgrid" }, chart("Новые пользователи", ser.users, sum(ser.users)), chart("Сообщения в общем чате", ser.chat, sum(ser.chat)),
        chart("Личные сообщения", ser.dm, sum(ser.dm)), chart("Загруженные фото", ser.photos, sum(ser.photos))));
  },

  async users(el) {
    const q = h("input", { placeholder: "Поиск по имени" });
    const list = h("div");
    async function load() {
      const d = await api.get("/api/admin/users?q=" + encodeURIComponent(q.value));
      const act = (u, a, extra) => async () => {
        try { await api.post("/api/admin/users/" + u.id + "/" + a, extra); load(); } catch (e) { toast(e.message, "bad"); }
      };
      const rows = d.users.map((u) => {
        const btns = [h("button", { class: "small ghost", onclick: async () => {
          const n = parseInt(await askText("Монеты для " + u.username, "Сколько выдать (минус - списать)", "50", { type: "number" }), 10);
          if (n) act(u, "grant", { amount: n })();
        } }, "Монеты")];
        if (!u.is_admin) {
          btns.push(u.banned
            ? h("button", { class: "small ghost", onclick: act(u, "unban") }, "Разбанить")
            : h("button", { class: "small", onclick: async () => { if (await askConfirm("Заблокировать " + u.username + "? Он не сможет войти.", "Заблокировать", true)) act(u, "ban")(); } }, "Бан"));
          btns.push(h("button", { class: "small ghost", onclick: async () => {
            const m = parseInt(await askText("Мут для " + u.username, "На сколько минут (0 - снять)", "60", { type: "number" }), 10);
            if (!isNaN(m)) act(u, "mute", { minutes: m })();
          } }, "Мут"));
        }
        const status = u.banned ? "заблокирован" : (u.muted_until * 1000 > Date.now() ? "мут" : "активен");
        return h("tr", {},
          h("td", {}, u.username + (u.is_admin ? " (админ)" : "") + (u.donor ? " (покровитель)" : "")),
          h("td", {}, u.coins), h("td", {}, u.tg ? "да" : "нет"), h("td", {}, status),
          h("td", {}, h("div", { class: "row" }, btns)));
      });
      const head = h("tr", {}, ["Имя", "Монеты", "TG", "Статус", ""].map((x) => h("th", {}, x)));
      put(list, h("table", {}, head, rows));
    }
    q.addEventListener("input", () => { clearTimeout(q._t); q._t = setTimeout(load, 300); });
    put(el, q, list);
    await load();
  },

  async photos(el) {
    const d = await api.get("/api/admin/photos");
    const act = (p, a) => async () => { await api.post("/api/admin/photos/" + p.id + "/" + a); show("photos"); };
    put(el, d.photos.length ? h("div", { class: "grid" }, d.photos.map((p) => h("div", { class: "card photo" },
      h("img", { src: p.url, alt: "" }), h("div", { class: "cap" }, p.caption || "(без подписи)"), h("div", { class: "muted" }, p.user),
      h("div", { class: "row" }, h("button", { class: "small", onclick: act(p, "approve") }, "Одобрить"),
        h("button", { class: "small ghost", onclick: act(p, "delete") }, "Удалить")))))
      : h("p", { class: "muted" }, "Очередь пуста."));
  },

  async site(el) {
    const s = await api.get("/api/site");
    const name = h("input", { value: s.site_name, maxlength: 30 }), tag = h("input", { value: s.site_tagline, maxlength: 80 });
    const col = h("input", { type: "color", value: s.site_accent, "aria-label": "Основной цвет" });
    const out = h("div");
    put(el, h("div", { class: "card" }, h("h3", {}, "Оформление сайта"),
      h("p", { class: "muted" }, "Название, подзаголовок и основной цвет увидят все посетители. Каждый пользователь может выбрать свой акцент в профиле."),
      h("label", {}, "Название", name), h("label", {}, "Подзаголовок", tag), h("label", {}, "Основной цвет", col),
      h("button", { onclick: async () => {
        try { await api.post("/api/admin/site", { site_name: name.value, site_tagline: tag.value, site_accent: col.value }); put(out, note("Сохранено. Обновите страницу сайта.", "good")); }
        catch (e) { put(out, note(e.message, "bad")); }
      } }, "Сохранить"), out));
  },

  async videos(el) {
    const d = await api.get("/api/admin/videos");
    const act = (v, a) => async () => { await api.post("/api/admin/videos/" + v.id + "/" + a); show("videos"); };
    put(el, d.items.length ? h("div", { class: "grid" }, d.items.map((v) => h("div", { class: "card photo" },
      h("video", { src: v.url, controls: "", preload: "metadata" }), h("div", { class: "cap" }, v.caption || "(без подписи)"), h("div", { class: "muted" }, v.user + ", оплачено " + v.paid + " ◎"),
      h("div", { class: "row" }, h("button", { class: "small", onclick: act(v, "approve") }, "Одобрить"),
        h("button", { class: "small ghost", onclick: act(v, "reject") }, "Отклонить и вернуть монеты")))))
      : h("p", { class: "muted" }, "Очередь пуста."));
  },

  async tickets(el) {
    const d = await api.get("/api/admin/tickets");
    const st = { open: "открыто", answered: "отвечено", closed: "закрыто" };
    put(el, d.tickets.length ? d.tickets.map((t) => h("div", { class: "card row" },
      h("a", { href: "#", onclick: (e) => { e.preventDefault(); thread(el, t.id); } }, "#" + t.id + " " + t.subject),
      h("span", { class: "tag" }, t.username), h("span", { class: "tag" }, t.kind), h("span", { class: "tag" }, st[t.status])))
      : h("p", { class: "muted" }, "Обращений нет."));
  },

  async polls(el) {
    const d = await api.get("/api/polls").catch(() => ({ polls: [] }));
    const q = h("input", { placeholder: "Вопрос", maxlength: 150 });
    const opts = h("textarea", { placeholder: "Варианты, каждый с новой строки (2-8)" });
    const out = h("div");
    put(el, h("div", { class: "card" }, h("h3", {}, "Новый опрос"), q, h("div", {}, opts), out,
      h("p", {}, h("button", { onclick: async () => {
        try {
          await api.post("/api/admin/polls", { question: q.value, options: opts.value.split("\n") });
          show("polls");
        } catch (e) { put(out, note(e.message, "bad")); } } }, "Создать"))),
      d.polls.map((p) => h("div", { class: "card row" }, h("span", {}, p.question), h("span", { class: "tag" }, p.active ? "идёт" : "закрыт"),
        p.active ? h("button", { class: "small ghost", onclick: async () => { await api.post("/api/admin/polls/" + p.id + "/close"); show("polls"); } }, "Закрыть") : null)));
  },

  async shop(el) {
    const out = h("div");
    const f = (ph, o) => h("input", Object.assign({ placeholder: ph }, o || {}));
    const pt = f("Название"), pp = f("Цена", { type: "number" }), pc = f("Цвет #rrggbb", { value: "#b3261e" });
    const gt = f("Название"), ge = iconSelect("blossom"), gp = f("Цена", { type: "number" });
    const send = (path, data) => async () => {
      try { await api.post(path, data()); put(out, note("Добавлено", "good")); } catch (e) { put(out, note(e.message, "bad")); }
    };
    put(el, out,
      h("div", { class: "card" }, h("h3", {}, "Новый префикс"), h("div", { class: "row" }, pt, pp, pc,
        h("button", { onclick: send("/api/admin/shop/prefix", () => ({ title: pt.value, price: parseInt(pp.value, 10), color: pc.value })) }, "Добавить"))),
      h("div", { class: "card" }, h("h3", {}, "Новый подарок"), h("div", { class: "row" }, gt, ge, gp,
        h("button", { onclick: send("/api/admin/shop/gift", () => ({ title: gt.value, emoji: ge.value, price: parseInt(gp.value, 10) })) }, "Добавить"))));
  },

  async chat(el) {
    const d = await api.get("/api/admin/chat");
    put(el, h("div", { class: "card" }, d.messages.slice().reverse().map((m) => h("div", { class: "row" },
      h("span", { class: "muted" }, fmtTime(m.ts)), h("b", {}, m.user), h("span", {}, m.text),
      h("button", { class: "small ghost", onclick: async () => { await api.post("/api/admin/chat/" + m.id + "/delete"); show("chat"); } }, "Удалить")))));
  },
};


VIEWS.reports = async (el) => {
  const d = await api.get("/api/admin/reports");
  const act = (r, a) => async () => {
    try { await api.post("/api/admin/reports/" + r.id + "/" + a); toast("Готово", "good"); show("reports"); } catch (e) { toast(e.message, "bad"); }
  };
  put(el, d.items.length ? d.items.map((r) => h("div", { class: "card" },
    h("div", { class: "row sp" }, h("div", { class: "row" }, h("span", { class: "tag red" }, ({ chat: "сообщение", dm: "личное", photo: "фото", video: "видео", story: "история" })[r.kind] || r.kind),
      r.hidden ? h("span", { class: "tag" }, "скрыто автоматически") : null, h("b", {}, r.author || "?")),
      h("span", { class: "muted" }, "жалоб: " + r.reporters.length)),
    r.url ? h("p", {}, r.media === "video" ? h("video", { src: r.url, controls: "", class: "thumb" }) : h("img", { src: r.url, alt: "", class: "thumb" })) : null,
    r.text ? h("p", { class: "quote" }, r.text) : null,
    h("div", { class: "muted" }, [...new Set(r.reasons)].join(", ") + " · пожаловались: " + r.reporters.join(", ")),
    h("div", { class: "row top-gap" },
      h("button", { class: "ghost small", onclick: act(r, "dismiss") }, "Всё в порядке"),
      h("button", { class: "small", onclick: act(r, "delete") }, "Удалить"),
      h("button", { class: "small", onclick: act(r, "mute") }, "Удалить и мут на час"),
      h("button", { class: "small danger-fill", onclick: async () => { if (await askConfirm("Удалить и заблокировать " + r.author + "?", "Заблокировать", true)) act(r, "ban")(); } }, "Удалить и бан"))))
    : h("div", { class: "empty" }, "Жалоб нет. Всё спокойно."),
    h("h2", {}, "Последние действия"),
    d.log.length ? h("div", { class: "card scroll" }, h("table", {}, d.log.map((x) => h("tr", {}, h("td", {}, fmtTime(x.ts)), h("td", {}, x.admin), h("td", {}, x.action))))) : h("p", { class: "muted" }, "Пока пусто."));
};

VIEWS.rooms = async (el) => {
  const d = await api.get("/api/admin/rooms");
  put(el, h("h2", {}, "Каналы и закрытые чаты"),
    d.items.length ? d.items.map((r) => h("div", { class: "card row sp" },
      h("div", { class: "grow" }, h("b", {}, r.name), h("div", { class: "muted" }, (r.kind === "channel" ? "Канал" : "Закрытый чат") + " · " + r.members + " участн. · автор " + r.owner + (r.about ? " · " + r.about : ""))),
      h("button", { class: "danger-fill small", onclick: async () => { if (confirm("Удалить «" + r.name + "» со всеми сообщениями?")) { await api.call("DELETE", "/api/rooms/" + r.id); show("rooms"); } } }, "Удалить")))
      : h("p", { class: "muted" }, "Пока нет ни одного канала."));
};

VIEWS.words = async (el) => {
  const d = await api.get("/api/admin/stopwords");
  const box = h("textarea", { placeholder: "По одному слову или началу слова в строке", maxlength: 6000 });
  box.value = d.words.join("\n");
  put(el, h("div", { class: "card" }, h("h3", {}, "Запрещённые слова"),
    h("p", { class: "muted" }, "Сообщения и подписи с такими словами не публикуются, а три нарушения за 10 минут дают автоматический мут. Слово совпадает с началом слова: «кактус» поймает и «кактусы». Минимум 3 буквы. Мат и ссылки блокируются всегда."),
    box, h("p", {}, h("button", { onclick: async () => {
      try { const r = await api.post("/api/admin/stopwords", { words: box.value.split("\n") }); box.value = r.words.join("\n"); toast("Сохранено: " + r.words.length, "good"); }
      catch (e) { toast(e.message, "bad"); }
    } }, "Сохранить"))),
    h("p", { class: "muted" }, "Встроено " + d.base.length + " основ, их не видно и нельзя убрать."));
};

VIEWS.backup = async (el) => {
  put(el, h("div", { class: "card" }, h("h3", {}, "Резервная копия"),
    h("p", { class: "muted" }, "Архив с базой (аккаунты, монеты, чат в зашифрованном виде) и всеми фото. Ключ шифрования HIN_SECRET в архив не входит: храните его отдельно. Делайте копию раз в неделю и перед обновлением."),
    h("button", { onclick: async () => {
      try {
        const r = await fetch("/api/admin/backup", { headers: { Authorization: "Bearer " + api.token } });
        if (!r.ok) throw new Error("Не удалось скачать копию");
        const a = h("a", { href: URL.createObjectURL(await r.blob()), download: "hin-backup-" + new Date().toISOString().slice(0, 10) + ".zip" });
        document.body.append(a); a.click(); a.remove(); toast("Копия скачана", "good");
      } catch (e) { toast(e.message, "bad"); }
    } }, "Скачать копию")));
};

async function thread(el, id) {
  const t = await api.get("/api/admin/tickets/" + id);
  const reply = h("textarea", { maxlength: 2000 });
  const out = h("div");
  put(el, h("button", { class: "ghost small", onclick: () => show("tickets") }, "← Назад"), h("h2", {}, t.subject),
    h("div", { class: "thread" }, t.messages.map((m) => h("div", { class: "b" + (m.from_admin ? " adm" : "") },
      h("div", { class: "muted" }, (m.from_admin ? "Вы" : "Пользователь") + " · " + fmtTime(m.ts)), m.body))),
    reply, out, h("div", { class: "row" },
      h("button", { onclick: async () => { try { await api.post("/api/admin/tickets/" + id + "/reply", { body: reply.value }); thread(el, id); } catch (e) { put(out, note(e.message, "bad")); } } }, "Ответить"),
      h("button", { class: "ghost", onclick: async () => { await api.post("/api/admin/tickets/" + id + "/close"); show("tickets"); } }, "Закрыть обращение")));
}

if (api.token) shell(); else login();


// ---------------------------------------------------------------- магазин: правка существующего

const shopCreate = VIEWS.shop;
VIEWS.shop = async (el) => {
  const holder = h("div");
  await shopCreate(holder);
  const d = await api.get("/api/admin/shop");
  const out = h("div");
  const save = async (path, data) => {
    try { await api.post(path, data); toast("Сохранено", "good"); show("shop"); } catch (e) { put(out, note(e.message, "bad")); }
  };
  const prefixRow = (p) => {
    const t = h("input", { value: p.title, maxlength: 24 }), pr = h("input", { type: "number", value: p.price, min: 0 }), c = h("input", { value: p.color, maxlength: 7 });
    const hid = h("input", { type: "checkbox" }); hid.checked = !!p.hidden;
    return h("div", { class: "row" }, t, pr, c, h("label", { class: "chk" }, hid, "скрыт"),
      h("button", { class: "small", onclick: () => save("/api/admin/shop/prefix/" + p.id, { title: t.value, price: +pr.value, color: c.value, hidden: hid.checked }) }, "Сохранить"));
  };
  const giftRow = (x) => {
    const t = h("input", { value: x.title, maxlength: 30 }), e = iconSelect(x.emoji), pr = h("input", { type: "number", value: x.price, min: 0 });
    const hid = h("input", { type: "checkbox" }); hid.checked = !!x.hidden;
    return h("div", { class: "row" }, e, t, pr, h("label", { class: "chk" }, hid, "скрыт"),
      h("button", { class: "small", onclick: () => save("/api/admin/shop/gift/" + x.id, { title: t.value, emoji: e.value, price: +pr.value, hidden: hid.checked }) }, "Сохранить"));
  };
  put(el, holder, out, h("div", { class: "card" }, h("h3", {}, "Префиксы"), d.prefixes.map(prefixRow)),
    h("div", { class: "card" }, h("h3", {}, "Подарки"), d.gifts.map(giftRow)));
};

// ---------------------------------------------------------------- контент: викторина, тексты, числа

VIEWS.content = async (el) => {
  const [quiz, pages, nums, facts] = await Promise.all([api.get("/api/admin/quiz"), api.get("/api/admin/pages"), api.get("/api/admin/numbers"), api.get("/api/admin/facts")]);
  const out = h("div");
  const guard = (fn) => async () => { try { await fn(); } catch (e) { put(out, note(e.message, "bad")); } };

  const numField = (k, label) => { const i = h("input", { type: "number", min: 0, max: 100000, value: nums[k] }); return [h("label", {}, label), i, () => [k, +i.value]]; };
  const nf = [numField("start_coins", "Монет при регистрации"), numField("bonus_base", "Ежедневный бонус (плюс серия до 7 дней)"), numField("quiz_reward", "Монет за правильный ответ в викторине"), numField("price_premium", "Цена премиума на 30 дней (монет)"), numField("price_react_pack", "Цена премиум-реакций отдельно"), numField("price_pack_matsuri", "Цена стикеров «Мацури» отдельно"),
    numField("coin_kop", "Цена одной монеты в копейках (для курса)"),
    numField("price_premium", "Премиум: монет за месяц"), numField("price_pro", "Про: монет за месяц"),
    numField("disc_3", "Скидка за 3 месяца, %"), numField("disc_12", "Скидка за 12 месяцев, %"),
    numField("ref_bonus", "Бонус за приглашение, монет каждому"), numField("ref_max", "Сколько друзей можно пригласить")];

  const qCard = (q) => {
    const qi = h("input", { value: q ? q.q : "", maxlength: 200, placeholder: "Вопрос" });
    const oi = h("textarea", { placeholder: "Варианты, каждый с новой строки" }); oi.value = q ? q.o.join("\n") : "";
    const ai = h("input", { type: "number", min: 1, max: 6, value: q ? q.a + 1 : 1 });
    return h("div", { class: "card" }, qi, oi, h("div", { class: "row" }, h("span", { class: "muted" }, "Номер правильного ответа"), ai,
      h("button", { class: "small", onclick: guard(async () => {
        await api.post("/api/admin/quiz", { id: q ? q.id : undefined, q: qi.value, o: oi.value.split("\n"), a: +ai.value - 1 });
        toast("Сохранено", "good"); show("content");
      }) }, q ? "Сохранить" : "Добавить"),
      q ? h("button", { class: "small danger", onclick: guard(async () => { await api.post("/api/admin/quiz/" + q.id + "/delete"); show("content"); }) }, "Удалить") : null));
  };

  const factsBox = h("textarea", { class: "tall" }); factsBox.value = facts.text;
  const info = h("textarea", { class: "tall" }); info.value = pages.info;
  const care = h("textarea", { class: "tall" }); care.value = pages.care;

  put(el, out,
    h("div", { class: "card" }, h("h3", {}, "Числа"), nf.map(([l, i]) => [l, i]),
      h("p", {}, h("button", { onclick: guard(async () => {
        await api.post("/api/admin/numbers", Object.fromEntries(nf.map((x) => x[2]())));
        toast("Сохранено", "good");
      }) }, "Сохранить числа"))),
    h("h2", {}, "Викторина (" + quiz.items.length + ")"), qCard(null), quiz.items.map(qCard),
    h("h2", {}, "Раздел «О породе»"),
    h("p", { class: "muted" }, "Заголовок раздела начинается с «# », абзацы разделяются пустой строкой, пункты списка начинаются с «- »."),
    h("div", { class: "card" }, info),
    h("h2", {}, "Раздел «Уход»"), h("div", { class: "card" }, care),
    h("h2", {}, "Факты дня"), h("p", { class: "muted" }, "Каждый факт с новой строки. Каждый день на главной показывается следующий."),
    h("div", { class: "card" }, factsBox),
    h("p", { class: "row" }, h("button", { onclick: guard(async () => {
      await api.post("/api/admin/pages", { info: info.value, care: care.value }); await api.post("/api/admin/facts", { text: factsBox.value }); toast("Тексты сохранены", "good");
    }) }, "Сохранить тексты"), h("button", { class: "ghost", onclick: guard(async () => {
      await api.post("/api/admin/pages/reset"); toast("Тексты возвращены", "good"); show("content");
    }) }, "Вернуть исходные")));
};


// ---------------------------------------------------------------- подписки и промокоды

VIEWS.subs = async (el) => {
  const s = await api.get("/api/admin/subs");
  const out = h("div");
  const guard = (fn) => async () => { try { await fn(); } catch (e) { put(out, note(e.message, "bad")); } };
  const date = (ts) => ts ? new Date(ts * 1000).toLocaleDateString("ru-RU") : "без срока";
  const stat = (n, label) => h("div", { class: "card" }, h("div", { class: "stat" }, String(n)), h("div", { class: "muted" }, label));
  const code = h("input", { maxlength: 24, placeholder: "Код (пусто: придумается сам)", autocapitalize: "characters" });
  const kind = h("select", {}, Object.entries(s.kinds).map(([k, v]) => h("option", { value: k }, v)));
  const amount = h("input", { type: "number", min: 1, max: 100000, value: 50, "aria-label": "Количество" });
  const uses = h("input", { type: "number", min: 0, max: 100000, value: 0, "aria-label": "Сколько раз можно использовать" });
  const days = h("input", { type: "number", min: 0, max: 3650, value: 0, "aria-label": "Срок действия в днях" });
  put(el, out,
    h("div", { class: "grid" }, stat(s.premium, "Премиум сейчас"), stat(s.pro, "Про сейчас"), stat(s.auto, "С автопродлением"), stat(s.referrals, "Пришли по приглашению"),
      stat(s.spent30.toLocaleString("ru-RU"), "Монет на подписки за 30 дней (около " + s.spent30_rub.toLocaleString("ru-RU") + " ₽)")),
    h("p", { class: "muted" }, "Цены, скидки и бонус за приглашение меняются на вкладке «Контент», блок «Числа»."),
    h("h2", {}, "Новый промокод"),
    h("div", { class: "card" }, h("label", {}, "Код"), code, h("label", {}, "Что даёт"), kind, h("label", {}, "Сколько (монет или дней)"), amount,
      h("label", {}, "Сколько раз можно использовать (0 без ограничения)"), uses, h("label", {}, "Действует дней (0 без срока)"), days,
      h("p", {}, h("button", { onclick: guard(async () => {
        const r = await api.post("/api/admin/promos", { action: "create", code: code.value, kind: kind.value, amount: +amount.value, max_uses: +uses.value, days: +days.value });
        toast("Создан код " + r.code, "good"); show("subs");
      }) }, "Создать"))),
    h("h2", {}, "Промокоды (" + s.promos.length + ")"),
    s.promos.length ? s.promos.map((p) => h("div", { class: "card row sp" },
      h("div", { class: "grow" }, h("b", {}, p.code), h("div", { class: "muted" }, s.kinds[p.kind] + ": " + p.amount + " · использовано " + p.used + (p.max_uses ? " из " + p.max_uses : "") + " · до " + date(p.expires) + (p.active ? "" : " · выключен"))),
      h("button", { class: "small ghost", onclick: guard(async () => { await api.post("/api/admin/promos", { action: "toggle", code: p.code }); show("subs"); }) }, p.active ? "Выключить" : "Включить"),
      h("button", { class: "small danger", onclick: guard(async () => { await api.post("/api/admin/promos", { action: "delete", code: p.code }); show("subs"); }) }, "Удалить")))
      : h("p", { class: "muted" }, "Промокодов пока нет."),
    h("h2", {}, "Подписчики (" + s.subscribers.length + ")"),
    s.subscribers.length ? h("div", { class: "card" }, s.subscribers.map((u) => h("div", { class: "row sp hist" },
      h("span", {}, h("b", {}, u.username), " · " + (u.kind === "pro" ? "Про" : "Премиум")), h("span", { class: "muted" }, "до " + date(u.until) + (u.auto ? " · автопродление" : "")))))
      : h("p", { class: "muted" }, "Активных подписок нет."));
};
