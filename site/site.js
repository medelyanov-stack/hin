(function () {
  var c = window.HIN || {};
  var map = { app: c.app, apk: c.apk, exe: c.exe, bot: c.bot ? "https://t.me/" + c.bot : "", contact: c.contact ? "mailto:" + c.contact : "" };
  var missing = false;
  document.querySelectorAll("[data-link]").forEach(function (a) {
    var url = map[a.getAttribute("data-link")];
    if (url) {
      a.href = url;
      if (/^https?:/.test(url)) { a.target = "_blank"; a.rel = "noopener"; }
    } else if (a.getAttribute("href") !== "#app") {
      a.hidden = true;
      if (a.closest("#app")) missing = true;
    }
  });
  document.getElementById("soon").hidden = !missing;
})();
