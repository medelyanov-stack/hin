// Дневник питомца: вес с графиком и напоминания об уходе. Данные видит только хозяин.
ICONS.paw = "M7 11.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 11.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM10 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM14 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 12c-3 0-5 2.6-5 4.6 0 1.7 1.4 2.4 2.8 2.4 1 0 1.3-.4 2.2-.4s1.2.4 2.2.4c1.4 0 2.8-.7 2.8-2.4 0-2-2-4.6-5-4.6z";
const SVG_NS = "http://www.w3.org/2000/svg";

function petAge(born, today) {
  if (!born) return "";
  const a = new Date(born + "T00:00:00"), b = new Date(today + "T00:00:00");
  let m = (b.getFullYear() - a.getFullYear()) * 12 + b.getMonth() - a.getMonth();
  if (b.getDate() < a.getDate()) m -= 1;
  if (m < 0) return "";
  if (m < 1) return "меньше месяца";
  if (m < 12) return m + " мес.";
  const y = Math.floor(m / 12), r = m % 12;
  const yw = y % 10 === 1 && y % 100 !== 11 ? "год" : (y % 10 >= 2 && y % 10 <= 4 && (y % 100 < 10 || y % 100 >= 20) ? "года" : "лет");
  return y + " " + yw + (r ? " " + r + " мес." : "");
}

function fmtDay(s) {
  const [y, m, d] = s.split("-");
  return d + "." + m + "." + y;
}

function weightChart(ws) {
  const W = 320, H = 120, P = 14;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  svg.setAttribute("class", "wchart");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "График веса");
  if (ws.length < 2) return null;
  const t = ws.map((w) => new Date(w.day + "T00:00:00").getTime());
  const t0 = Math.min(...t), t1 = Math.max(...t), g = ws.map((w) => w.grams);
  let lo = Math.min(...g), hi = Math.max(...g);
  if (hi === lo) { hi += 50; lo -= 50; }
  const x = (i) => P + (t1 === t0 ? 0 : (t[i] - t0) / (t1 - t0)) * (W - 2 * P);
  const y = (v) => H - P - ((v - lo) / (hi - lo)) * (H - 2 * P);
  const mk = (tag, a) => { const e = document.createElementNS(SVG_NS, tag); for (const k in a) e.setAttribute(k, a[k]); svg.append(e); return e; };
  mk("polyline", { points: ws.map((w, i) => x(i).toFixed(1) + "," + y(w.grams).toFixed(1)).join(" "), class: "wline", fill: "none" });
  ws.forEach((w, i) => { const c = mk("circle", { cx: x(i).toFixed(1), cy: y(w.grams).toFixed(1), r: 3.5, class: "wdot" }); const tt = document.createElementNS(SVG_NS, "title"); tt.textContent = fmtDay(w.day) + ": " + w.grams + " г"; c.append(tt); });
  return svg;
}

async function pagePets() {
  if (!me) return needLogin();
  const d = await api.get("/api/pets");
  const draw = async () => { pagePets(); };
  const add = h("div", { class: "card" }, h("h3", {}, "Добавить питомца"));
  const nm = h("input", { placeholder: "Кличка", maxlength: 40, "aria-label": "Кличка" });
  const bd = h("input", { type: "date", "aria-label": "Дата рождения", max: d.today });
  const nt = h("input", { placeholder: "Заметка (окрас, особенности)", maxlength: 300, "aria-label": "Заметка" });
  add.append(nm, h("label", { class: "muted" }, "Дата рождения (по желанию)"), bd, nt,
    h("p", {}, h("button", { onclick: async () => {
      try { await api.post("/api/pets", { name: nm.value, born: bd.value, note: nt.value }); toast("Питомец добавлен", "good"); draw(); } catch (e) { toast(e.message, "bad"); }
    } }, icon("plus"), "Добавить")));
  put(view, h("h1", {}, "Дневник питомца"),
    h("p", { class: "muted" }, "Вес, прививки и обработки. Записи видите только вы."),
    d.pets.length ? d.pets.map((p) => petCard(p, d.today, draw)) : h("div", { class: "card" }, h("p", {}, "Пока нет ни одного питомца. Добавьте первого ниже.")),
    add);
}

