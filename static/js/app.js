/* hesabkar UI: theme, navigation, drawer (HTMX-loaded forms), Alpine components.
   No dependencies besides the vendored htmx and Alpine. */
(function () {
  "use strict";

  var FA = "۰۱۲۳۴۵۶۷۸۹";
  var AR = "٠١٢٣٤٥٦٧٨٩";

  /* ---------- digits & money ---------- */
  function toLatin(s) {
    return String(s == null ? "" : s)
      .replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); })
      .replace(/[٠-٩]/g, function (d) { return AR.indexOf(d); })
      .replace(/[٬،,]/g, "")
      .replace(/٫/g, ".");
  }
  function toFa(s) { return String(s).replace(/\d/g, function (d) { return FA[d]; }); }
  function fmt(n) {
    var v = Math.round(Number(n) || 0);
    return toFa(String(v).replace(/\B(?=(\d{3})+(?!\d))/g, "٬"));
  }
  function num(s) { var v = parseFloat(toLatin(s)); return isNaN(v) ? 0 : v; }
  function norm(s) { return toLatin(s).replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/‌/g, " ").trim().toLowerCase(); }
  window.HK = { toFa: toFa, fmt: fmt, num: num, toLatin: toLatin };

  /* Re-format a money input while typing and keep the caret next to the same digit. */
  function formatMoneyInput(el) {
    var caret = el.selectionStart == null ? el.value.length : el.selectionStart;
    var digitsBefore = toLatin(el.value.slice(0, caret)).replace(/\D/g, "").length;
    var raw = toLatin(el.value).replace(/\D/g, "");
    el.value = raw ? fmt(+raw) : "";
    var pos = 0, seen = 0;
    while (pos < el.value.length && seen < digitsBefore) {
      if (/[۰-۹]/.test(el.value[pos])) seen++;
      pos++;
    }
    try { el.setSelectionRange(pos, pos); } catch (e) { /* not supported on this input */ }
  }
  window.HK.formatMoneyInput = formatMoneyInput;

  /* ---------- theme ---------- */
  var root = document.documentElement;
  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (e) { /* storage blocked: the theme simply is not remembered */ }
    return null;
  }
  var savedTheme = store("hk-theme");
  if (savedTheme) root.setAttribute("data-theme", savedTheme);
  function isDark() {
    var t = root.getAttribute("data-theme");
    return t ? t === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function syncThemeButtons() {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(isDark()));
      var label = b.querySelector("span");
      if (label) label.textContent = isDark() ? "حالت روشن" : "حالت تیره";
      var use = b.querySelector("use");
      if (use) use.setAttribute("href", isDark() ? "#i-sun" : "#i-moon");
    });
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-theme-toggle]");
    if (!btn) return;
    var next = isDark() ? "light" : "dark";
    root.setAttribute("data-theme", next);
    store("hk-theme", next);
    syncThemeButtons();
  });

  /* ---------- navigation drawer (mobile) & form drawer ---------- */
  var scrim, nav, drawer, lastFocus = null;
  function setBodyLock(on) { document.body.style.overflow = on ? "hidden" : ""; }

  function navSet(on) {
    if (!nav) return;
    nav.classList.toggle("on", on);
    scrim.classList.toggle("on", on);
    setBodyLock(on);
    document.querySelectorAll("[data-nav-open]").forEach(function (b) { b.setAttribute("aria-expanded", String(on)); });
    if (on) { var first = nav.querySelector(".nav-i"); if (first) first.focus(); }
  }

  function drawerSet(on) {
    if (!drawer) return;
    drawer.classList.toggle("on", on);
    scrim.classList.toggle("on", on);
    drawer.setAttribute("aria-hidden", String(!on));
    setBodyLock(on);
    if (on) {
      lastFocus = document.activeElement;
      setTimeout(function () {
        var target = drawer.querySelector("[data-autofocus]") || drawer.querySelector("input:not([type=hidden]),select,textarea,button");
        if (target) target.focus();
      }, 60);
    } else if (lastFocus && document.contains(lastFocus)) {
      lastFocus.focus();
    }
  }
  window.HK.drawer = drawerSet;

  function focusable(container) {
    return Array.prototype.filter.call(
      container.querySelectorAll("a[href],button:not([disabled]),input:not([type=hidden]):not([disabled]),select:not([disabled]),textarea:not([disabled])"),
      function (el) { return el.offsetParent !== null; }
    );
  }

  /* Static form drawers: <button data-form-tpl="id" data-fill='{"name":"x"}'> clones
     <template id="id"> into the drawer. Keys starting with "edit_" turn the [data-add] hidden
     input into the edit action (renamed to that key, value = the id). */
  function openFormTemplate(btn) {
    var tpl = document.getElementById(btn.dataset.formTpl);
    var box = document.getElementById("drawer-content");
    if (!tpl || !box) return;
    box.innerHTML = "";
    box.appendChild(tpl.content.cloneNode(true));
    var data = {};
    try { data = JSON.parse(btn.dataset.fill || "{}"); } catch (err) { data = {}; }
    Object.keys(data).forEach(function (key) {
      if (key.indexOf("edit_") === 0) {
        var marker = box.querySelector("[data-add]");
        if (marker) { marker.name = key; marker.value = data[key]; }
        return;
      }
      var el = box.querySelector('[name="' + key + '"]');
      if (el) { el.value = data[key]; el.dispatchEvent(new Event("input", { bubbles: true })); }
      box.querySelectorAll('[data-text="' + key + '"]').forEach(function (n) { n.textContent = data[key]; });
    });
    drawerSet(true);
  }

  document.addEventListener("click", function (e) {
    var formBtn = e.target.closest("[data-form-tpl]");
    if (formBtn) return openFormTemplate(formBtn);
    if (e.target.closest("[data-nav-open]")) return navSet(true);
    if (e.target.closest("[data-nav-close]")) return navSet(false);
    if (e.target.closest("[data-drawer-close]")) return drawerSet(false);
    if (e.target.closest("[data-drawer-open]")) return drawerSet(true);
    var dismiss = e.target.closest("[data-dismiss]");
    if (dismiss && dismiss.parentElement) dismiss.parentElement.remove();
    var tog = e.target.closest("[data-toggle-filters]");
    if (tog) {
      var box = document.querySelector("[data-collapsible]");
      if (box) { box.classList.toggle("open"); tog.setAttribute("aria-expanded", String(box.classList.contains("open"))); }
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { drawerSet(false); navSet(false); }
    if (e.key === "Tab" && drawer && drawer.classList.contains("on")) {
      var items = focusable(drawer);
      if (!items.length) return;
      var first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  /* ---------- htmx integration ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    scrim = document.querySelector(".scrim");
    nav = document.querySelector(".nav");
    drawer = document.querySelector(".drawer");
    if (scrim) scrim.addEventListener("click", function () { drawerSet(false); navSet(false); });
    syncThemeButtons();

    // Show validation errors that the server returns with status 422.
    if (window.htmx) {
      htmx.config.responseHandling = [
        { code: "204", swap: false },
        { code: "[23]..", swap: true },
        { code: "422", swap: true, error: false },
        { code: "[45]..", swap: false, error: true },
      ];
    }
    // ?new=1 opens the "new invoice" drawer straight away (used by "save and next").
    var auto = document.querySelector("[data-auto-open]");
    if (auto && window.htmx) htmx.trigger(auto, "click");
  });

  document.addEventListener("htmx:afterSwap", function (e) {
    if (e.detail.target && e.detail.target.id === "drawer-content") drawerSet(true);
  });

  /* ---------- Alpine components ---------- */
  document.addEventListener("alpine:init", function () {
    /* Customer type-ahead backed by /ajax/customers/ (shows each customer's debt). */
    Alpine.data("customerCombo", function (cfg) {
      return {
        url: cfg.url,
        id: cfg.id || "",
        text: cfg.text || "",
        isNew: !!cfg.isNew,
        open: false,
        items: [],
        active: 0,
        timer: null,
        init: function () { },
        search: function () {
          var self = this;
          self.id = "";
          clearTimeout(self.timer);
          self.timer = setTimeout(function () {
            fetch(self.url + "?term=" + encodeURIComponent(self.text), { headers: { "X-Requested-With": "fetch" } })
              .then(function (r) { return r.json(); })
              .then(function (data) { self.items = data.results || []; self.active = 0; self.open = true; })
              .catch(function () { self.items = []; self.open = true; });
          }, 120);
        },
        pick: function (item) {
          this.id = item.id; this.text = item.text; this.isNew = false; this.open = false;
        },
        startNew: function () { this.id = ""; this.isNew = true; this.open = false; },
        move: function (d) {
          var n = this.items.length + 1;
          this.active = (this.active + d + n) % n;
        },
        choose: function () {
          if (!this.open) return;
          if (this.active < this.items.length) this.pick(this.items[this.active]);
          else this.startNew();
        },
        debtLabel: function (item) { return item.debt ? "بدهکار " + fmt(item.debt) : "تسویه"; },
      };
    });

    /* Payment form: warns when the amount exceeds the customer's debt. */
    Alpine.data("paymentForm", function () {
      return {
        amount: "",
        debt: 0,
        money: function (event) { formatMoneyInput(event.target); this.amount = event.target.value; },
        get over() { return num(this.amount) > this.debt; },
        fmt: fmt,
      };
    });

    /* Invoice form: live totals, cash/check switch, money formatting. */
    Alpine.data("invoiceForm", function (cfg) {
      return {
        price: cfg.price || "",
        qty: cfg.qty || "",
        discount: cfg.discount || "",
        paid: cfg.paid || "",
        type: cfg.type || "cash",
        money: function (event) { formatMoneyInput(event.target); },
        get gross() { return Math.round(num(this.qty) * num(this.price)); },
        get total() { return Math.max(this.gross - num(this.discount), 0); },
        get remaining() { return this.total - num(this.paid); },
        get overpaid() { return this.remaining < 0; },
        get discountTooBig() { return num(this.discount) > this.gross; },
        fmt: fmt,
        qtyInput: function (event) {
          event.target.value = toFa(toLatin(event.target.value).replace(/[^\d.]/g, "")).replace(/\./g, "٫");
          this.qty = event.target.value;
        },
      };
    });
  });
})();
