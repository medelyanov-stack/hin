// Личные сообщения, профиль питомца, ежедневный бонус и топ

function bonusCard(onDone) {
  if (!me) return null;
  const box = h("div", { class: "card bonus" });
  const draw = () => {
    if (me.bonus_ready) {
      put(box, h("div", {}, h("h3", {}, "Ежедневный бонус"),
        h("p", { class: "muted" }, "Заходите каждый день: серия увеличивает награду (до 10 монет). Сегодня: " + me.bonus_amount + ".")),
        h("button", { onclick: async () => {
          try {
            const r = await api.post("/api/bonus");
            toast("+" + r.amount + " монет, серия дней: " + r.streak, "good");
            await loadMe();
            draw();
            if (onDone) onDone();
          } catch (e) { toast(e.message, "bad"); }
        } }, "Забрать"));
    } else {
      put(box, h("div", {}, h("h3", {}, "Бонус получен"),
        h("p", { class: "muted" }, "Серия: " + me.streak + " дн. Следующий бонус будет доступен завтра.")));
    }
  };
  draw();
  return box;
}

function petCard(p) {
  const pet = p.pet || {};
  if (!pet.name && !pet.age && !pet.color) return null;
  return h("div", { class: "card pet" }, h("div", { class: "big" }, ico("paw", 56)),
    h("div", {}, h("h3", {}, pet.name || "Хин"),
      h("p", { class: "muted" }, [pet.age, pet.color].filter(Boolean).join(" · "))));
}

async function pageUser(name) {
  if (!me) return needLogin();
  const p = await api.get("/api/users/" + encodeURIComponent(name));
  const isMe = p.username === me.username;
  put(view, h("div", { class: "row sp" },
    h("h1", {}, prefixTag(p.prefix), p.username, p.donor ? h("span", { class: "tag" }, " покровитель") : null),
    h("span", { class: "tag " + (p.online ? "on" : "") }, p.online ? "в сети" : "была(а) " + (p.last_seen ? ago(p.last_seen) : "давно"))),
    p.bio ? h("p", {}, p.bio) : null,
    petCard(p),
    h("p", { class: "muted" }, "Лайков на фото: " + p.likes),
    isMe ? null : h("div", { class: "row" },
      h("a", { class: "btn", href: "#/chats/" + encodeURIComponent(p.username) }, icon("send"), "Написать"),
      h("button", { class: "ghost", onclick: async () => {
        const r = await api.post("/api/block/" + encodeURIComponent(p.username));
        toast(r.blocked ? "Пользователь заблокирован" : "Блокировка снята");
        pageUser(name);
      } }, p.blocked ? "Разблокировать" : "Заблокировать")),
    p.photos.length ? h("div", {}, h("h2", {}, "Фото"), h("div", { class: "grid" }, p.photos.map((x) =>
      h("div", { class: "card item" }, h("img", { src: x.url, alt: x.caption || "Фото хина", class: "thumb", loading: "lazy" }),
        x.caption ? h("div", { class: "muted" }, x.caption) : null)))) : null,
    p.gifts.length ? h("div", {}, h("h2", {}, "Подарки"), h("div", { class: "grid" }, p.gifts.map((g) =>
      h("div", { class: "card item" }, h("div", { class: "big" }, g.emoji), h("div", {}, g.title))))) : null);
}

async function pageTop() {
  if (!me) return needLogin();
  const d = await api.get("/api/top");
  put(view, h("h1", {}, "Лучшие хины"),
    h("h2", {}, "Фото недели"),
    d.photos.length ? h("div", { class: "grid" }, d.photos.map((x) => h("div", { class: "card item" },
      h("img", { src: x.url, alt: x.caption || "Фото хина", class: "thumb", loading: "lazy" }),
      h("div", {}, x.caption || "Без подписи"), h("div", { class: "muted" }, h("a", { href: "#/u/" + encodeURIComponent(x.user) }, x.user), " · ", icon("heart"), String(x.likes)))))
      : h("p", { class: "empty" }, "Лайков за неделю пока нет. Поставьте лайк любимому фото в галерее."),
    h("h2", {}, "Любимые авторы"),
    d.people.length ? h("ol", { class: "rank" }, d.people.map((x) => h("li", {},
      h("a", { href: "#/u/" + encodeURIComponent(x.user) }, prefixTag(x.prefix), x.user), h("span", { class: "muted" }, icon("heart"), String(x.likes)))))
      : h("p", { class: "muted" }, "Пока никого."));
}

