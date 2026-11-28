// Оформление: название и цвет сайта задаёт администратор, тему и акцент может выбрать каждый для себя.
const ACCENTS = [["#0071e3", "Синий"], ["#3446b4", "Индиго"], ["#d2382b", "Умэ"], ["#e0507a", "Сакура"], ["#3b6fd4", "Море"], ["#2e8b57", "Маття"], ["#7a4fd0", "Глициния"], ["#e08a1e", "Хурма"]];
let siteInfo = { site_name: "Хин-мир", site_tagline: "", site_accent: "#0071e3" };

function shade(hex, k) {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.max(0, Math.min(255, Math.round(v)));
  const r = f(((n >> 16) & 255) * k), g = f(((n >> 8) & 255) * k), b = f((n & 255) * k);
  return "#" + [r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("");
}
function tint(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  const mix = (v) => Math.round(v * a + 255 * (1 - a));
  return "#" + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((x) => mix(x).toString(16).padStart(2, "0")).join("");
}
function userTheme() {
  try { return JSON.parse(localStorage.getItem("hin_theme") || "{}"); } catch (e) { return {}; }
}
function saveTheme(t) { try { localStorage.setItem("hin_theme", JSON.stringify(t)); } catch (e) {} applyTheme(); }

function applyTheme() {
  const t = userTheme(), root = document.documentElement;
  const accent = /^#[0-9a-f]{6}$/i.test(t.accent || "") ? t.accent : siteInfo.site_accent;
  root.style.setProperty("--red", accent);
  root.style.setProperty("--red-dark", shade(accent, 0.8));
  root.style.setProperty("--soft", tint(accent, 0.14));
  if (t.mode === "light" || t.mode === "dark") root.setAttribute("data-theme", t.mode); else root.removeAttribute("data-theme");
  document.body.classList.toggle("petals", t.bg === "petals");
  const logo = document.querySelector(".logo");
  if (logo) { logo.lastChild.textContent = siteInfo.site_name; }
  document.title = siteInfo.site_name + (siteInfo.site_tagline ? " - " + siteInfo.site_tagline : "");
}

async function loadSite() {
  try { siteInfo = await (await fetch("/api/site", { cache: "no-store" })).json(); } catch (e) {}
  const b = document.getElementById("build"); if (b) b.textContent = "сборка " + (siteInfo.build || "?");
  applyTheme();
}

function appearanceCard() {
  const box = h("div", { class: "card" });
  const draw = () => {
    const t = userTheme();
    const cur = t.accent || siteInfo.site_accent;
    put(box, h("h3", {}, "Оформление"), h("p", { class: "muted" }, "Настройки действуют только на этом устройстве."),
      h("div", { class: "row" }, [["auto", "Как в системе"], ["light", "Светлая"], ["dark", "Тёмная"]].map(([k, n]) =>
        h("button", { class: (t.mode || "auto") === k ? "" : "ghost", onclick: () => { saveTheme(Object.assign(userTheme(), { mode: k })); draw(); } }, n))),
      h("div", { class: "swatches", role: "group", "aria-label": "Цвет акцента" }, ACCENTS.map(([c, n]) => {
        const b = h("button", { class: "sw" + (c.toLowerCase() === cur.toLowerCase() ? " on" : ""), title: n, "aria-label": n, onclick: () => { saveTheme(Object.assign(userTheme(), { accent: c })); draw(); } });
        b.style.background = c; return b;
      })),
      h("div", { class: "row" },
        h("button", { class: t.bg === "petals" ? "" : "ghost", onclick: () => { saveTheme(Object.assign(userTheme(), { bg: t.bg === "petals" ? "" : "petals" })); draw(); } }, "Лепестки на фоне"),
        h("button", { class: "ghost", onclick: () => { try { localStorage.removeItem("hin_theme"); } catch (e) {} applyTheme(); draw(); } }, "Сбросить")));
  };
  draw();
  return box;
}
