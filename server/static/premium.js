// Премиум (свой значок, видео, каналы), курс монет и каналы с закрытыми чатами.

const BADGE_ICON_NAMES = { crown: "Корона", star: "Звезда", paw: "Лапка", blossom: "Цветок", flame: "Огонь", gem: "Кристалл", heart: "Сердце", leaf: "Лист" };

const MONTHS_WORD = { 1: "1 месяц", 3: "3 месяца", 12: "12 месяцев" };
const fmtDate = (ts) => new Date(ts * 1000).toLocaleDateString("ru-RU");

async function pagePremium() {
  if (!me) return needLogin();
  let months = 3;
  async function draw() {
    const [d, s] = await Promise.all([api.get("/api/perks"), api.get("/api/subs/plans")]);
    await loadMe();
    const prem = d.perks.find((p) => p.id === "premium");
    const others = d.perks.filter((p) => p.id !== "premium" && p.id !== "pro");
    const buyPerk = (p) => h("button", { onclick: async () => {
      try { await api.post("/api/perks/" + p.id + "/buy"); await loadMe(); toast("Готово", "good"); draw(); } catch (e) { toast(e.message, "bad"); }
    } }, "Купить за " + p.price + " монет");
    const perksList = [
      ["badge", "Свой значок", "Текст, цвет и иконка. Его видят все рядом с вашим именем."],
      ["video", "Видео", "Публикация видео в галерее и в ленте."],
      ["image", "Истории", "До 20 историй в сутки, с «Про» до 100."],
      ["channel", "Каналы", "Свой канал: пишете вы, читают все."],
      ["lock", "Закрытые чаты", "Вход по коду, только для своих."],
      ["smile", "Реакции и стикеры", "Редкие реакции и набор «Мацури»."],
    ];
    const activeAny = s.plans.some((p) => p.until);
    const hero = h("div", { class: "prem-hero" },
      h("div", { class: "prem-crown" }, ico("crown", 72)),
      h("div", { class: "grow" }, h("h1", {}, "Подписка"),
        h("p", {}, "Личные сообщения, общий чат и фото остаются бесплатными для всех. Подписка добавляет значок, видео, каналы и многое другое."),
        activeAny ? h("p", { class: "tag" }, s.plans.filter((p) => p.until).map((p) => p.title + " до " + fmtDate(p.until)).join(" · ")) : null,
        h("span", { class: "tag" }, ico("coin", 16), " ", s.coins + " монет"), " ", h("a", { class: "btn ghost", href: "#/donate" }, "Пополнить"), " ", h("a", { class: "btn ghost", href: "#/rates" }, "Курс монет")));

    const periodBar = h("div", { class: "chips periods", role: "radiogroup", "aria-label": "Срок подписки" },
      [1, 3, 12].map((m) => {
        const sav = s.plans[0].periods.find((x) => x.months === m);
        return h("button", { class: "chip" + (m === months ? " on" : ""), role: "radio", "aria-checked": String(m === months), onclick: () => { months = m; draw(); } },
          MONTHS_WORD[m], m > 1 ? h("small", { class: "save" }, " −" + (m === 3 ? 10 : 25) + "%") : null);
      }));

    const planCard = (p) => {
      const per = p.periods.find((x) => x.months === months);
      const gift = () => giftDialog(p, per, draw);
      return h("div", { class: "card plan" + (p.id === "pro" ? " pro" : "") },
        p.id === "pro" ? h("span", { class: "plan-flag" }, "Максимум") : null,
        h("div", { class: "plan-ic" }, ico(p.icon, 40)),
        h("h2", {}, p.title),
        h("div", { class: "price" }, ico("coin", 28), " ", h("b", {}, per.price.toLocaleString("ru-RU")), h("span", { class: "muted" }, " за " + MONTHS_WORD[months])),
        h("div", { class: "muted" }, "примерно " + per.rub.toLocaleString("ru-RU") + " ₽" + (per.save ? ", экономия " + per.save.toLocaleString("ru-RU") + " монет" : "")),
        h("ul", { class: "ticks" }, p.features.map((f) => h("li", {}, icon("check"), f))),
        p.until ? h("p", { class: "tag" }, "активна до " + fmtDate(p.until)) : null,
        h("div", { class: "row" },
          h("button", { onclick: async () => {
            try { await api.post("/api/subs/buy", { plan: p.id, months }); await loadMe(); toast("Подписка оформлена", "good"); draw(); }
            catch (e) { toast(e.message, "bad"); if (e.status === 402) location.hash = "#/donate"; }
          } }, p.until ? "Продлить" : "Оформить"),
          h("button", { class: "ghost", onclick: gift }, "Подарить")));
    };

    const auto = s.sub ? h("label", { class: "card chk-row" },
      h("input", { type: "checkbox", checked: !!s.sub.auto, onchange: async (e) => {
        try { await api.post("/api/subs/auto", { on: e.target.checked }); toast(e.target.checked ? "Автопродление включено" : "Автопродление выключено", "good"); draw(); }
        catch (er) { toast(er.message, "bad"); e.target.checked = !e.target.checked; }
      } }),
      h("span", {}, h("b", {}, "Автопродление"), h("span", { class: "muted" }, " Подписка «" + (s.sub.plan === "pro" ? "Про" : "Премиум") + "» продлится сама за час до конца на " + MONTHS_WORD[s.sub.months] + ", если хватит монет."))) : null;

    const promo = h("input", { maxlength: 24, placeholder: "Промокод", autocapitalize: "characters", "aria-label": "Промокод" });
    const promoOut = h("div");
    const promoCard = h("div", { class: "card" }, h("h3", {}, "Промокод"),
      h("div", { class: "row nowrap" }, promo, h("button", { onclick: async () => {
        try {
          const r = await api.post("/api/subs/promo", { code: promo.value });
          await loadMe(); toast("Промокод применён", "good");
          put(promoOut, note(r.kind === "coins" ? "Начислено " + r.amount + " монет" : "Подписка продлена на " + r.amount + " дн.", "good")); promo.value = "";
          setTimeout(draw, 900);
        } catch (e) { put(promoOut, note(e.message, "bad")); }
      } }, "Применить")), promoOut);

    const link = location.origin + "/?ref=" + s.ref.code;
    const refCard = h("div", { class: "card" }, h("h3", {}, "Пригласите друзей"),
      h("p", { class: "muted" }, "Когда друг зарегистрируется по вашему коду, вы оба получите по " + s.ref.bonus + " монет. Приглашено: " + s.ref.count + " из " + s.ref.max + "."),
      h("div", { class: "row nowrap" }, h("input", { readonly: true, value: s.ref.code, "aria-label": "Ваш код приглашения" }),
        h("button", { class: "ghost", onclick: () => { navigator.clipboard && navigator.clipboard.writeText(link); toast("Ссылка скопирована", "good"); } }, icon("copy"), "Ссылка"),
        navigator.share ? h("button", { class: "ghost", onclick: () => navigator.share({ title: "Хин-мир", text: "Заходи в Хин-мир, получишь монеты по моему коду " + s.ref.code, url: link }).catch(() => {}) }, "Поделиться") : null));

    const hist = s.history.length ? h("div", { class: "card" }, h("h3", {}, "История подписок и бонусов"),
      s.history.map((x) => h("div", { class: "row sp hist" }, h("span", {}, x.reason), h("span", { class: "muted" }, (x.delta ? (x.delta > 0 ? "+" : "") + x.delta + " · " : "") + new Date(x.ts * 1000).toLocaleDateString("ru-RU"))))) : null;

    const editor = prem.owned || (me && me.is_admin) ? badgeEditor(d, draw) : h("div", { class: "card" }, h("h3", {}, "Ваш значок"), h("p", { class: "muted" }, "С подпиской здесь появится редактор значка. Пример того, как он выглядит:"),
      prefixTag({ title: "Хин-фан", color: "#d2382b", icon: "crown" }));
    put(view, hero, periodBar,
      h("div", { class: "plans" }, s.plans.map(planCard)),
      auto,
      h("div", { class: "perk-grid" }, perksList.map(([ic, a, b]) => h("div", { class: "card perk" }, h("span", { class: "tile-ic" }, icon(ic)), h("b", {}, a), h("span", { class: "muted" }, b)))),
      h("div", { class: "two" }, promoCard, refCard),
      editor, hist,
      others.length ? [h("h2", {}, "Отдельные покупки"), h("p", { class: "muted" }, "Входят в подписку. Если она не нужна, их можно купить навсегда."),
        h("div", { class: "grid" }, others.map((p) => h("div", { class: "card item" }, h("div", { class: "big" }, ico(p.emoji, 56, p.emoji === "lantern" ? "stk" : "ico")), h("h3", {}, p.title), h("p", { class: "muted" }, p.desc),
          p.owned ? h("p", { class: "tag" }, "куплено навсегда") : buyPerk(p))))] : null);
  }
  await draw();
}