async function pageProfileEdit(out) {
  const f = {
    bio: h("input", { maxlength: 200, value: me.bio || "", placeholder: "О себе" }),
    pet_name: h("input", { maxlength: 30, value: me.pet_name || "", placeholder: "Кличка" }),
    pet_age: h("input", { maxlength: 20, value: me.pet_age || "", placeholder: "Возраст" }),
    pet_color: h("input", { maxlength: 30, value: me.pet_color || "", placeholder: "Окрас" }),
  };
  const av = avatarPicker(me.avatar);
  return h("div", { class: "card" }, h("h3", {}, "Мой хин"), h("label", {}, "Аватар"), av.el,
    h("label", {}, "О себе"), f.bio, h("label", {}, "Кличка питомца"), f.pet_name,
    h("label", {}, "Возраст"), f.pet_age, h("label", {}, "Окрас"), f.pet_color,
    h("p", {}, h("button", { onclick: async () => {
      try {
        await api.post("/api/profile", Object.assign(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.value])), { avatar: av.value }));
        toast("Профиль сохранён", "good"); await loadMe();
      } catch (e) { put(out, note(e.message, "bad")); }
    } }, "Сохранить")));
}


async function securityCard() {
  const s = await api.get("/api/sessions");
  const out = h("div");
  const old = h("input", { type: "password", autocomplete: "current-password", placeholder: "Текущий пароль" });
  const nw = h("input", { type: "password", autocomplete: "new-password", placeholder: "Новый пароль (от 8 символов)" });
  return h("div", { class: "card" }, h("h3", {}, "Безопасность"),
    h("p", { class: "muted" }, "Активных входов: " + s.items.length + ". Если вы заходили с чужого устройства, завершите остальные сеансы."),
    h("div", { class: "row" }, h("button", { class: "ghost", onclick: async () => {
      try { await api.post("/api/sessions/revoke_others"); toast("Остальные сеансы завершены", "good"); pageProfile(); } catch (e) { toast(e.message, "bad"); }
    } }, "Выйти на других устройствах")),
    h("h3", { class: "top-gap" }, "Смена пароля"), old, nw,
    h("p", {}, h("button", { onclick: async () => {
      try { await api.post("/api/password", { old: old.value, new: nw.value }); toast("Пароль изменён, остальные сеансы завершены", "good"); old.value = nw.value = ""; }
      catch (e) { put(out, note(e.message, "bad")); }
    } }, "Сменить пароль")), out);
}

async function tfaCard() {
  const box = h("div", { class: "card" });
  const draw = async () => {
    const out = h("div");
    if (me.totp) {
      const pw = h("input", { type: "password", autocomplete: "current-password", placeholder: "Пароль" });
      const code = h("input", { inputmode: "numeric", placeholder: "Код из приложения или резервный" });
      return put(box, h("h3", {}, "Двухфакторная защита включена"), h("p", { class: "muted" }, "При входе нужен пароль и код из приложения-аутентификатора."),
        pw, code, out, h("p", {}, h("button", { class: "ghost", onclick: async () => {
          try { await api.post("/api/2fa/disable", { password: pw.value, code: code.value }); await loadMe(); toast("Защита отключена"); draw(); } catch (e) { put(out, note(e.message, "bad")); }
        } }, "Отключить")));
    }
    put(box, h("h3", {}, "Двухфакторная защита"), h("p", { class: "muted" }, "Даже если пароль украдут, зайти в аккаунт без кода из приложения (Google Authenticator, Aegis, 2FAS) не получится."),
      h("button", { onclick: async () => {
        try {
          const s = await api.post("/api/2fa/setup");
          const code = h("input", { inputmode: "numeric", maxlength: 6, placeholder: "6 цифр из приложения" });
          put(box, h("h3", {}, "Подключение"), h("p", {}, "1. В приложении-аутентификаторе выберите «Ввести ключ вручную» и вставьте этот ключ:"),
            h("p", { class: "mono" }, s.secret), h("button", { class: "ghost small", onclick: () => { navigator.clipboard && navigator.clipboard.writeText(s.secret); toast("Ключ скопирован"); } }, "Скопировать ключ"),
            h("p", {}, "2. Введите 6 цифр, которые показало приложение:"), code, out,
            h("p", {}, h("button", { onclick: async () => {
              try {
                const r = await api.post("/api/2fa/enable", { code: code.value }); await loadMe();
                put(box, h("h3", {}, "Защита включена"), h("p", {}, "Сохраните резервные коды в надёжном месте. Каждый подходит один раз, если потеряете телефон:"),
                  h("p", { class: "mono" }, r.backup.join("   ")), h("button", { onclick: () => draw() }, "Готово"));
              } catch (e) { put(out, note(e.message, "bad")); }
            } }, "Включить")));
        } catch (e) { toast(e.message, "bad"); }
      } }, "Включить защиту"));
  };
  await draw();
  return box;
}
