/*
 * Villa 55 walkthrough viewer: pannellum + minimap, floor switcher, room list, smooth walking.
 * Shared by the local tour (CAD/3D/tour/index.html) and the website (built by tools/build_site.py).
 * Data comes from tools/make_tour.py: tour_data(). No dependencies besides lib/pannellum.js.
 *
 *   const tour = VillaTour.mount(element, TOUR, { onClose, onChange(id) });
 *   tour.go("ground-foyer");
 *
 * Pano convention: the image centre looks north (+y); yaw = compass bearing, clockwise.
 */
(function () {
  "use strict";

  var SVGNS = "http://www.w3.org/2000/svg";
  var WIDE_HFOV = 100;
  var FADE = 650;
  var BLOB_CACHE = 14;

  function el(tag, cls, parent, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function sv(tag, attrs, parent) {
    var e = document.createElementNS(SVGNS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function icon(name) {
    var P = {
      rooms: "M4 6h16M4 12h16M4 18h10",
      full: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
      exitfull: "M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5",
      close: "M6 6l12 12M18 6L6 18",
      gyro: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 3v4M12 17v4M3 12h4M17 12h4",
      map: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
      up: "M6 15l6-6 6 6",
      down: "M6 9l6 6 6-6",
      plus: "M12 5v14M5 12h14",
      minus: "M5 12h14"
    };
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + P[name] + '"/></svg>';
  }
  function button(cls, parent, iconName, label) {
    var b = el("button", "vt-btn " + cls, parent);
    b.type = "button";
    b.innerHTML = icon(iconName);
    b.setAttribute("aria-label", label);
    b.title = label;
    return b;
  }
  function angleDiff(a, b) { return Math.abs(((a - b + 540) % 360) - 180); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function VillaTour(root, data, opts) {
    this.root = root;
    this.data = data;
    this.opts = opts || {};
    this.points = {};
    this.order = [];
    var self = this;
    data.points.forEach(function (p) { self.points[p.id] = p; self.order.push(p.id); });
    this.levels = {};
    data.levels.forEach(function (l) { self.levels[l.key] = l; });
    this.blobs = {};       // full-res url -> object URL
    this.blobOrder = [];
    this.fetching = {};    // full-res url -> Promise
    this.shown = {};       // scene id -> url currently configured
    this.ready = false;
    this.current = null;
    this.mapLevel = null;
    var c = navigator.connection || {};
    this.saveData = !!c.saveData || /(^|-)2g|3g/.test(c.effectiveType || "");
    this.build();
  }

  // horizontal field of view that looks natural for this screen shape (portrait phones need less)
  VillaTour.prototype.hfov = function () {
    var r = (this.root.clientWidth || 1) / (this.root.clientHeight || 1);
    return r < 0.8 ? 70 : r < 1.25 ? 88 : WIDE_HFOV;
  };

  VillaTour.prototype.fullUrl = function (p) {
    return (this.saveData && p.mid) ? p.mid : p.pano;
  };

  // ------------------------------------------------------------------------------------ DOM
  VillaTour.prototype.build = function () {
    var self = this, r = this.root;
    r.classList.add("vt");
    r.innerHTML = "";
    this.panoEl = el("div", "vt-pano", r);
    this.panoEl.id = "vt-pano-" + Math.random().toString(36).slice(2, 8);
    this.bar = el("div", "vt-progress", r);

    var top = el("div", "vt-top", r);
    var title = el("div", "vt-title", top);
    this.titleFloor = el("div", "vt-title-floor", title);
    this.titleRoom = el("div", "vt-title-room", title);
    var tools = el("div", "vt-tools", top);
    this.btnRooms = button("vt-b-rooms", tools, "rooms", "Rooms (R)");
    this.btnRooms.innerHTML += "<span>Rooms</span>";
    this.btnGyro = button("vt-b-gyro", tools, "gyro", "Look around by moving your phone");
    this.btnGyro.hidden = true;
    var fsOk = document.fullscreenEnabled || document.webkitFullscreenEnabled;
    this.btnFull = button("vt-b-full", tools, "full", "Fullscreen (F)");
    this.btnFull.hidden = !fsOk;
    if (this.opts.onClose) {
      this.btnClose = button("vt-b-close", tools, "close", "Close (Esc)");
      this.btnClose.onclick = function () { self.opts.onClose(); };
    }

    // minimap
    var map = el("div", "vt-map", r);
    this.mapEl = map;
    var head = el("div", "vt-map-head", map);
    this.floorTabs = el("div", "vt-floors", head);
    this.floorTabs.setAttribute("role", "tablist");
    this.data.levels.forEach(function (l) {
      var b = el("button", "vt-floor", self.floorTabs, l.short || l.name);
      b.type = "button";
      b.dataset.level = l.key;
      b.title = l.name;
      b.onclick = function () { self.goLevel(l.key); };
    });
    this.btnMap = button("vt-b-map", head, "map", "Show / hide map (M)");
    this.btnMap.onclick = function () { map.classList.toggle("vt-map-min"); };
    if (window.matchMedia && window.matchMedia("(max-width: 640px)").matches) map.classList.add("vt-map-min");
    var D = this.data.plot.d, W = this.data.plot.w;
    this.svg = sv("svg", { viewBox: "-0.35 -0.35 " + (W + 0.7) + " " + (D + 0.7), class: "vt-svg",
      role: "img", "aria-label": "Floor plan with viewpoints" }, map);
    this.mapStatic = sv("g", {}, this.svg);
    this.coneG = sv("g", { class: "vt-cone" }, this.svg);
    var R = 2.4;
    this.cone = sv("path", { d: "" }, this.coneG);
    this.coneR = R;
    sv("circle", { r: 0.26, class: "vt-me" }, this.coneG);
    this.dots = sv("g", {}, this.svg);

    // room drawer
    var drawer = el("div", "vt-drawer", r);
    this.drawer = drawer;
    drawer.setAttribute("aria-hidden", "true");
    var dh = el("div", "vt-drawer-head", drawer);
    el("div", "vt-drawer-title", dh, "Rooms");
    var dc = button("vt-b-dclose", dh, "close", "Close room list");
    dc.onclick = function () { self.toggleRooms(false); };
    var list = el("div", "vt-rooms", drawer);
    this.roomButtons = [];
    this.data.levels.forEach(function (l) {
      var seen = {};
      var pts = self.data.points.filter(function (p) { return p.level === l.key; });
      if (!pts.length) return;
      el("div", "vt-rooms-level", list, l.name);
      pts.forEach(function (p) {
        var g = p.group || (p.level + "|" + p.room);
        if (seen[g]) { seen[g].n++; seen[g].count.textContent = seen[g].n + " views"; return; }
        var b = el("button", "vt-room", list);
        b.type = "button";
        b.dataset.id = p.id;
        b.dataset.room = g;
        if (p.thumb) {
          var im = el("img", "", b);
          im.loading = "lazy"; im.alt = ""; im.src = p.thumb;
        } else el("span", "vt-room-ph", b);
        var t = el("span", "vt-room-text", b);
        el("span", "vt-room-name", t, p.room);
        var count = el("span", "vt-room-count", t, "");
        seen[g] = { n: 1, count: count };
        b.onclick = function () { self.toggleRooms(false); self.go(p.id, { fade: true }); };
        self.roomButtons.push(b);
      });
    });
    this.btnRooms.onclick = function () { self.toggleRooms(); };

    this.hint = el("div", "vt-hint", r,
      "Drag to look around · tap a circle to walk there · gold circles take the stairs");
    this.err = el("div", "vt-error", r);
    this.err.hidden = true;

    this.btnFull.onclick = function () { self.toggleFullscreen(); };
    ["fullscreenchange", "webkitfullscreenchange"].forEach(function (ev) {
      document.addEventListener(ev, function () {
        var on = (document.fullscreenElement || document.webkitFullscreenElement) === r;
        self.btnFull.innerHTML = icon(on ? "exitfull" : "full");
      });
    });
    this.btnGyro.onclick = function () {
      if (!self.viewer) return;
      if (self.viewer.isOrientationActive()) self.viewer.stopOrientation();
      else self.viewer.startOrientation();
      setTimeout(function () { self.btnGyro.classList.toggle("on", self.viewer.isOrientationActive()); }, 400);
    };

    this.onKey = this.onKey.bind(this);
    this.onKeyUp = this.onKeyUp.bind(this);
    window.addEventListener("keydown", this.onKey);
    window.addEventListener("keyup", this.onKeyUp);
  };

  VillaTour.prototype.toggleRooms = function (on) {
    if (on == null) on = !this.drawer.classList.contains("open");
    this.drawer.classList.toggle("open", on);
    this.drawer.setAttribute("aria-hidden", on ? "false" : "true");
    if (on) {
      var cur = this.drawer.querySelector(".vt-room.on");
      if (cur) cur.scrollIntoView({ block: "nearest" });
    }
  };

  VillaTour.prototype.toggleFullscreen = function () {
    var r = this.root;
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    } else {
      var f = r.requestFullscreen || r.webkitRequestFullscreen;
      if (f) f.call(r);
    }
  };

  // ------------------------------------------------------------------------------------ minimap
  VillaTour.prototype.drawMap = function (key) {
    if (this.mapLevel === key) return;
    this.mapLevel = key;
    var l = this.levels[key], g = this.mapStatic, self = this, D = this.data.plot.d;
    while (g.firstChild) g.removeChild(g.firstChild);
    while (this.dots.firstChild) this.dots.removeChild(this.dots.firstChild);
    if (!l) return;
    if (l.outline) sv("path", { d: l.outline, class: "vt-m-floor" + (l.ghost ? " ghost" : "") }, g);
    if (l.stair) sv("path", { d: l.stair, class: "vt-m-stair" }, g);
    if (l.walls) sv("path", { d: l.walls, class: "vt-m-wall" }, g);
    if (l.windows) sv("path", { d: l.windows, class: "vt-m-window" }, g);
    if (l.doors) sv("path", { d: l.doors, class: "vt-m-door" }, g);
    (l.rooms || []).forEach(function (rm) {
      if (/lift|planter|bay window|wardrobe|pooja/i.test(rm.name)) return;
      var t = sv("text", { x: rm.x, y: D - rm.y + 0.55, class: "vt-m-label" }, g);
      t.textContent = rm.name.replace(/\s*\/\s*/g, " / ");
    });
    this.data.points.forEach(function (p) {
      if (p.level !== key) return;
      var c = sv("circle", { cx: p.x, cy: D - p.y, r: 0.24, class: "vt-m-dot", tabindex: "-1" }, self.dots);
      c.dataset.id = p.id;
      var tt = sv("title", {}, c);
      tt.textContent = p.room;
      c.addEventListener("click", function () { self.go(p.id, { fade: true }); });
    });
    this.markMap();
    Array.prototype.forEach.call(this.floorTabs.children, function (b) {
      b.classList.toggle("on", b.dataset.level === key);
      b.setAttribute("aria-selected", b.dataset.level === key ? "true" : "false");
    });
  };

  VillaTour.prototype.markMap = function () {
    var cur = this.current;
    Array.prototype.forEach.call(this.dots.children, function (c) {
      c.classList.toggle("on", c.dataset.id === cur);
    });
    var p = this.points[cur];
    this.coneG.style.display = (p && p.level === this.mapLevel) ? "" : "none";
  };

  VillaTour.prototype.updateCone = function () {
    var v = this.viewer, p = this.points[this.current];
    if (!v || !p) return;
    var yaw = v.getYaw(), h = v.getHfov();
    if (yaw === this._yaw && h === this._h && p === this._p) return;
    this._yaw = yaw; this._h = h; this._p = p;
    var half = Math.min(h, 170) / 2 * Math.PI / 180, R = this.coneR;
    var x = R * Math.sin(half), y = -R * Math.cos(half);
    this.cone.setAttribute("d", "M0 0L" + (-x) + " " + y + "A" + R + " " + R + " 0 0 1 " + x + " " + y + "Z");
    this.coneG.setAttribute("transform", "translate(" + p.x + " " + (this.data.plot.d - p.y) + ") rotate(" + yaw + ")");
  };

  // ------------------------------------------------------------------------------------ scenes
  VillaTour.prototype.hotspots = function (p) {
    var self = this;
    return p.links.filter(function (l) { return self.points[l.to]; }).map(function (l) {
      return {
        pitch: l.pitch, yaw: l.yaw, cssClass: "vt-hs vt-hs-" + l.kind,
        createTooltipFunc: function (div) { self.decorate(div, p, l); },
        createTooltipArgs: l
      };
    });
  };

  VillaTour.prototype.decorate = function (div, from, l) {
    var self = this, to = this.points[l.to];
    var ring = el("span", "vt-hs-ring", div);
    if (l.kind !== "walk") ring.innerHTML = icon(l.kind === "up" ? "up" : "down");
    var label = l.kind === "walk" ? to.room : l.label;
    var lab = el("span", "vt-hs-label", div, label);
    if (l.kind === "walk" && l.d) el("span", "vt-hs-dist", lab, " " + l.d.toFixed(1) + " m");
    if (l.kind === "walk" && (to.group || to.room) === (from.group || from.room)) div.classList.add("vt-hs-same");
    div.setAttribute("role", "button");
    div.setAttribute("aria-label", (l.kind === "walk" ? "Walk to " : "") + label);
    var fired = 0;
    function act(e) {
      e.preventDefault(); e.stopPropagation();
      if (Date.now() - fired < 600) return;
      fired = Date.now();
      self.follow(l);
    }
    div.addEventListener("click", act);
    div.addEventListener("touchend", act);
  };

  VillaTour.prototype.sceneConfig = function (p, url) {
    return { type: "equirectangular", panorama: url, hotSpots: this.hotspots(p),
             yaw: p.heading || 0, pitch: 0, hfov: this.hfov() };
  };

  VillaTour.prototype.urlFor = function (p) {
    var full = this.fullUrl(p);
    if (this.blobs[full]) return this.blobs[full];
    return p.preview || full;
  };

  VillaTour.prototype.fetchFull = function (p) {
    var self = this, url = this.fullUrl(p);
    if (this.blobs[url]) return Promise.resolve(this.blobs[url]);
    if (this.fetching[url]) return this.fetching[url];
    if (!window.fetch || !window.URL || !URL.createObjectURL) return Promise.resolve(url);
    var pr = fetch(url).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.blob();
    }).then(function (b) {
      var u = URL.createObjectURL(b);
      self.blobs[url] = u;
      self.blobOrder.push(url);
      // keep memory bounded: forget the oldest panoramas that aren't on screen
      while (self.blobOrder.length > BLOB_CACHE) {
        var old = self.blobOrder.shift();
        var inUse = false;
        for (var k in self.shown) if (self.shown[k] === self.blobs[old] && k === self.current) inUse = true;
        if (inUse) { self.blobOrder.push(old); break; }
        URL.revokeObjectURL(self.blobs[old]);
        delete self.blobs[old];
      }
      delete self.fetching[url];
      return u;
    }).catch(function () { delete self.fetching[url]; return url; });
    this.fetching[url] = pr;
    return pr;
  };

  VillaTour.prototype.mount = function (firstId) {
    var self = this;
    var p = this.points[firstId] || this.points[this.data.first] || this.points[this.order[0]];
    var scenes = {};
    this.order.forEach(function (id) {
      var q = self.points[id];
      scenes[id] = self.sceneConfig(q, q === p ? self.urlFor(q) : (q.preview || self.fullUrl(q)));
    });
    this.shown[p.id] = scenes[p.id].panorama;
    this.current = p.id;
    this.viewer = pannellum.viewer(this.panoEl.id, {
      "default": {
        firstScene: p.id, sceneFadeDuration: FADE, autoLoad: true, showControls: false,
        compass: false, hfov: this.hfov(), minHfov: 35, maxHfov: 120, friction: 0.12,
        disableKeyboardCtrl: true, mouseZoom: true, doubleClickZoom: true, crossOrigin: "anonymous"
      },
      scenes: scenes
    });
    var v = this.viewer;
    v.on("load", function () { self.onLoad(); });
    v.on("error", function (msg) { self.onError(msg); });
    v.on("mousedown", function () { self.hideHint(); });
    v.on("touchstart", function () { self.hideHint(); });
    v.on("animatefinished", function () { self.maybeUpgrade(); });
    this.btnGyro.hidden = !v.isOrientationSupported();
    this.loading(true);
    this.afterChange(p.id);
    var loop = function () {
      if (self.destroyed) return;
      if (self.keyRot && self.viewer) {
        var now = performance.now(), dt = Math.min(0.05, (now - (self._kt || now)) / 1000);
        self._kt = now;
        self.viewer.setYaw(self.viewer.getYaw() + self.keyRot * 70 * dt, false);
      } else self._kt = 0;
      self.updateCone();
      self.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
    setTimeout(function () { self.hideHint(); }, 9000);
    if (this.shown[p.id] !== this.fullUrl(p)) this.fetchFull(p).then(function () { self.maybeUpgrade(); });
  };

  VillaTour.prototype.hideHint = function () { this.hint.classList.add("gone"); };

  VillaTour.prototype.loading = function (on) { this.bar.classList.toggle("on", !!on); };

  VillaTour.prototype.onLoad = function () {
    var self = this;
    this.ready = true;
    this.err.hidden = true;
    this.loading(!this.blobs[this.fullUrl(this.points[this.current])]);
    if (this.zoomIn) {
      this.zoomIn = false;
      var self2 = this;
      this.viewer.setHfov(this.hfov(), 700, function () { self2.maybeUpgrade(); });
      this._zooming = true;
      setTimeout(function () { self2._zooming = false; self2.maybeUpgrade(); }, 750);
    }
    if (this.pending) {
      var pd = this.pending;
      this.pending = null;
      this.go(pd[0], pd[1]);
      return;
    }
    this.maybeUpgrade();
    clearTimeout(this._pre);
    this._pre = setTimeout(function () { self.preload(); }, 300);
  };

  VillaTour.prototype.onError = function (msg) {
    this.ready = true;
    this.loading(false);
    this.err.hidden = false;
    this.err.textContent = "This view could not be loaded. " + (msg || "") + " Try another room.";
  };

  // swap the quick preview for the full-resolution panorama once it is here
  VillaTour.prototype.maybeUpgrade = function () {
    var id = this.current, p = this.points[id];
    if (!p || !this.ready || !this.viewer) return;
    var full = this.fullUrl(p), blob = this.blobs[full];
    if (!blob || this.shown[id] === blob) { if (blob) this.loading(false); return; }
    var v = this.viewer;
    if (v.getScene() !== id || this._zooming || this.moving) return;
    this.shown[id] = blob;
    var cfg = this.sceneConfig(p, blob);
    v.addScene(id, cfg);
    this.ready = false;
    this.upgrading = true;
    v.loadScene(id, v.getPitch(), v.getYaw(), v.getHfov());
  };

  VillaTour.prototype.preload = function () {
    var self = this, p = this.points[this.current];
    if (!p) return;
    var links = p.links.slice().sort(function (a, b) { return (a.d || 0) - (b.d || 0); });
    links.forEach(function (l) {
      var q = self.points[l.to];
      if (q && q.preview) { var im = new Image(); im.src = q.preview; }
    });
    if (this.saveData) return;
    var queue = links.slice(0, 4).map(function (l) { return self.points[l.to]; }).filter(Boolean);
    var next = function () {
      var q = queue.shift();
      if (q) self.fetchFull(q).then(next);
    };
    next(); next();
  };

  // ------------------------------------------------------------------------------------ moving
  VillaTour.prototype.follow = function (l) {
    var self = this, v = this.viewer;
    if (!v || this.moving) return;
    this.hideHint();
    this.moving = true;
    var to = this.points[l.to];
    var face = l.kind === "walk" ? l.yaw : (to.heading != null ? to.heading : v.getYaw());
    // a short dolly towards the hotspot, then fade into the next room
    v.lookAt(clamp(l.pitch * 0.4, -20, 20), l.yaw, Math.max(45, v.getHfov() * 0.62), 420, function () {
      self.moving = false;
      self.go(l.to, { yaw: face, pitch: 0, zoom: true });
    });
    setTimeout(function () {
      if (self.moving) { self.moving = false; self.go(l.to, { yaw: face, pitch: 0, zoom: true }); }
    }, 900);
  };

  VillaTour.prototype.go = function (id, o) {
    var p = this.points[id];
    o = o || {};
    if (!p) return false;
    if (!this.viewer) { this.mount(id); return true; }
    if (!this.ready) { this.pending = [id, o]; return true; }
    if (id === this.current && !o.force) {
      if (o.yaw != null) this.viewer.setYaw(o.yaw, 500);
      return true;
    }
    var v = this.viewer, url = this.urlFor(p);
    if (this.shown[id] !== url) {
      v.addScene(id, this.sceneConfig(p, url));
      this.shown[id] = url;
    }
    this.ready = false;
    this.zoomIn = !!o.zoom;
    var yaw = o.yaw != null ? o.yaw : (p.heading != null ? p.heading : v.getYaw());
    v.loadScene(id, o.pitch != null ? o.pitch : 0, yaw, o.zoom ? this.hfov() * 0.72 : this.hfov());
    this.current = id;
    this.loading(true);
    this.afterChange(id);
    var self = this;
    if (url !== this.blobs[this.fullUrl(p)]) this.fetchFull(p).then(function () { self.maybeUpgrade(); });
    return true;
  };

  VillaTour.prototype.goLevel = function (key) {
    var cur = this.points[this.current];
    if (cur && cur.level === key) return;
    // arrive where the stairs come up on that floor, else the first view of the floor
    var stairTarget = null, self = this;
    this.data.points.forEach(function (p) {
      p.links.forEach(function (l) {
        if (l.kind !== "walk" && self.points[l.to] && self.points[l.to].level === key && !stairTarget) stairTarget = l.to;
      });
    });
    var first = this.data.points.filter(function (p) { return p.level === key; })[0];
    var id = stairTarget || (first && first.id);
    if (id) this.go(id, { fade: true });
  };

  VillaTour.prototype.afterChange = function (id) {
    var p = this.points[id], l = this.levels[p.level];
    this.titleFloor.textContent = l ? l.name : p.level;
    this.titleRoom.textContent = p.room;
    this.drawMap(p.level);
    this.markMap();
    var key = p.group || (p.level + "|" + p.room);
    this.roomButtons.forEach(function (b) { b.classList.toggle("on", b.dataset.room === key); });
    if (this.opts.onChange) this.opts.onChange(id, p);
  };

  // ------------------------------------------------------------------------------------ keys
  VillaTour.prototype.onKey = function (e) {
    if (!this.viewer || this.active === false) return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    var t = e.target && e.target.tagName;
    if (t === "INPUT" || t === "TEXTAREA" || t === "SELECT") return;
    var v = this.viewer, k = e.key;
    if (k === "ArrowLeft" || k === "a" || k === "A") { this.keyRot = -1; this.hideHint(); }
    else if (k === "ArrowRight" || k === "d" || k === "D") { this.keyRot = 1; this.hideHint(); }
    else if (k === "ArrowUp" || k === "w" || k === "W") this.forward();
    else if (k === "ArrowDown" || k === "s" || k === "S") v.setYaw(v.getYaw() + 180, 700);
    else if (k === "PageUp" || k === "PageDown") this.stairs(k === "PageUp" ? "up" : "down");
    else if (k === "+" || k === "=") v.setHfov(v.getHfov() - 12, 250);
    else if (k === "-" || k === "_") v.setHfov(v.getHfov() + 12, 250);
    else if (k === "f" || k === "F") { if (!this.btnFull.hidden) this.toggleFullscreen(); }
    else if (k === "m" || k === "M") this.mapEl.classList.toggle("vt-map-min");
    else if (k === "r" || k === "R") this.toggleRooms();
    else if (k === "Escape") {
      if (this.drawer.classList.contains("open")) this.toggleRooms(false);
      else if (this.opts.onClose && !(document.fullscreenElement || document.webkitFullscreenElement)) this.opts.onClose();
      else return;
    } else return;
    e.preventDefault();
  };
  VillaTour.prototype.onKeyUp = function (e) {
    if (/^(ArrowLeft|ArrowRight|a|A|d|D)$/.test(e.key)) this.keyRot = 0;
  };

  // walk to the hotspot closest to where you are looking
  VillaTour.prototype.forward = function () {
    var p = this.points[this.current], yaw = this.viewer.getYaw(), best = null;
    p.links.forEach(function (l) {
      if (l.kind !== "walk") return;
      var d = angleDiff(l.yaw, yaw);
      if (d < 40 && (!best || d < best[0])) best = [d, l];
    });
    if (best) this.follow(best[1]);
  };
  VillaTour.prototype.stairs = function (dir) {
    var p = this.points[this.current], l = p.links.filter(function (x) { return x.kind === dir; })[0];
    if (l) this.follow(l);
    else {
      var cur = this.levels[p.level], i = this.data.levels.indexOf(cur) + (dir === "up" ? 1 : -1);
      if (this.data.levels[i]) this.goLevel(this.data.levels[i].key);
    }
  };

  VillaTour.prototype.resize = function () {
    window.dispatchEvent(new Event("resize"));
  };

  VillaTour.prototype.destroy = function () {
    this.destroyed = true;
    cancelAnimationFrame(this.raf);
    window.removeEventListener("keydown", this.onKey);
    window.removeEventListener("keyup", this.onKeyUp);
    if (this.viewer) this.viewer.destroy();
    for (var k in this.blobs) URL.revokeObjectURL(this.blobs[k]);
  };

  window.VillaTour = {
    mount: function (root, data, opts) {
      var t = new VillaTour(root, data, opts);
      return t;
    }
  };
})();
