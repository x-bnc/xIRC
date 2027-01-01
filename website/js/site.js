/* xIRC website — https://irc.xbnc.org. Nothing is loaded from other sites unless the visitor accepts Google
   Analytics in the consent banner (Google Consent Mode v2, everything denied by default). */
(function () {
  "use strict";
  var doc = document.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (e) { /* storage blocked: the choice lasts for this page only */ }
    return null;
  }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  // ---------------------------------------------------------------- opened from the disk (file://)
  // A server shows folder/index.html for "folder/"; a browser reading files does not, so links say it.
  if (location.protocol === "file:") {
    $$("a[href]").forEach(function (a) {
      var h = a.getAttribute("href");
      if (/^[a-z][a-z0-9+.-]*:/i.test(h) || h.charAt(0) === "#") return;
      var parts = h.split("#"), path = parts[0];
      if (path.slice(-1) === "/" || path === "." || path === "..") {
        path = path.replace(/\/?$/, "/") + "index.html";
        a.setAttribute("href", path + (parts.length > 1 ? "#" + parts[1] : ""));
      }
    });
  }

  // ---------------------------------------------------------------- theme
  $$(".theme-toggle").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = doc.getAttribute("data-theme") === "light" ? "dark" : "light";
      if (!reduceMotion) {
        doc.classList.add("theme-anim");
        setTimeout(function () { doc.classList.remove("theme-anim"); }, 450);
      }
      doc.setAttribute("data-theme", next);
      store("xirc-theme", next);
    });
  });

  // ---------------------------------------------------------------- menus
  function toggler(btnSel, cls) {
    var btn = $(btnSel);
    if (!btn) return;
    function set(open) {
      doc.classList.toggle(cls, open);
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    }
    btn.addEventListener("click", function () { set(!doc.classList.contains(cls)); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") set(false); });
    document.addEventListener("click", function (e) {
      if (!doc.classList.contains(cls)) return;
      var panel = document.getElementById(btn.getAttribute("aria-controls"));
      if (panel && !panel.contains(e.target) && !btn.contains(e.target)) set(false);
      else if (panel && e.target.closest && e.target.closest("a")) set(false);
    });
  }
  toggler(".menu-toggle", "nav-open");
  toggler(".side-toggle", "side-open");

  // ---------------------------------------------------------------- language suggestion
  // one hidden bar per other language of the page, written in that language: show the browser's one
  if (!store("xirc-lang-dismissed")) {
    var want = (navigator.languages && navigator.languages[0] || navigator.language || "").toLowerCase().slice(0, 2);
    $$(".lang-suggest").forEach(function (bar) {
      if (want && want === bar.getAttribute("data-lang") && want !== doc.lang) bar.hidden = false;
      $(".lang-suggest-close", bar).addEventListener("click", function () {
        bar.hidden = true;
        store("xirc-lang-dismissed", "1");
      });
    });
  }
  // the language menu closes when you click elsewhere or press Escape
  var langMenu = $(".lang-menu");
  if (langMenu) {
    document.addEventListener("click", function (e) { if (!langMenu.contains(e.target)) langMenu.open = false; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") langMenu.open = false; });
  }

  // ---------------------------------------------------------------- reveal on scroll
  var reveals = $$(".reveal, .bnc-demo");
  if ("IntersectionObserver" in window && !reduceMotion) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("in"); });
  }

  // ---------------------------------------------------------------- download for this system
  function detectOS() {
    var p = ((navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "").toLowerCase();
    var ua = navigator.userAgent.toLowerCase();
    if (/android|iphone|ipad|ipod/.test(ua)) return "";
    if (p.indexOf("win") === 0 || ua.indexOf("windows") >= 0) return "windows";
    if (p.indexOf("mac") === 0 || ua.indexOf("mac os") >= 0) return "mac";
    if (p.indexOf("linux") >= 0 || ua.indexOf("linux") >= 0 || ua.indexOf("x11") >= 0) return "linux";
    return "";
  }
  var os = detectOS();
  if (os) {
    $$(".os-download").forEach(function (a) {
      var href = a.getAttribute("data-" + os), label = a.getAttribute("data-label-" + os);
      if (href) a.setAttribute("href", href);
      if (label) $("span", a).textContent = label;
    });
    var card = $('.dl[data-os="' + os + '"]');
    if (card) {
      card.classList.add("is-current");
      card.setAttribute("data-current", doc.getAttribute("data-yours") || "");
    }
  }

  // ---------------------------------------------------------------- gallery and lightbox
  var slides = $(".slides");
  if (slides) {
    var items = $$(".slide", slides), dots = $$(".dots .dot");
    var prev = $(".gal-prev"), next = $(".gal-next");
    function index() { return Math.round(slides.scrollLeft / Math.max(1, slides.clientWidth)); }
    function go(i) {
      i = Math.max(0, Math.min(items.length - 1, i));
      slides.scrollTo({ left: items[i].offsetLeft - slides.offsetLeft, behavior: reduceMotion ? "auto" : "smooth" });
    }
    function update() {
      var i = index();
      dots.forEach(function (d, n) { d.classList.toggle("active", n === i); d.setAttribute("aria-current", n === i ? "true" : "false"); });
      prev.hidden = i === 0;
      next.hidden = i === items.length - 1;
    }
    prev.addEventListener("click", function () { go(index() - 1); });
    next.addEventListener("click", function () { go(index() + 1); });
    dots.forEach(function (d, n) { d.addEventListener("click", function (e) { e.preventDefault(); go(n); }); });
    slides.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { e.preventDefault(); go(index() + 1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); go(index() - 1); }
    });
    var t;
    slides.addEventListener("scroll", function () { clearTimeout(t); t = setTimeout(update, 60); }, { passive: true });
    update();

    var box = $(".lightbox");
    if (box && typeof box.showModal === "function") {
      var img = document.createElement("img");
      img.alt = "";
      box.appendChild(img);
      $$(".zoom", slides).forEach(function (a) {
        a.addEventListener("click", function (e) {
          e.preventDefault();
          var src = $("img", a);
          img.src = a.getAttribute("href");
          img.alt = src.alt;
          box.showModal();
        });
      });
      $(".lightbox-close", box).addEventListener("click", function () { box.close(); });
      box.addEventListener("click", function (e) { if (e.target === box) box.close(); });
    }
  }

  // ---------------------------------------------------------------- copy buttons on code
  $$(".doc pre, .verify pre").forEach(function (pre) {
    if (!navigator.clipboard) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "copy-btn";
    b.textContent = doc.getAttribute("data-copy") || "Copy";
    b.addEventListener("click", function () {
      navigator.clipboard.writeText(pre.querySelector("code") ? pre.querySelector("code").innerText : pre.innerText).then(function () {
        b.textContent = doc.getAttribute("data-copied") || "Copied";
        setTimeout(function () { b.textContent = doc.getAttribute("data-copy") || "Copy"; }, 1600);
      }, function () { /* clipboard refused: nothing copied, the button stays as it is */ });
    });
    pre.appendChild(b);
  });

  // ---------------------------------------------------------------- table of contents follows the reading
  var tocLinks = $$(".toc a");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var byId = {};
    tocLinks.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var heads = $$(".doc h2[id], .doc h3[id]").filter(function (h) { return byId[h.id]; });
    var visible = {};
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { visible[en.target.id] = en.isIntersecting; });
      var current = null;
      for (var i = 0; i < heads.length; i++) { if (visible[heads[i].id]) { current = heads[i].id; break; } }
      if (!current) return;
      tocLinks.forEach(function (a) { a.classList.toggle("active", a === byId[current]); });
    }, { rootMargin: "-70px 0px -65% 0px" });
    heads.forEach(function (h) { spy.observe(h); });
  }

  // ---------------------------------------------------------------- back to top
  var top = $(".to-top");
  if (top) {
    var shown = false;
    window.addEventListener("scroll", function () {
      var s = window.scrollY > 900;
      if (s !== shown) { shown = s; top.hidden = !s; }
    }, { passive: true });
    top.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" }); });
  }

  // ---------------------------------------------------------------- wiki search
  // r.u is relative to the site root ("wiki/xbnc/#anchor"); data-root says where the root is from this page
  function siteLink(u) {
    var parts = u.split("#"), path = (doc.getAttribute("data-root") || "") + parts[0];
    if (location.protocol === "file:" && (path === "" || path.slice(-1) === "/")) path += "index.html";
    return (path || "./") + (parts.length > 1 ? "#" + parts[1] : "");
  }
  function norm(s) { return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
  // The index is a small script (js/search-en.js) so that it also loads opened from the disk.
  var indexes = {};
  function loadIndex(url, lang) {
    if (!indexes[url]) {
      indexes[url] = new Promise(function (resolve, reject) {
        var sc = document.createElement("script");
        sc.src = url;
        sc.onload = function () {
          var list = window.XIRC_SEARCH && window.XIRC_SEARCH[lang];
          if (!list) { reject(new Error("empty search index")); return; }
          list.forEach(function (e) { e.nt = norm(e.t); e.nh = norm(e.h || ""); e.nx = norm(e.x); });
          resolve(list);
        };
        sc.onerror = function () { delete indexes[url]; reject(new Error("cannot load " + url)); };
        document.head.appendChild(sc);
      });
    }
    return indexes[url];
  }
  function snippet(text, terms) {
    var n = norm(text), pos = -1;
    for (var i = 0; i < terms.length && pos < 0; i++) pos = n.indexOf(terms[i]);
    var start = Math.max(0, pos - 60), s = (start > 0 ? "…" : "") + text.slice(start, start + 180) + (start + 180 < text.length ? "…" : "");
    return s;
  }
  function highlight(el, text, terms) {
    var n = norm(text), marks = [];
    terms.forEach(function (t) {
      var i = n.indexOf(t);
      while (i >= 0 && t) { marks.push([i, i + t.length]); i = n.indexOf(t, i + t.length); }
    });
    marks.sort(function (a, b) { return a[0] - b[0]; });
    var last = 0;
    marks.forEach(function (m) {
      if (m[0] < last) return;
      el.appendChild(document.createTextNode(text.slice(last, m[0])));
      var mk = document.createElement("mark");
      mk.textContent = text.slice(m[0], m[1]);
      el.appendChild(mk);
      last = m[1];
    });
    el.appendChild(document.createTextNode(text.slice(last)));
  }
  $$(".search").forEach(function (box) {
    var input = $(".search-input", box), out = $(".search-results", box), sel = -1;
    function close() { out.hidden = true; sel = -1; }
    function render(results, terms) {
      out.textContent = "";
      if (!results.length) {
        var li = document.createElement("li");
        li.className = "empty";
        li.textContent = input.getAttribute("data-empty");
        out.appendChild(li);
      }
      results.forEach(function (r) {
        var li = document.createElement("li"), a = document.createElement("a");
        a.href = siteLink(r.u);
        var st = document.createElement("strong"); highlight(st, r.t, terms); a.appendChild(st);
        if (r.h) { var w = document.createElement("span"); w.className = "where"; highlight(w, r.h, terms); a.appendChild(w); }
        var sn = document.createElement("span"); sn.className = "snip"; highlight(sn, snippet(r.x, terms), terms); a.appendChild(sn);
        li.appendChild(a);
        out.appendChild(li);
      });
      out.hidden = false;
      sel = -1;
    }
    function run() {
      var q = norm(input.value.trim());
      if (q.length < 2) { close(); return; }
      var terms = q.split(/\s+/).filter(Boolean);
      loadIndex(input.getAttribute("data-index"), input.getAttribute("data-lang")).then(function (list) {
        if (norm(input.value.trim()) !== q) return;
        var scored = [];
        list.forEach(function (e) {
          var score = 0, all = true;
          terms.forEach(function (t) {
            var hit = false;
            if (e.nt.indexOf(t) >= 0) { score += 10; hit = true; }
            if (e.nh.indexOf(t) >= 0) { score += 6; hit = true; }
            var c = e.nx.split(t).length - 1;
            if (c) { score += Math.min(c, 5); hit = true; }
            if (!hit) all = false;
          });
          if (all && score) scored.push([score, e]);
        });
        scored.sort(function (a, b) { return b[0] - a[0]; });
        render(scored.slice(0, 8).map(function (s) { return s[1]; }), terms);
      }, function () { close(); });
    }
    var timer;
    input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(run, 120); });
    input.addEventListener("focus", function () { loadIndex(input.getAttribute("data-index"), input.getAttribute("data-lang")).catch(function () {}); if (input.value.trim().length > 1) run(); });
    input.addEventListener("keydown", function (e) {
      var links = $$("a", out);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!links.length) return;
        e.preventDefault();
        sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach(function (a, i) { a.classList.toggle("sel", i === sel); });
        links[sel].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && links.length) {
        e.preventDefault();
        window.location.href = links[Math.max(sel, 0)].href;
      } else if (e.key === "Escape") {
        close();
        input.blur();
      }
    });
    document.addEventListener("click", function (e) { if (!box.contains(e.target)) close(); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
    var t = e.target, tag = t && t.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || (t && t.isContentEditable)) return;
    var input = $(".search-input");
    if (input && input.offsetParent !== null) { e.preventDefault(); input.focus(); }
    else if (input && doc.querySelector(".side-toggle")) { $(".side-toggle").click(); setTimeout(function () { input.focus(); }, 350); e.preventDefault(); }
  });

  // ---------------------------------------------------------------- consent and Google Analytics
  // Nothing is sent to Google until the visitor presses "Accept". The choice is kept in localStorage
  // ("xirc-consent": "granted" or "denied"); "Cookies" in the footer opens the banner again.
  var gaId = doc.getAttribute("data-ga");
  var banner = $(".consent");
  var gaLoaded = false;
  function gtag() { window.dataLayer.push(arguments); }
  function loadAnalytics() {
    if (gaLoaded || !gaId) return;
    gaLoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = gtag;
    gtag("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied",
                                 analytics_storage: "denied" });
    gtag("consent", "update", { analytics_storage: "granted" });
    gtag("js", new Date());
    gtag("config", gaId, { allow_google_signals: false, allow_ad_personalization_signals: false });
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(gaId);
    document.head.appendChild(s);
  }
  function dropAnalyticsCookies() {
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (name === "_ga" || name.indexOf("_ga_") === 0 || name === "_gid") {
        var host = location.hostname, parts = host.split(".");
        var domains = ["", host, "." + host];
        if (parts.length > 2) domains.push("." + parts.slice(-2).join("."));
        domains.forEach(function (d) {
          document.cookie = name + "=; Max-Age=0; path=/" + (d ? "; domain=" + d : "");
        });
      }
    });
  }
  function choose(value) {
    store("xirc-consent", value);
    if (banner) banner.hidden = true;
    if (value === "granted") loadAnalytics();
    else {
      if (window.gtag) window.gtag("consent", "update", { analytics_storage: "denied" });
      dropAnalyticsCookies();
    }
  }
  if (gaId && banner && location.protocol !== "file:") {
    var chosen = store("xirc-consent");
    if (chosen === "granted") loadAnalytics();
    else if (chosen !== "denied") banner.hidden = false;
    $$("[data-consent]", banner).forEach(function (b) {
      b.addEventListener("click", function () { choose(b.getAttribute("data-consent")); });
    });
    $$("[data-consent-open]").forEach(function (b) {
      b.hidden = false;
      b.addEventListener("click", function () { banner.hidden = false; $("[data-consent='granted']", banner).focus(); });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !banner.hidden && store("xirc-consent")) banner.hidden = true;
    });
  }
})();