function giftDialog(plan, per, onDone) {
  const who = h("input", { maxlength: 20, placeholder: "Имя получателя", autocapitalize: "none", "aria-label": "Имя получателя" });
  const out = h("div");
  const close = sheet(h("h3", {}, "Подарить подписку"),
    h("p", { class: "muted" }, plan.title + ", " + MONTHS_WORD[per.months] + ": " + per.price + " монет. Получатель увидит подарок в истории."),
    h("label", {}, "Кому"), who, out,
    h("div", { class: "row end top-gap" }, h("button", { class: "ghost", onclick: () => close() }, "Отмена"),
      h("button", { onclick: async () => {
        try { await api.post("/api/subs/gift", { plan: plan.id, months: per.months, username: who.value }); close(); await loadMe(); toast("Подарок отправлен", "good"); onDone(); }
        catch (e) { put(out, note(e.message, "bad")); }
      } }, "Подарить")));
}

function badgeEditor(d, redraw) {
  const cur = d.badge || {};
  let color = cur.color || d.badge_colors[0], icon_ = cur.icon || "crown";
  const text = h("input", { maxlength: 12, value: cur.text || "Премиум", "aria-label": "Название значка" });
  const preview = h("div", { class: "badge-prev" });
  const colors = h("div", { class: "swatches", role: "radiogroup", "aria-label": "Цвет" });
  const icons = h("div", { class: "avpick", role: "radiogroup", "aria-label": "Иконка" });
  const out = h("div");
  const draw = () => {
    put(preview, prefixTag({ title: text.value || "Значок", color, icon: icon_ }), h("span", { class: "muted" }, " так вас увидят в чатах"));
    put(colors, d.badge_colors.map((c) => { const b = h("button", { type: "button", class: "sw" + (c === color ? " on" : ""), role: "radio", "aria-checked": String(c === color), "aria-label": c, onclick: () => { color = c; draw(); } }); b.style.background = c; return b; }));
    put(icons, d.badge_icons.map((n) => h("button", { type: "button", class: "ghost" + (n === icon_ ? " on" : ""), role: "radio", "aria-checked": String(n === icon_), title: BADGE_ICON_NAMES[n] || n, onclick: () => { icon_ = n; draw(); } }, ico(n, 28))));
  };
  text.addEventListener("input", draw);
  draw();
  return h("div", { class: "card" }, h("h3", {}, "Ваш значок"), preview,
    h("label", {}, "Название (2-12 знаков)"), text, h("label", {}, "Цвет"), colors, h("label", {}, "Иконка"), icons, out,
    h("p", {}, h("button", { onclick: async () => {
      try { await api.post("/api/premium/badge", { text: text.value, color, icon: icon_ }); await loadMe(); toast("Значок сохранён", "good"); redraw(); }
      catch (e) { put(out, note(e.message, "bad")); }
    } }, "Сохранить значок")));
}

