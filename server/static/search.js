// Быстрый поиск по разделам: кнопка в шапке, клавиша "/" или Ctrl+K.
ICONS.search = "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4";
const SEARCH_EXTRA = [
  ["#/care", "Уход за хином: кормление, шерсть, прогулки"], ["#/care", "Здоровье и прививки"], ["#/gallery", "Фото питомцев"],
  ["#/premium", "Подписка Премиум и Про"], ["#/premium", "Промокод"], ["#/premium", "Пригласить друга"], ["#/rates", "Курс монет"],
  ["#/pets", "Вес питомца, прививки, напоминания"], ["#/profile", "Настройки, тема, пароль"], ["#/support", "Помощь и обращение"],
];
function openSearch() {
  if (document.getElementById("spot")) return;
  const items = PAGES.map(([href, name, ic]) => ({ href, name, ic, hint: "" })).concat(SEARCH_EXTRA.map(([href, name]) => {
    const p = PAGES.find((x) => x[0] === href); return { href, name, ic: p ? p[2] : "more", hint: p ? p[1] : "" };
  }));
  const inp = h("input", { type: "search", placeholder: "Поиск по разделам", "aria-label": "Поиск по разделам", autocomplete: "off", maxlength: 60 });
  const list = h("div", { class: "spot-list", role: "listbox" });
  let sel = 0, shown = [];
  const close = () => { bg.remove(); document.removeEventListener("keydown", onKey, true); };
  const go = (it) => { close(); if (location.hash === it.href) route(); else location.hash = it.href; };
  const draw = () => {
    const q = inp.value.trim().toLowerCase();
    shown = items.filter((it) => !q || (it.name + " " + it.hint).toLowerCase().includes(q)).slice(0, 8);
    if (sel >= shown.length) sel = 0;
    put(list, shown.length ? shown.map((it, i) => h("a", { href: it.href, role: "option", class: "spot-it" + (i === sel ? " on" : ""), onclick: (e) => { e.preventDefault(); go(it); } },
      icon(it.ic), h("span", {}, it.name), it.hint ? h("span", { class: "muted" }, it.hint) : null)) : h("p", { class: "muted spot-none" }, "Ничего не найдено"));
  };
  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "ArrowDown" && shown.length) { e.preventDefault(); sel = (sel + 1) % shown.length; draw(); }
    else if (e.key === "ArrowUp" && shown.length) { e.preventDefault(); sel = (sel + shown.length - 1) % shown.length; draw(); }
    else if (e.key === "Enter" && shown[sel]) { e.preventDefault(); go(shown[sel]); }
  };
  const bg = h("div", { id: "spot", class: "modal-bg spot-bg", onclick: (e) => { if (e.target === bg) close(); } },
    h("div", { class: "spot-box", role: "dialog", "aria-modal": "true", "aria-label": "Поиск" }, h("div", { class: "spot-in" }, icon("search"), inp), list));
  document.body.append(bg);
  document.addEventListener("keydown", onKey, true);
  inp.addEventListener("input", () => { sel = 0; draw(); });
  draw(); inp.focus();
}
document.addEventListener("keydown", (e) => {
  const t = e.target, typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
  if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing)) { e.preventDefault(); openSearch(); }
});
