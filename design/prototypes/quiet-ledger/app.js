/* Quiet Ledger — small vanilla JS. Theme, nav, drawer, combobox, live total, list filter. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var FA = "۰۱۲۳۴۵۶۷۸۹", AR = "٠١٢٣٤٥٦٧٨٩";

  /* ---------- digits ---------- */
  function toLatin(s) {
    return String(s).replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); })
      .replace(/[٠-٩]/g, function (d) { return AR.indexOf(d); })
      .replace(/[٬،,]/g, "").replace(/٫/g, ".");
  }
  function toFa(s) { return String(s).replace(/\d/g, function (d) { return FA[d]; }); }
  function fmt(n) { return toFa(Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, "٬")); }
  function num(s) { var v = parseFloat(toLatin(s)); return isNaN(v) ? 0 : v; }
  window.QL = { toFa: toFa, fmt: fmt, num: num };

  /* ---------- theme (persisted, with try/catch) ---------- */
  var root = document.documentElement;
  var hash = (location.hash || "").replace("#", "").split(/[-,]/);
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { } return null; }
  var saved = store("ql-theme");
  var forced = hash.indexOf("dark") > -1 ? "dark" : hash.indexOf("light") > -1 ? "light" : null;
  if (forced || saved) root.setAttribute("data-theme", forced || saved);
  function isDark() {
    var t = root.getAttribute("data-theme");
    return t ? t === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function syncToggle() { $$("[data-theme-toggle]").forEach(function (b) { b.setAttribute("aria-pressed", isDark()); b.querySelector("span").textContent = isDark() ? "حالت روشن" : "حالت تیره"; var u = b.querySelector("use"); if (u) u.setAttribute("href", isDark() ? "#i-sun" : "#i-moon"); }); }
  $$("[data-theme-toggle]").forEach(function (b) {
    b.addEventListener("click", function () { var n = isDark() ? "light" : "dark"; root.setAttribute("data-theme", n); store("ql-theme", n); syncToggle(); });
  });
  syncToggle();

  /* ---------- mobile nav ---------- */
  var nav = $(".nav"), scrim = $(".scrim");
  function navSet(on) { if (!nav) return; nav.classList.toggle("on", on); scrim.classList.toggle("on", on); document.body.style.overflow = on ? "hidden" : ""; var o = $("[data-nav-open]"); if (o) o.setAttribute("aria-expanded", on); if (on) { var f = $(".nav-i", nav); f && f.focus(); } }
  $$("[data-nav-open]").forEach(function (b) { b.addEventListener("click", function () { navSet(true); }); });
  $$("[data-nav-close]").forEach(function (b) { b.addEventListener("click", function () { navSet(false); }); });

  /* ---------- drawer ---------- */
  var drawer = $(".drawer"), lastFocus = null;
  function drawerSet(on) {
    if (!drawer) return;
    drawer.classList.toggle("on", on); scrim.classList.toggle("on", on);
    document.body.style.overflow = on ? "hidden" : "";
    drawer.setAttribute("aria-hidden", !on);
    if (on) { lastFocus = document.activeElement; setTimeout(function () { var f = $("[data-combo]", drawer); if (f) { f.dataset.skip = 1; f.focus(); delete f.dataset.skip; } }, 60); }
    else if (lastFocus) lastFocus.focus();
  }
  $$("[data-drawer-open]").forEach(function (b) { b.addEventListener("click", function () { drawerSet(true); }); });
  $$("[data-drawer-close]").forEach(function (b) { b.addEventListener("click", function () { drawerSet(false); }); });
  scrim && scrim.addEventListener("click", function () { drawerSet(false); navSet(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { drawerSet(false); navSet(false); }
    if (e.key === "Tab" && drawer && drawer.classList.contains("on")) {
      var f = $$("a[href],button:not([disabled]),input:not([type=hidden]):not([disabled]),select,textarea", drawer).filter(function (x) { return x.offsetParent; });
      if (!f.length) return; var a = f[0], z = f[f.length - 1];
      if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
      else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
    }
  });
  function toast(msg) { var t = $(".toast"); if (!t) return; t.textContent = msg; t.classList.add("on"); setTimeout(function () { t.classList.remove("on"); }, 2800); }

  /* ---------- customer combobox ---------- */
  var CUST = [["رضا احمدی", "۰۹۱۲۱۱۱۲۲۳۳", 0], ["مریم کاظمی", "۰۹۱۹۳۳۳۴۴۵۵", 3100000], ["علی‌اکبر صادقی", "۰۹۱۳۵۵۵۶۶۷۷", 4800000], ["فاطمه نوری", "۰۹۳۵۷۷۷۸۸۹۹", 0],
    ["حسین جعفری", "۰۹۰۱۲۲۲۳۳۴۴", 9000000], ["زهرا موسوی", "۰۹۱۲۴۴۴۵۵۶۶", 0], ["محمد رضایی", "۰۹۳۶۶۶۶۷۷۸۸", 0], ["سمیرا حیدری", "۰۹۱۰۸۸۸۹۹۰۰", 0]];
  var combo = $("[data-combo]");
  if (combo) {
    var list = $(".combo-list", combo.parentNode), hid = $("input[name=customer]"), fold = $("#new-customer"), idx = -1, shown = [];
    function norm(s) { return toLatin(s).replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/‌/g, " ").trim(); }
    function render(q) {
      var n = norm(q); shown = CUST.filter(function (c) { return !n || norm(c[0]).indexOf(n) > -1 || toLatin(c[1]).indexOf(n) > -1; });
      var html = shown.map(function (c, i) {
        var name = c[0], at = n ? norm(name).indexOf(n) : -1;
        if (at > -1) name = name.slice(0, at) + "<mark>" + name.slice(at, at + n.length) + "</mark>" + name.slice(at + n.length);
        return '<li role="option" id="opt' + i + '" data-i="' + i + '"><span>' + name + '</span><small>' + (c[2] ? "بدهکار " + fmt(c[2]) : "تسویه") + "</small></li>";
      }).join("");
      html += '<li role="option" data-new="1"><span>+ مشتری جدید' + (q.trim() ? ": «" + q.trim() + "»" : "") + "</span></li>";
      list.innerHTML = html; list.hidden = false; combo.setAttribute("aria-expanded", true); idx = -1;
    }
    function pick(i) {
      if (i === "new") { hid.value = ""; fold.hidden = false; var nn = $("[name=new_customer_name]"); nn.value = combo.value; nn.focus(); }
      else { combo.value = shown[i][0]; hid.value = shown[i][0]; fold.hidden = true; }
      list.hidden = true; combo.setAttribute("aria-expanded", false); combo.closest(".field").classList.remove("invalid");
    }
    function mark() { $$("li", list).forEach(function (li, i) { li.setAttribute("aria-selected", i === idx); }); if (idx > -1) combo.setAttribute("aria-activedescendant", list.children[idx].id || ""); }
    combo.addEventListener("input", function () { hid.value = ""; render(combo.value); });
    combo.addEventListener("focus", function () { if (!combo.dataset.skip) render(combo.value); });
    combo.addEventListener("keydown", function (e) {
      var n = list.children.length;
      if (e.key === "ArrowDown") { e.preventDefault(); idx = (idx + 1) % n; mark(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); idx = (idx - 1 + n) % n; mark(); }
      else if (e.key === "Enter" && !list.hidden && idx > -1) { e.preventDefault(); pick(idx >= shown.length ? "new" : idx); }
      else if (e.key === "Escape" && !list.hidden) { e.stopPropagation(); list.hidden = true; }
    });
    list.addEventListener("mousedown", function (e) { e.preventDefault(); var li = e.target.closest("li"); if (!li || li.classList.contains("none")) return; pick(li.dataset.new ? "new" : +li.dataset.i); });
    document.addEventListener("click", function (e) { if (!e.target.closest(".field") || !e.target.closest(".field").contains(combo)) list.hidden = true; });
  }

  /* ---------- money inputs & live total ---------- */
  $$("input.money").forEach(function (inp) {
    inp.addEventListener("input", function () {
      var raw = toLatin(inp.value).replace(/[^\d]/g, "");
      inp.value = raw ? fmt(+raw) : "";
      calc();
    });
  });
  $$("input.num-in").forEach(function (inp) {
    inp.addEventListener("input", function () { inp.value = toFa(toLatin(inp.value).replace(/[^\d.]/g, "")); calc(); });
  });
  $$("input.date-in").forEach(function (inp) {
    inp.addEventListener("input", function () { inp.value = toFa(toLatin(inp.value)).replace(/[^۰-۹\/]/g, ""); });
  });
  function out(k, v) { $$("[data-out=" + k + "]").forEach(function (e) { e.textContent = v; }); }
  function calc() {
    var f = $("#invoice-form"); if (!f) return;
    var q = num(f.quantity.value), p = num(f.design_price_per_piece.value), d = num(f.discount.value), paid = num(f.amount_paid.value);
    var total = Math.max(q * p - d, 0), rem = total - paid;
    out("sub", fmt(q * p)); out("disc", fmt(d)); out("total", fmt(total)); out("paid", fmt(paid)); out("rem", fmt(Math.max(rem, 0)));
    var due = $(".tally .due"); if (due) due.classList.toggle("clear", rem <= 0);
    var fld = f.amount_paid.closest(".field"), msg = $("[data-err=paid]");
    var over = rem < 0;
    fld.classList.toggle("invalid", over); if (msg) msg.hidden = !over;
    return !over;
  }
  $$("[name=payment_type]").forEach(function (r) {
    r.addEventListener("change", function () { var chk = $("[name=payment_type]:checked").value === "check"; $("#check-fold").hidden = !chk; });
  });
  var form = $("#invoice-form");
  if (form) {
    calc();
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var ok = calc(), c = $("[name=customer]"), cf = combo.closest(".field");
      var hasCust = c.value || ($("[name=new_customer_name]").value.trim() && !$("#new-customer").hidden);
      cf.classList.toggle("invalid", !hasCust); $("[data-err=customer]").hidden = !!hasCust;
      if (!hasCust) { combo.focus(); return; }
      if (!ok) return;
      drawerSet(false); toast("فاکتور ثبت شد");
    });
  }

  /* ---------- invoice list filter ---------- */
  var q = $("#q"), seg = $$("[data-status]"), status = "all";
  function filter() {
    var term = q ? norm2(q.value) : "", shown = 0;
    $$("[data-row]").forEach(function (r) {
      var ok = (status === "all" || r.dataset.st === status) && (!term || norm2(r.dataset.row).indexOf(term) > -1);
      r.hidden = !ok; if (ok) shown++;
    });
    var em = $("#empty"); if (em) em.hidden = shown > 0;
    $$("[data-has-rows]").forEach(function (e) { e.hidden = shown === 0; });
    var cnt = $("[data-count]"); if (cnt) cnt.textContent = fmt($$("tbody [data-row]:not([hidden])").length);
  }
  function norm2(s) { return toLatin(s).replace(/ي/g, "ی").replace(/‌/g, " ").toLowerCase(); }
  if (q) q.addEventListener("input", filter);
  seg.forEach(function (b) { b.addEventListener("click", function () { status = b.dataset.status; seg.forEach(function (x) { x.setAttribute("aria-pressed", x === b); }); filter(); }); });
  var reset = $("[data-reset]"); if (reset) reset.addEventListener("click", function () { q.value = ""; seg[0].click(); q.focus(); });

  /* ---------- password reveal (login) ---------- */
  $$("[data-reveal]").forEach(function (b) { b.addEventListener("click", function () { var i = $("#password"); var s = i.type === "password"; i.type = s ? "text" : "password"; b.setAttribute("aria-label", s ? "پنهان کردن گذرواژه" : "نمایش گذرواژه"); }); });

  /* ---------- hash states for reproducible screenshots ---------- */
  if (hash.indexOf("new") > -1) { drawerSet(true); }
  if (hash.indexOf("err") > -1 && form) {
    setTimeout(function () { form.quantity.value = "۴"; form.quantity.dispatchEvent(new Event("input")); form.design_price_per_piece.value = "۱٬۸۰۰٬۰۰۰"; form.amount_paid.value = "۹٬۰۰۰٬۰۰۰"; calc(); combo.closest(".field").classList.add("invalid"); $("[data-err=customer]").hidden = false; }, 80);
  }
  if (hash.indexOf("fill") > -1 && form) {
    setTimeout(function () { combo.value = "رضا احمدی"; $("[name=customer]").value = "رضا احمدی"; form.quantity.value = "۴"; form.design_price_per_piece.value = "۱٬۸۰۰٬۰۰۰"; form.discount.value = "۲۰۰٬۰۰۰"; form.amount_paid.value = "۵٬۰۰۰٬۰۰۰"; calc(); }, 80);
  }
  if (hash.indexOf("nav") > -1) navSet(true);
  if (hash.indexOf("empty") > -1 && q) { q.value = "نقاشی"; filter(); }
  if (hash.indexOf("combo") > -1 && combo) { setTimeout(function () { combo.focus(); combo.value = "ر"; combo.dispatchEvent(new Event("input")); }, 120); }
})();