// ---------------------------------------------------------------- курс монет

async function pageRates() {
  const r = await api.get("/api/rates");
  const coins = h("input", { type: "number", min: "0", step: "any", inputmode: "decimal", "aria-label": "Монеты", value: "100" });
  const rubI = h("input", { type: "number", min: "0", step: "any", inputmode: "decimal", "aria-label": "Рубли" });
  const stars = h("input", { type: "number", min: "0", step: "any", inputmode: "decimal", "aria-label": "Звёзды Telegram" });
  const fmt = (x) => String(Math.round(x * 100) / 100);
  const apply = (c) => { coins.value = fmt(c); rubI.value = fmt(c * r.coin_rub); stars.value = fmt(c * r.coin_stars); };
  coins.addEventListener("input", () => apply(Number(coins.value) || 0));
  rubI.addEventListener("input", () => apply((Number(rubI.value) || 0) / r.coin_rub));
  stars.addEventListener("input", () => apply((Number(stars.value) || 0) / r.coin_stars));
  apply(100);
  put(view, h("h1", {}, "Курс монет"),
    h("p", { class: "muted" }, "Введите число в любом поле, остальные пересчитаются."),
    h("div", { class: "card rate" },
      h("label", {}, ico("coin", 18), " Монеты"), coins,
      h("div", { class: "swap" }, icon("exchange")),
      h("label", {}, "Рубли"), rubI,
      h("label", {}, ico("tg_star", 18), " Звёзды Telegram"), stars),
    h("p", { class: "muted" }, "1 монета = " + r.coin_rub.toLocaleString("ru-RU") + " ₽ = " + r.coin_stars.toLocaleString("ru-RU") + " звезды (по самому выгодному пакету). Курс выставляет администратор."),
    h("h2", {}, "Пакеты звёзд"),
    h("div", { class: "grid" }, r.packs.map((p) => h("div", { class: "card item" }, h("div", { class: "big" }, ico("coin", 48)), h("b", {}, p.coins + " монет"),
      h("div", { class: "muted" }, p.stars + " звёзд · " + p.rub.toLocaleString("ru-RU") + " ₽")))),
    h("p", {}, h("a", { class: "btn", href: "#/donate" }, "Пополнить"), " ", h("a", { class: "btn ghost", href: "#/premium" }, "Премиум")));
}

