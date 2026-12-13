/* Villa 55 website: walkthrough cards, tour overlay + deep links, gallery + lightbox, floor plans. */
(function () {
  "use strict";
  var V = window.VILLA;
  if (!V) return;
  var T = V.tour;
  var $ = function (id) { return document.getElementById(id); };
  function el(tag, cls, parent, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  var points = {};
  T.points.forEach(function (p) { points[p.id] = p; });
  var levelName = {};
  T.levels.forEach(function (l) { levelName[l.key] = l.name; });

  // ------------------------------------------------------------------------------ nav
  var nav = $("nav"), hero = document.querySelector(".hero");
  function navState() { nav.classList.toggle("solid", window.scrollY > (hero ? hero.offsetHeight - 80 : 10)); }
  window.addEventListener("scroll", navState, { passive: true });
  navState();

  // ------------------------------------------------------------------------------ walkthrough cards
  (function () {
    var wrap = $("walk-floors");
    T.levels.forEach(function (l) {
      var pts = T.points.filter(function (p) { return p.level === l.key; });
      if (!pts.length) return;
      var rooms = [], seen = {};
      pts.forEach(function (p) {
        var g = p.group || p.room;
        if (seen[g]) { seen[g].n++; return; }
        seen[g] = { p: p, n: 1 };
        rooms.push(seen[g]);
      });
      var row = el("div", "floor-row reveal", wrap);
      var h = el("h3", "", row, l.name);
      el("span", "", h, rooms.length + (rooms.length === 1 ? " space" : " spaces"));
      var cards = el("div", "cards", row);
      rooms.forEach(function (r) {
        var a = el("a", "card", cards);
        a.href = "#tour/" + encodeURIComponent(r.p.id);
        var im = el("span", "card-img", a);
        var img = el("img", "", im);
        img.loading = "lazy"; img.decoding = "async"; img.alt = ""; img.src = r.p.thumb || r.p.preview || r.p.pano;
        img.width = 480; img.height = 270;
        el("span", "card-name", a, r.p.room);
        el("span", "card-meta", a, r.n > 1 ? r.n + " views" : "360° view");
      });
    });
    var first = points[T.first];
    var pano = $("walk-hero-pano");
    if (first && pano) {
      pano.style.backgroundImage = "url('" + (first.preview || first.pano) + "')";
      var size = function () { pano.style.setProperty("--pw", (pano.offsetHeight * 2) + "px"); };
      size();
      window.addEventListener("resize", size);
    }
  })();

  // ------------------------------------------------------------------------------ tour overlay
  var overlay = $("tour"), tour = null, libs = null, openedHere = false, lastScroll = 0;
  function loadLibs() {
    if (libs) return libs;
    var b = document.body.dataset;
    function css(href) {
      var l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.appendChild(l);
    }
    function js(src) {
      return new Promise(function (ok, bad) {
        var s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = bad; document.head.appendChild(s);
      });
    }
    css("lib/pannellum.css?v=" + b.vPcss);
    css("lib/villa-tour.css?v=" + b.vTourcss);
    libs = js("lib/pannellum.js?v=" + b.vPjs).then(function () { return js("lib/villa-tour.js?v=" + b.vTourjs); });
    return libs;
  }
  function openTour(id) {
    if (!points[id]) id = T.first;
    if (overlay.hidden) {
      lastScroll = window.scrollY;
      overlay.hidden = false;
      document.body.classList.add("locked");
    }
    loadLibs().then(function () {
      if (!tour) {
        tour = window.VillaTour.mount(overlay, T, {
          onClose: closeTour,
          onChange: function (pid) {
            if (!overlay.hidden) history.replaceState(history.state, "", "#tour/" + pid);
          }
        });
      }
      window.villaTour = tour;  // handy from the browser console
      tour.active = true;
      tour.resize();
      tour.go(id, { fade: true });
    }, function () {
      overlay.innerHTML = '<p style="color:#fff;padding:24px">The viewer could not be loaded.</p>';
    });
  }
  function closeTour() {
    if (openedHere) { openedHere = false; history.back(); return; }
    history.replaceState(null, "", "#walkthrough");
    hideTour();
  }
  function hideTour() {
    if (overlay.hidden) return;
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    }
    overlay.hidden = true;
    document.body.classList.remove("locked");
    if (tour) tour.active = false;
    window.scrollTo(0, lastScroll);
  }
  function route() {
    var m = /^#tour(?:\/(.*))?$/.exec(location.hash);
    if (m) openTour(decodeURIComponent(m[1] || ""));
    else hideTour();
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#tour"]');
    if (a && overlay.hidden) openedHere = true;
  });
  window.addEventListener("hashchange", route);
  route();

  // ------------------------------------------------------------------------------ lightbox
  var lb = $("lb"), lbImg = $("lb-img"), lbCap = $("lb-cap"), lbList = [], lbI = 0, lbReturn = null;
  function srcset(it) { return it.srcset.map(function (s) { return s[0] + " " + s[1] + "w"; }).join(", "); }
  function lbShow(i) {
    lbI = (i + lbList.length) % lbList.length;
    var it = lbList[lbI];
    lbImg.classList.add("loading");
    lbImg.onload = function () { lbImg.classList.remove("loading"); };
    lbImg.removeAttribute("srcset");
    if (it.srcset) { lbImg.sizes = "100vw"; lbImg.srcset = srcset(it); }
    lbImg.src = it.src;
    lbImg.alt = it.title;
    lbCap.textContent = it.title;
    var small = el("small", "", lbCap, (it.group ? it.group + " · " : "") + (lbI + 1) + " / " + lbList.length);
    if (it.tour) {
      small.appendChild(document.createTextNode(" · "));
      var a = el("a", "", small, "Open the 360° view");
      a.href = "#tour/" + encodeURIComponent(it.tour);
      a.onclick = function () { lbClose(); };
    }
    $("lb-prev").hidden = $("lb-next").hidden = lbList.length < 2;
    // warm the neighbours
    [lbI + 1, lbI - 1].forEach(function (j) {
      var n = lbList[(j + lbList.length) % lbList.length];
      if (n && n !== it) { var im = new Image(); if (n.srcset) { im.sizes = "100vw"; im.srcset = srcset(n); } im.src = n.src; }
    });
  }
  function lbOpen(list, i, from) {
    lbList = list; lbReturn = from || null;
    lb.hidden = false;
    document.body.classList.add("locked");
    lbShow(i);
    $("lb-close").focus();
  }
  function lbClose() {
    if (lb.hidden) return;
    lb.hidden = true;
    if (overlay.hidden) document.body.classList.remove("locked");
    if (lbReturn) lbReturn.focus();
  }
  $("lb-prev").onclick = function () { lbShow(lbI - 1); };
  $("lb-next").onclick = function () { lbShow(lbI + 1); };
  $("lb-close").onclick = lbClose;
  lb.addEventListener("click", function (e) { if (e.target === lb || e.target.classList.contains("lb-fig")) lbClose(); });
  document.addEventListener("keydown", function (e) {
    if (lb.hidden) return;
    if (e.key === "ArrowRight") lbShow(lbI + 1);
    else if (e.key === "ArrowLeft") lbShow(lbI - 1);
    else if (e.key === "Escape") lbClose();
    else return;
    e.preventDefault();
  });
  (function swipe() {
    var x0 = null, y0 = 0, t0 = 0;
    lb.addEventListener("pointerdown", function (e) { x0 = e.clientX; y0 = e.clientY; t0 = Date.now(); });
    lb.addEventListener("pointerup", function (e) {
      if (x0 == null) return;
      var dx = e.clientX - x0, dy = e.clientY - y0;
      x0 = null;
      if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5 && Date.now() - t0 < 800) lbShow(lbI + (dx < 0 ? 1 : -1));
    });
  })();

  // ------------------------------------------------------------------------------ gallery
  (function () {
    var grid = $("gallery-grid"), chips = $("gallery-chips"), items = V.gallery || [];
    if (!items.length) { $("gallery").hidden = true; return; }
    var groups = [];
    items.forEach(function (it) { if (groups.indexOf(it.group) < 0) groups.push(it.group); });
    var visible = items.slice();
    var tiles = items.map(function (it, i) {
      var f = el("figure", "tile reveal", grid);
      var b = el("button", "", f);
      b.type = "button";
      b.setAttribute("aria-label", "Enlarge: " + it.title);
      var img = el("img", "", b);
      img.loading = "lazy"; img.decoding = "async"; img.alt = it.title;
      img.width = it.w; img.height = it.h;
      img.sizes = "(min-width: 1000px) 33vw, (min-width: 600px) 50vw, 100vw";
      img.srcset = srcset(it);
      img.src = it.thumb;
      var cap = el("figcaption", "", f);
      var t = el("span", "", cap, it.title + " ");
      el("small", "", t, it.group);
      if (it.tour) {
        var a = el("a", "t360", cap, "360°");
        a.href = "#tour/" + encodeURIComponent(it.tour);
        a.title = "Open the 360° view of this room";
      }
      b.onclick = function () { lbOpen(visible, visible.indexOf(it), b); };
      return f;
    });
    function filter(g) {
      visible = items.filter(function (it) { return !g || it.group === g; });
      tiles.forEach(function (f, i) { f.hidden = !!g && items[i].group !== g; f.classList.add("in"); });
      Array.prototype.forEach.call(chips.children, function (c) {
        c.classList.toggle("on", (c.dataset.g || "") === (g || ""));
        c.setAttribute("aria-selected", c.classList.contains("on") ? "true" : "false");
      });
    }
    [""].concat(groups).forEach(function (g) {
      var c = el("button", "chip", chips, g || "All");
      c.type = "button"; c.dataset.g = g; c.setAttribute("role", "tab");
      c.onclick = function () { filter(g); };
    });
    filter("");
  })();

  // ------------------------------------------------------------------------------ plans
  (function () {
    var plans = V.plans || [];
    if (!plans.length) { $("plans").hidden = true; return; }
    var tabs = $("plan-tabs"), fig = $("plan-fig"), side = $("plan-rooms");
    var SKIP = /lift|planter|bay window|wardrobe|pooja/i;
    var icon = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><ellipse cx="12" cy="12" rx="8" ry="3"/></svg>';
    function show(k) {
      var pl = plans.filter(function (p) { return p.key === k; })[0] || plans[0];
      Array.prototype.forEach.call(tabs.children, function (t) {
        t.classList.toggle("on", t.dataset.k === pl.key);
        t.setAttribute("aria-selected", t.dataset.k === pl.key ? "true" : "false");
      });
      fig.innerHTML = "";
      var img = el("img", "", fig);
      img.alt = pl.name + " plan";
      img.width = pl.w; img.height = pl.h;
      img.srcset = pl.src800 + " 800w, " + pl.src + " 1600w";
      img.sizes = "(min-width: 900px) 60vw, 100vw";
      img.src = pl.src;
      img.onclick = function () { lbOpen([{ title: pl.name, src: pl.src, group: "Floor plan" }], 0, img); };
      var e = pl.extent, pins = {};
      side.innerHTML = "";
      el("h3", "", side, pl.name);
      el("p", "", side, "Rooms with a 360° view are marked on the plan.");
      var ul = el("ul", "room-list", side);
      pl.rooms.forEach(function (r) {
        if (SKIP.test(r.name)) return;
        var li = el("li", "", ul);
        if (r.tour) {
          var pin = el("button", "pin", fig);
          pin.type = "button";
          pin.innerHTML = icon;
          pin.dataset.name = r.name;
          pin.setAttribute("aria-label", "360° view: " + r.name);
          pin.style.left = ((r.x - e[0]) / (e[2] - e[0]) * 100) + "%";
          pin.style.top = ((1 - (r.y - e[1]) / (e[3] - e[1])) * 100) + "%";
          pin.onclick = function () { location.hash = "tour/" + r.tour; };
          pins[r.name] = pin;
          var a = el("a", "", li);
          a.href = "#tour/" + encodeURIComponent(r.tour);
          el("span", "", a, r.name).style.cssText = "padding:0;color:inherit";
          el("em", "", a, "360° →");
          a.onmouseenter = a.onfocus = function () { pin.classList.add("hl"); };
          a.onmouseleave = a.onblur = function () { pin.classList.remove("hl"); };
        } else {
          el("span", "", li, r.name);
        }
      });
    }
    plans.forEach(function (p) {
      var t = el("button", "tab", tabs, p.name.replace(/ floor$/i, ""));
      t.type = "button"; t.dataset.k = p.key; t.setAttribute("role", "tab");
      t.onclick = function () { show(p.key); };
    });
    show(plans[0].key);
  })();

  // ------------------------------------------------------------------------------ reveal on scroll
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    document.querySelectorAll(".reveal").forEach(function (n) { io.observe(n); });
  } else {
    document.querySelectorAll(".reveal").forEach(function (n) { n.classList.add("in"); });
  }
})();