function petCard(p, today, redraw) {
  const wDay = h("input", { type: "date", value: today, max: today, "aria-label": "Дата взвешивания" });
  const wG = h("input", { type: "number", inputmode: "numeric", min: 20, max: 20000, placeholder: "Вес, г", "aria-label": "Вес в граммах" });
  const eDay = h("input", { type: "date", value: today, "aria-label": "Дата напоминания" });
  const eT = h("input", { placeholder: "Например: прививка", maxlength: 80, "aria-label": "Название напоминания" });
  const last = p.weights.length ? p.weights[p.weights.length - 1] : null;
  const prev = p.weights.length > 1 ? p.weights[p.weights.length - 2] : null;
  const diff = last && prev ? last.grams - prev.grams : null;
  const call = (fn, okMsg) => async () => { try { await fn(); if (okMsg) toast(okMsg, "good"); redraw(); } catch (e) { toast(e.message, "bad"); } };
  const chart = weightChart(p.weights);
  const overdue = (e) => !e.done && e.day < today;
  return h("div", { class: "card pet" },
    h("div", { class: "row sp" }, h("div", {}, h("h2", { class: "pet-name" }, p.name),
      h("div", { class: "muted" }, [p.born ? petAge(p.born, today) : "", p.note].filter(Boolean).join(" · "))),
      h("button", { class: "ghost small", "aria-label": "Удалить питомца", onclick: async () => {
        if (await askConfirm("Удалить питомца «" + p.name + "» вместе со всеми записями?", "Удалить", true)) call(() => api.call("DELETE", "/api/pets/" + p.id), "Удалено")();
      } }, icon("trash"))),
    last ? h("div", { class: "pet-now" }, h("span", { class: "stat" }, (last.grams / 1000).toFixed(2).replace(".", ",") + " кг"),
      diff !== null ? h("span", { class: "muted" }, (diff >= 0 ? "+" : "") + diff + " г с прошлого раза") : null) : h("p", { class: "muted" }, "Записей веса пока нет."),
    chart,
    h("div", { class: "pet-form" }, wDay, wG, h("button", { onclick: call(() => api.post("/api/pets/" + p.id + "/weights", { day: wDay.value, grams: parseInt(wG.value, 10) }), "Вес записан") }, "Записать вес")),
    p.weights.length ? h("details", { class: "pet-hist" }, h("summary", {}, "История веса (" + p.weights.length + ")"),
      p.weights.slice().reverse().map((w) => h("div", { class: "row sp hist" }, h("span", {}, fmtDay(w.day) + " · " + w.grams + " г"),
        h("button", { class: "ghost small", "aria-label": "Удалить запись", onclick: call(() => api.call("DELETE", "/api/pets/" + p.id + "/weights/" + w.id)) }, icon("close"))))) : null,
    h("h3", {}, "Напоминания"),
    p.events.length ? p.events.map((e) => h("div", { class: "row sp hist" },
      h("label", { class: "chk-row" }, h("input", { type: "checkbox", checked: e.done ? "" : null, onchange: call(() => api.post("/api/pets/" + p.id + "/events/" + e.id + "/toggle")) }),
        h("span", { class: e.done ? "done" : "" }, e.title, " ", h("span", { class: "muted" }, fmtDay(e.day)), overdue(e) ? h("span", { class: "late" }, " просрочено") : null)),
      h("button", { class: "ghost small", "aria-label": "Удалить напоминание", onclick: call(() => api.call("DELETE", "/api/pets/" + p.id + "/events/" + e.id)) }, icon("close")))) : h("p", { class: "muted" }, "Напоминаний нет."),
    h("div", { class: "pet-form" }, eDay, eT, h("button", { onclick: call(() => api.post("/api/pets/" + p.id + "/events", { day: eDay.value, title: eT.value }), "Напоминание добавлено") }, "Добавить")));
}