// ---------------------------------------------------------------- каналы и закрытые чаты

function createRoomDialog(onDone) {
  let kind = "channel";
  const name = h("input", { maxlength: 30, placeholder: "Название (от 3 знаков)" });
  const about = h("input", { maxlength: 140, placeholder: "Описание (необязательно)" });
  const out = h("div");
  const types = h("div", { class: "chips" });
  const drawT = () => put(types,
    h("button", { class: "chip" + (kind === "channel" ? " on" : ""), onclick: () => { kind = "channel"; drawT(); } }, icon("channel"), "Канал"),
    h("button", { class: "chip" + (kind === "private" ? " on" : ""), onclick: () => { kind = "private"; drawT(); } }, icon("lock"), "Закрытый чат"));
  drawT();
  const close = sheet(h("h3", {}, "Новый чат"), types,
    h("p", { class: "muted" }, "Канал виден всем, пишете в нём только вы. В закрытый чат входят по коду, пишут все участники."),
    h("label", {}, "Название"), name, h("label", {}, "Описание"), about, out,
    h("div", { class: "row end top-gap" }, h("button", { class: "ghost", onclick: () => close() }, "Отмена"),
      h("button", { onclick: async () => {
        try { const r = await api.post("/api/rooms", { kind, name: name.value, about: about.value }); close(); toast(r.code ? "Код для входа: " + r.code : "Канал создан", "good"); onDone(r.id); }
        catch (e) { put(out, note(e.message, "bad")); if (e.status === 402) put(out, note(e.message, "bad"), h("a", { class: "btn small", href: "#/premium", onclick: () => close() }, "Получить премиум")); }
      } }, "Создать")));
}

function joinRoomDialog(onDone) {
  const code = h("input", { maxlength: 12, placeholder: "Код приглашения", autocapitalize: "characters" });
  const out = h("div");
  const close = sheet(h("h3", {}, "Войти по коду"), code, out,
    h("div", { class: "row end top-gap" }, h("button", { class: "ghost", onclick: () => close() }, "Отмена"),
      h("button", { onclick: async () => {
        try { const r = await api.post("/api/rooms/join", { code: code.value }); close(); onDone(r.id); } catch (e) { put(out, note(e.message, "bad")); }
      } }, "Войти")));
}

async function roomChat(pane, rid) {
  const box = h("div", { class: "chat" });
  const headBox = h("div", { class: "tg-top" });
  const footBox = h("div");
  let last = 0, day = "", can = null, info = null;
  const comp = composer(async (text) => {
    try { await api.post("/api/rooms/" + rid + "/messages", { text }); await pull(); box.scrollTop = box.scrollHeight; } catch (e) { toast(e.message, "bad"); }
  }, "Сообщение", true);
  const opts = { names: true, kind: "room", menu: (m, mine) => messageMenu(m, mine, opts) };
  async function pull(first) {
    let d;
    try { d = await api.get("/api/rooms/" + rid + "/messages?after=" + last); }
    catch (e) { if (first) put(pane, note(e.message, "bad"), h("p", {}, h("a", { class: "btn ghost", href: "#/chats" }, "К списку чатов"))); return; }
    info = d.room;
    put(headBox, h("a", { class: "back", href: "#/chats", "aria-label": "К списку чатов" }, icon("back")), h("span", { class: "av emo" }, icon(info.kind === "channel" ? "channel" : "lock")),
      h("div", { class: "grow" }, h("b", {}, info.name), h("div", { class: "muted clip" }, (info.kind === "channel" ? "Канал" : "Закрытый чат") + " · " + info.members + " участн." + (info.about ? " · " + info.about : ""))),
      info.code ? h("button", { class: "ghost small", title: "Скопировать код", onclick: () => { navigator.clipboard && navigator.clipboard.writeText(info.code); toast("Код " + info.code + " скопирован"); } }, icon("copy"), info.code) : null,
      info.mine_room || (me && me.is_admin)
        ? h("button", { class: "ghost round", "aria-label": "Удалить", title: "Удалить", onclick: async () => { if (await askConfirm("Удалить «" + info.name + "» со всеми сообщениями?", "Удалить", true)) { try { await api.call("DELETE", "/api/rooms/" + rid); location.hash = "#/chats"; } catch (e) { toast(e.message, "bad"); } } } }, icon("trash"))
        : h("button", { class: "ghost round", "aria-label": "Выйти", title: "Выйти", onclick: async () => { if (await askConfirm("Выйти из «" + info.name + "»?", "Выйти")) { try { await api.post("/api/rooms/" + rid + "/leave"); location.hash = "#/chats"; } catch (e) { toast(e.message, "bad"); } } } }, icon("out")));
    const stick = first || box.scrollTop + box.clientHeight >= box.scrollHeight - 80;
    box.querySelector(".empty")?.remove();
    for (const m of d.items) {
      last = Math.max(last, m.id);
      const dl = dayLabel(m.ts);
      if (dl !== day) { day = dl; box.append(h("div", { class: "day" }, dl)); }
      box.append(bubble(m, m.mine, opts));
    }
    if (d.items.length && stick) box.scrollTop = box.scrollHeight;
    if (can !== d.can_post) { can = d.can_post; put(footBox, can ? comp.el : h("div", { class: "note-ro" }, icon("lock"), info.kind === "channel" ? "В канале пишет только владелец" : "Писать сейчас нельзя")); }
  }
  put(pane, headBox, box, footBox);
  await pull(true);
  if (!last) box.append(h("div", { class: "empty" }, "Сообщений пока нет."));
  chatTimers.push(setInterval(pull, 3000));
}

async function channelCatalog(pane) {
  const out = h("div");
  const q = h("input", { placeholder: "Найти канал", maxlength: 30, "aria-label": "Поиск каналов" });
  async function draw() {
    const d = await api.get("/api/rooms?q=" + encodeURIComponent(q.value.trim()));
    put(out, d.channels.length ? d.channels.map((c) => h("div", { class: "card row sp" }, h("div", { class: "grow" }, h("b", {}, c.name), h("div", { class: "muted" }, c.members + " участн. · " + (c.about || "без описания") + " · автор " + c.owner)),
      h("button", { class: "small", onclick: async () => { try { await api.post("/api/rooms/join", { id: c.id }); location.hash = "#/chats/room-" + c.id; } catch (e) { toast(e.message, "bad"); } } }, "Вступить")))
      : h("p", { class: "muted pad" }, "Каналов пока нет. Создайте свой с премиумом."));
  }
  q.addEventListener("input", () => { clearTimeout(q._t); q._t = setTimeout(draw, 250); });
  put(pane, h("div", { class: "tg-top" }, h("a", { class: "back", href: "#/chats", "aria-label": "К списку чатов" }, icon("back")), h("div", { class: "grow" }, h("b", {}, "Каталог каналов"))),
    h("div", { class: "chat pad" }, q, out));
  await draw();
}

(function () {
  const code = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "b", "a"];
  let pos = 0, taps = 0, tapTimer = 0;
  function petals(n) {
    const box = document.getElementById("petals") || document.body.appendChild(h("div", { id: "petals", "aria-hidden": "true" }));
    for (let i = 0; i < n; i++) {
      const p = h("i", { class: "petal" });
      p.style.left = Math.random() * 100 + "vw";
      p.style.setProperty("--dx", Math.round(Math.random() * 160 - 80) + "px");
      p.style.animationDuration = 4 + Math.random() * 4 + "s";
      p.style.animationDelay = Math.random() * 1.5 + "s";
      box.append(p);
      setTimeout(() => p.remove(), 9500);
    }
  }
  document.addEventListener("keydown", (e) => {
    if (/^(input|textarea|select)$/i.test((e.target.tagName || ""))) return;
    pos = e.key === code[pos] || e.key.toLowerCase() === code[pos] ? pos + 1 : e.key === code[0] ? 1 : 0;
    if (pos === code.length) { pos = 0; petals(80); toast("Сакура зацвела", "good"); }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest || !e.target.closest(".logo")) return;
    taps++; clearTimeout(tapTimer); tapTimer = setTimeout(() => { taps = 0; }, 1500);
    if (taps >= 5) { taps = 0; e.preventDefault(); petals(25); toast("Ван!"); }
  });
})();
