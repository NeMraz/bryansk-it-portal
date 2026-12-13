(function () {
  var reducedQuery =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  function isReduced() {
    return !!(reducedQuery && reducedQuery.matches);
  }

  var WARP_JUMP_KEY = "it32:warp_jump";
  var warpVeil = document.getElementById("cosmic-warp-veil");

  function isWarpEnabled() {
    if (isReduced()) return false;
    try {
      if (localStorage.getItem("it32:cosmic_warp") === "off") return false;
    } catch (e) {}
    return document.documentElement.getAttribute("data-warp") !== "off";
  }

  function playCosmicScanArrival() {
    if (!warpVeil || !isWarpEnabled()) return;

    while (warpVeil.firstChild) warpVeil.removeChild(warpVeil.firstChild);
    warpVeil.hidden = false;

    var vignette = document.createElement("span");
    vignette.className = "cosmic-warp-vignette";

    var beam = document.createElement("span");
    beam.className = "cosmic-warp-beam";

    var bodyEl = document.getElementById("site-body");
    var sector = (bodyEl && bodyEl.getAttribute("data-sector")) || "portal";
    var badge = document.createElement("span");
    badge.className = "cosmic-warp-badge";
    badge.textContent = "SECTOR // " + sector.toUpperCase();

    warpVeil.appendChild(vignette);
    warpVeil.appendChild(beam);
    warpVeil.appendChild(badge);

    function clearVeil() {
      warpVeil.hidden = true;
      while (warpVeil.firstChild) warpVeil.removeChild(warpVeil.firstChild);
    }

    setTimeout(clearVeil, 440);
  }

  function recordWarpDeparture() {
    if (!isWarpEnabled()) {
      try { sessionStorage.removeItem(WARP_JUMP_KEY); } catch (e) {}
      return;
    }
    try {
      sessionStorage.setItem(WARP_JUMP_KEY, String(Date.now()));
    } catch (e) {}
  }

  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var link = e.target && e.target.closest ? e.target.closest("a[href]") : null;
    if (!link) return;
    if (link.target && link.target !== "_self") return;
    if (link.hasAttribute("download")) return;
    var href = link.getAttribute("href") || "";
    if (!href || href.charAt(0) === "#" || href.indexOf("javascript:") === 0 || href.indexOf("mailto:") === 0) return;
    try {
      var targetUrl = new URL(link.href, window.location.href);
      if (targetUrl.origin !== window.location.origin) return;
      if (targetUrl.pathname === window.location.pathname && targetUrl.search === window.location.search && targetUrl.hash) return;
    } catch (err) {
      return;
    }
    recordWarpDeparture();
  });

  window.addEventListener("pageswap", function (e) {
    if (e.viewTransition && !isWarpEnabled()) {
      e.viewTransition.skipTransition();
      return;
    }
    recordWarpDeparture();
  });

  var arrivalPlayed = false;
  function maybePlayArrivalWarp() {
    if (arrivalPlayed) return;
    var ts = 0;
    try {
      ts = parseInt(sessionStorage.getItem(WARP_JUMP_KEY) || "0", 10);
      sessionStorage.removeItem(WARP_JUMP_KEY);
    } catch (e) {}
    if (ts && Date.now() - ts < 3000 && isWarpEnabled()) {
      arrivalPlayed = true;
      requestAnimationFrame(playCosmicScanArrival);
    }
  }

  window.addEventListener("pagereveal", function (e) {
    if (e.viewTransition) {
      if (!isWarpEnabled()) {
        e.viewTransition.skipTransition();
        return;
      }
      if (e.viewTransition.ready) e.viewTransition.ready.catch(function () {});
      if (e.viewTransition.finished) e.viewTransition.finished.catch(function () {});
    }
    maybePlayArrivalWarp();
  });

  maybePlayArrivalWarp();

  /* ---------- 1. Орбитальные импульсные кольца при клике (Shockwaves) ---------- */
  var SHOCK_SELECTOR =
    ".btn, .btn-outline, .psys-pill, .psys-tag-chip, [data-prof-tab], #chat-send-btn, .vote-btn";

  document.addEventListener("pointerdown", function (e) {
    if (isReduced() || e.button !== 0) return;
    var target = e.target && e.target.closest ? e.target.closest(SHOCK_SELECTOR) : null;
    if (!target || target.disabled) return;

    var x = e.clientX;
    var y = e.clientY;
    if (!x && !y) {
      var rect = target.getBoundingClientRect();
      x = rect.left + rect.width / 2;
      y = rect.top + rect.height / 2;
    }

    var layer = document.createElement("span");
    layer.className = "fx-shockwave";
    layer.style.left = x + "px";
    layer.style.top = y + "px";

    var ring = document.createElement("span");
    ring.className = "fx-shockwave-ring";
    layer.appendChild(ring);

    for (var i = 0; i < 6; i++) {
      var spark = document.createElement("span");
      spark.className = "fx-shockwave-spark";
      var angle = (Math.PI * 2 * i) / 6 + (Math.random() - 0.5) * 0.35;
      var dist = 20 + Math.random() * 14;
      spark.style.setProperty("--sx", Math.cos(angle) * dist + "px");
      spark.style.setProperty("--sy", Math.sin(angle) * dist + "px");
      layer.appendChild(spark);
    }

    document.body.appendChild(layer);

    if (typeof ring.animate === "function") {
      var anim = ring.animate(
        [
          { transform: "translate(-50%, -50%) scale(0.2)", opacity: 0.9 },
          { transform: "translate(-50%, -50%) scale(1.8)", opacity: 0 },
        ],
        { duration: 420, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
      );
      layer.querySelectorAll(".fx-shockwave-spark").forEach(function (sp) {
        var sx = sp.style.getPropertyValue("--sx");
        var sy = sp.style.getPropertyValue("--sy");
        sp.animate(
          [
            { transform: "translate(-50%, -50%) scale(1)", opacity: 0.95 },
            { transform: "translate(calc(-50% + " + sx + "), calc(-50% + " + sy + ")) scale(0.2)", opacity: 0 },
          ],
          { duration: 400, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
        );
      });
      anim.onfinish = function () {
        if (layer.parentNode) layer.parentNode.removeChild(layer);
      };
    } else {
      setTimeout(function () {
        if (layer.parentNode) layer.parentNode.removeChild(layer);
      }, 450);
    }
  }, { passive: true });

  /* ---------- 2. Голографический 3D-блик Карточки-пропуска ---------- */
  var passWrap = document.getElementById("prof-pass-canvas-wrap");
  if (passWrap) {
    passWrap.addEventListener("pointermove", function (e) {
      if (isReduced()) return;
      var rect = passWrap.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var nx = (e.clientX - rect.left) / rect.width;
      var ny = (e.clientY - rect.top) / rect.height;
      var rx = (0.5 - ny) * 10;
      var ry = (nx - 0.5) * 12;
      passWrap.style.setProperty("--pass-rx", rx.toFixed(2) + "deg");
      passWrap.style.setProperty("--pass-ry", ry.toFixed(2) + "deg");
      passWrap.style.setProperty("--pass-gx", (nx * 100).toFixed(1) + "%");
      passWrap.style.setProperty("--pass-gy", (ny * 100).toFixed(1) + "%");
      passWrap.classList.add("is-tilting");
    }, { passive: true });

    passWrap.addEventListener("pointerleave", function () {
      passWrap.style.setProperty("--pass-rx", "0deg");
      passWrap.style.setProperty("--pass-ry", "0deg");
      passWrap.classList.remove("is-tilting");
    });
  }

  /* ---------- 3. Телеметрия скролла и защита от наезда боковых рельс ---------- */
  var edgeRailLeft = document.getElementById("edge-rail-left");
  var edgeRailRight = document.getElementById("edge-rail-right");
  var edgeSpaceLayer = document.getElementById("edge-space-layer");
  var edgePageCanvas = document.getElementById("edge-page-canvas");
  var siteBody = document.getElementById("site-body");
  var siteMain = document.getElementById("site-main");
  var edgePct = document.getElementById("edge-scroll-pct");
  var edgeTopBtn = document.getElementById("edge-scroll-top");
  var marginRoom = {
    left: 0,
    right: 0,
    mainLeft: 0,
    mainRight: 0,
    vw: 0,
    vh: 0,
    bodyHeight: 800,
    ok: false,
  };

  function syncEdgeClearance() {
    if (!siteMain) return;
    // Сначала снимаем is-crowded на время расчёта, чтобы измерить реальные поля
    if (edgeRailLeft) edgeRailLeft.classList.remove("is-crowded");
    if (edgeRailRight) edgeRailRight.classList.remove("is-crowded");
    if (edgeSpaceLayer) edgeSpaceLayer.classList.remove("is-crowded");
    if (edgePageCanvas) edgePageCanvas.classList.remove("is-crowded");

    var mainRect = siteMain.getBoundingClientRect();
    var vw = document.documentElement.clientWidth || window.innerWidth;
    var vh = window.innerHeight || document.documentElement.clientHeight;
    var leftMargin = mainRect.left;
    var rightMargin = vw - mainRect.right;

    var fitsLeft = leftMargin >= 72 && vh >= 580;
    var dockH = edgeRailRight ? (edgeRailRight.offsetHeight || 360) : 360;
    var fitsRight = rightMargin >= 84 && vh >= dockH + 120;

    if (edgeRailLeft) edgeRailLeft.classList.toggle("is-crowded", !fitsLeft);
    if (edgeRailRight) edgeRailRight.classList.toggle("is-crowded", !fitsRight);

    var spaceOk = vw >= 1380 && vh >= 580 && (leftMargin >= 96 || rightMargin >= 110);
    if (edgeSpaceLayer) edgeSpaceLayer.classList.toggle("is-crowded", !spaceOk);
    if (edgePageCanvas) edgePageCanvas.classList.toggle("is-crowded", !spaceOk);

    marginRoom.left = leftMargin;
    marginRoom.right = rightMargin;
    marginRoom.mainLeft = mainRect.left;
    marginRoom.mainRight = mainRect.right;
    marginRoom.vw = vw;
    marginRoom.vh = vh;
    marginRoom.bodyHeight = siteBody ? Math.max(400, siteBody.offsetHeight) : vh;
    marginRoom.ok = spaceOk;

    if (!spaceOk && edgeSpaceLayer) {
      edgeSpaceLayer.querySelectorAll(".edge-space-dino, .edge-ambient-blip").forEach(function (el) {
        if (el.parentNode) el.parentNode.removeChild(el);
      });
    }
  }

  if (edgeRailLeft || edgePct || edgeRailRight || edgeSpaceLayer || edgePageCanvas) {
    var scrollRaf = 0;
    function syncEdgeScroll() {
      scrollRaf = 0;
      var doc = document.documentElement;
      var maxScroll = Math.max(1, doc.scrollHeight - window.innerHeight);
      var ratio = Math.max(0, Math.min(1, (window.scrollY || window.pageYOffset || 0) / maxScroll));
      if (edgeRailLeft) {
        edgeRailLeft.style.setProperty("--edge-scroll", ratio.toFixed(4));
      }
      if (edgePct) {
        edgePct.textContent = Math.round(ratio * 100) + "%";
      }
    }
    syncEdgeScroll();
    syncEdgeClearance();
    window.addEventListener("scroll", function () {
      if (!scrollRaf) {
        scrollRaf = window.requestAnimationFrame(syncEdgeScroll);
      }
    }, { passive: true });
    window.addEventListener("resize", function () {
      syncEdgeScroll();
      syncEdgeClearance();
    }, { passive: true });
    if (typeof ResizeObserver === "function" && siteMain) {
      new ResizeObserver(syncEdgeClearance).observe(siteMain);
    }
    if (typeof ResizeObserver === "function" && siteBody) {
      new ResizeObserver(syncEdgeClearance).observe(siteBody);
    }
  }

  if (edgeTopBtn) {
    edgeTopBtn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: isReduced() ? "auto" : "smooth" });
    });
  }

  /* ---------- 4. Привязанные к странице космо-динозаврики, созвездия и кометы по клику ---------- */
  function pickSafeLaneX(side) {
    if (side === "left") {
      var minL = 50;
      var maxL = Math.floor(marginRoom.mainLeft - 52);
      if (maxL <= minL) {
        return marginRoom.left >= 96 ? Math.max(12, Math.floor(marginRoom.mainLeft - 50)) : null;
      }
      return minL + Math.random() * (maxL - minL);
    }
    var minR = Math.ceil(marginRoom.mainRight + 8);
    var maxR = Math.floor(marginRoom.vw - 118);
    if (maxR <= minR) {
      return marginRoom.right >= 110 ? Math.min(marginRoom.vw - 114, minR) : null;
    }
    return minR + Math.random() * (maxR - minR);
  }

  function pickVisiblePageY() {
    var bodyH = siteBody ? Math.max(360, siteBody.offsetHeight) : (marginRoom.vh || 800);
    if (!siteBody) return 120;
    var bodyRect = siteBody.getBoundingClientRect();
    var visStart = Math.max(40, -bodyRect.top + 80);
    var visEnd = Math.min(bodyH - 90, -bodyRect.top + (marginRoom.vh || 800) - 90);
    if (visEnd <= visStart + 40) {
      return Math.min(bodyH - 80, Math.max(48, visStart));
    }
    return visStart + Math.random() * (visEnd - visStart);
  }

  if (edgeSpaceLayer && !isReduced()) {
    var SVG_NS = "http://www.w3.org/2000/svg";

    function svgNode(tag, attrs, parent) {
      var el = document.createElementNS(SVG_NS, tag);
      for (var k in attrs) {
        if (Object.prototype.hasOwnProperty.call(attrs, k)) {
          el.setAttribute(k, String(attrs[k]));
        }
      }
      if (parent) parent.appendChild(el);
      return el;
    }

    function createAstronautDinoSvg(variant) {
      var palette = {
        rex: { skin: "#27ea9a", belly: "#bbf7d0", accent: "#facc15", suit: "#f1f5f9", pack: "#64748b" },
        stego: { skin: "#38bdf8", belly: "#bae6fd", accent: "#fbbf24", suit: "#e2e8f0", pack: "#475569" },
        trike: { skin: "#a78bfa", belly: "#ddd6fe", accent: "#fb7185", suit: "#f8fafc", pack: "#64748b" },
      }[variant] || { skin: "#27ea9a", belly: "#bbf7d0", accent: "#facc15", suit: "#f1f5f9", pack: "#64748b" };

      var svg = svgNode("svg", { viewBox: "0 0 48 54", width: 46, height: 50 });
      svgNode("path", { d: "M10 38 L7 47 L13 42 Z", fill: "#facc15", class: "dino-flame" }, svg);
      svgNode("circle", { cx: 8, cy: 49, r: 1.8, fill: "#27ea9a", opacity: "0.75" }, svg);
      svgNode("rect", { x: 7, y: 26, width: 7, height: 13, rx: 2, fill: palette.pack, stroke: "#0f172a", "stroke-width": 1.6 }, svg);
      svgNode("path", { d: "M15 39 Q8 42 5 36 Q9 34 15 35 Z", fill: palette.skin, stroke: "#0f172a", "stroke-width": 1.5 }, svg);

      if (variant === "stego") {
        svgNode("polygon", { points: "14,25 11,21 17,22", fill: palette.accent, stroke: "#0f172a", "stroke-width": 1.2 }, svg);
        svgNode("polygon", { points: "13,31 9,29 14,27", fill: palette.accent, stroke: "#0f172a", "stroke-width": 1.2 }, svg);
      }

      svgNode("rect", { x: 13, y: 25, width: 17, height: 17, rx: 6, fill: palette.suit, stroke: "#0f172a", "stroke-width": 1.8 }, svg);
      svgNode("rect", { x: 19, y: 29, width: 7, height: 6, rx: 1.5, fill: palette.accent, stroke: "#0f172a", "stroke-width": 1.2 }, svg);
      svgNode("rect", { x: 15, y: 40, width: 5, height: 5, rx: 2, fill: palette.suit, stroke: "#0f172a", "stroke-width": 1.5 }, svg);
      svgNode("rect", { x: 24, y: 40, width: 5, height: 5, rx: 2, fill: palette.suit, stroke: "#0f172a", "stroke-width": 1.5 }, svg);
      svgNode("rect", { x: 28, y: 28, width: 6, height: 4, rx: 2, fill: palette.suit, stroke: "#0f172a", "stroke-width": 1.4 }, svg);

      if (variant === "trike") {
        svgNode("path", { d: "M15 14 L12 10 L19 13 Z", fill: palette.skin, stroke: "#0f172a", "stroke-width": 1.3 }, svg);
      }
      svgNode("path", { d: "M16 23 C16 14 21 11 28 12 C34 12 37 15 37 19 C37 22 33 23 28 23 Z", fill: palette.skin, stroke: "#0f172a", "stroke-width": 1.6 }, svg);
      svgNode("ellipse", { cx: 31, cy: 20, rx: 4, ry: 2, fill: palette.belly }, svg);
      if (variant === "trike") {
        svgNode("line", { x1: 31, y1: 13, x2: 36, y2: 10, stroke: "#fef08a", "stroke-width": 2, "stroke-linecap": "round" }, svg);
      }
      svgNode("circle", { cx: 29, cy: 16, r: 2.1, fill: "#0f172a" }, svg);
      svgNode("circle", { cx: 29.7, cy: 15.3, r: 0.7, fill: "#ffffff" }, svg);
      svgNode("rect", { x: 15, y: 23, width: 17, height: 3.5, rx: 1.5, fill: palette.accent, stroke: "#0f172a", "stroke-width": 1.4 }, svg);
      svgNode("circle", { cx: 26, cy: 17, r: 12.5, fill: "rgba(56, 189, 248, 0.16)", stroke: "#38bdf8", "stroke-width": 1.8 }, svg);
      svgNode("path", { d: "M18 11 A9 9 0 0 1 28 7", fill: "none", stroke: "#ffffff", "stroke-width": 1.8, "stroke-linecap": "round", opacity: "0.85" }, svg);
      svgNode("line", { x1: 22, y1: 4.5, x2: 20, y2: 1.2, stroke: "#94a3b8", "stroke-width": 1.4 }, svg);
      svgNode("circle", { cx: 20, cy: 1.2, r: 1.4, fill: palette.accent }, svg);
      return svg;
    }

    var pipL = document.createElement("span");
    pipL.className = "edge-scan-pip is-left";
    var pipR = document.createElement("span");
    pipR.className = "edge-scan-pip is-right";
    edgeSpaceLayer.appendChild(pipL);
    edgeSpaceLayer.appendChild(pipR);

    var dinoVariants = ["rex", "stego", "trike"];
    var dinoIndex = 0;

    function spawnOrbitalBlip() {
      if (document.hidden || isReduced() || !marginRoom.ok || !siteBody) return;
      if (edgeSpaceLayer.querySelectorAll(".edge-ambient-blip").length >= 3) return;
      var side = (marginRoom.left >= 96 && marginRoom.right >= 110)
        ? (Math.random() < 0.5 ? "left" : "right")
        : (marginRoom.left >= 96 ? "left" : "right");
      var x = pickSafeLaneX(side);
      if (x === null) return;
      var docY = pickVisiblePageY();

      var blip = document.createElement("span");
      blip.className = "edge-ambient-blip";
      blip.style.left = Math.round(x + 16) + "px";
      blip.style.top = Math.round(docY) + "px";
      edgeSpaceLayer.appendChild(blip);

      if (typeof blip.animate === "function") {
        var bAnim = blip.animate(
          [
            { transform: "scale(0.35)", opacity: 0 },
            { transform: "scale(1.15)", opacity: 0.65, offset: 0.35 },
            { transform: "scale(2.2)", opacity: 0 },
          ],
          { duration: 3400, easing: "ease-out", fill: "forwards" }
        );
        bAnim.onfinish = function () {
          if (blip.parentNode) blip.parentNode.removeChild(blip);
        };
      } else {
        setTimeout(function () {
          if (blip.parentNode) blip.parentNode.removeChild(blip);
        }, 3400);
      }
    }

    function spawnAstronautDino(isManual) {
      if (document.hidden || isReduced() || !marginRoom.ok || !siteBody) return;
      var cap = isManual ? 2 : 1;
      if (edgeSpaceLayer.querySelectorAll(".edge-space-dino").length >= cap) return;

      var side;
      if (marginRoom.left >= 96 && marginRoom.right >= 110) {
        side = Math.random() < 0.5 ? "left" : "right";
      } else if (marginRoom.left >= 96) {
        side = "left";
      } else if (marginRoom.right >= 110) {
        side = "right";
      } else {
        return;
      }

      var laneX = pickSafeLaneX(side);
      if (laneX === null) return;

      var variant = dinoVariants[dinoIndex % dinoVariants.length];
      dinoIndex += 1;

      var wrap = document.createElement("div");
      wrap.className = "edge-space-dino";
      wrap.dataset.dinoVariant = variant;
      wrap.appendChild(createAstronautDinoSvg(variant));
      edgeSpaceLayer.appendChild(wrap);

      // Привязано к координатам страницы (.site-body), скроллится вместе со страницей
      var bodyH = Math.max(360, siteBody.offsetHeight);
      var baseY = pickVisiblePageY();
      var drift = 170;
      var goUp = Math.random() < 0.55;
      var startY = Math.max(24, Math.min(bodyH - 70, goUp ? baseY + drift * 0.5 : baseY - drift * 0.5));
      var endY = Math.max(24, Math.min(bodyH - 70, goUp ? startY - drift : startY + drift));
      var sway = side === "left" ? 9 : -9;
      var flipX = side === "right" ? -1 : 1;
      var dur = 14000 + Math.round(Math.random() * 4000);

      if (typeof wrap.animate === "function") {
        var anim = wrap.animate(
          [
            { transform: "translate3d(" + laneX.toFixed(1) + "px, " + startY.toFixed(1) + "px, 0) scaleX(" + flipX + ") rotate(-7deg)", opacity: 0 },
            { transform: "translate3d(" + (laneX + sway).toFixed(1) + "px, " + (startY + (endY - startY) * 0.3).toFixed(1) + "px, 0) scaleX(" + flipX + ") rotate(6deg)", opacity: 0.94, offset: 0.25 },
            { transform: "translate3d(" + (laneX - sway * 0.6).toFixed(1) + "px, " + (startY + (endY - startY) * 0.7).toFixed(1) + "px, 0) scaleX(" + flipX + ") rotate(-5deg)", opacity: 0.94, offset: 0.75 },
            { transform: "translate3d(" + laneX.toFixed(1) + "px, " + endY.toFixed(1) + "px, 0) scaleX(" + flipX + ") rotate(8deg)", opacity: 0 },
          ],
          { duration: dur, easing: "ease-in-out", fill: "forwards" }
        );
        anim.onfinish = function () {
          if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
        };
      } else {
        setTimeout(function () {
          if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
        }, dur);
      }
    }

    // Спокойный редкий спавн космо-динозаврика (примерно раз в 34 секунды)
    setTimeout(function () {
      syncEdgeClearance();
      spawnAstronautDino(false);
    }, 8500);

    setInterval(function () {
      spawnAstronautDino(false);
    }, 34000);

    setInterval(function () {
      spawnOrbitalBlip();
    }, 7500);

    window.addEventListener("it32:spawn-dino", function () {
      syncEdgeClearance();
      spawnAstronautDino(true);
      spawnOrbitalBlip();
    });
  }

  /* ---------- 5. Интерактивные магнитные созвездия и кометы по клику на полях ---------- */
  if (edgePageCanvas && siteBody && !isReduced()) {
    var pCtx = edgePageCanvas.getContext("2d");
    if (pCtx) {
      var pdpr = Math.min(2, window.devicePixelRatio || 1);
      var pw = 0;
      var ph = 0;
      var pointer = { x: -9999, y: -9999, active: false };
      var pageStars = [];
      var comets = [];
      var starRipples = [];
      var lastBuiltBodyH = 0;

      function getSectorColors() {
        var sector = siteBody.getAttribute("data-sector") || "home";
        var map = {
          teams: { primary: "56, 189, 248", secondary: "129, 140, 248" },
          events: { primary: "250, 204, 21", secondary: "251, 113, 133" },
          schools: { primary: "52, 211, 153", secondary: "163, 230, 53" },
          chats: { primary: "45, 212, 191", secondary: "39, 234, 154" },
          profile: { primary: "167, 139, 250", secondary: "39, 234, 154" },
          search: { primary: "56, 189, 248", secondary: "250, 204, 21" },
          notifications: { primary: "56, 189, 248", secondary: "250, 204, 21" },
        };
        return map[sector] || { primary: "39, 234, 154", secondary: "56, 189, 248" };
      }

      function rebuildPageStars() {
        var bodyH = Math.max(420, siteBody.offsetHeight);
        if (Math.abs(bodyH - lastBuiltBodyH) < 120 && pageStars.length) return;
        lastBuiltBodyH = bodyH;
        pageStars = [];

        // Звёзды и спутники-маячки привязаны к координатам страницы (.site-body)
        var stepY = 74;
        var seed = 3201;
        function nextRand() {
          seed = (seed * 1664525 + 1013904223) >>> 0;
          return seed / 4294967296;
        }

        for (var y = 36; y < bodyH - 36; y += stepY) {
          ["left", "right"].forEach(function (side) {
            for (var k = 0; k < 2; k++) {
              pageStars.push({
                side: side,
                rx: 0.14 + nextRand() * 0.72, // доля внутри свободного коридора
                pageY: y + (nextRand() - 0.5) * 58,
                ox: 0,
                oy: 0,
                r: 1.3 + nextRand() * 1.9,
                isBuoy: k === 0 && Math.round(y / stepY) % 3 === 0,
                phase: nextRand() * Math.PI * 2,
              });
            }
          });
        }
      }

      function resizePageCanvas() {
        var cw = edgePageCanvas.clientWidth || window.innerWidth;
        var ch = edgePageCanvas.clientHeight || window.innerHeight;
        if (cw === pw && ch === ph) return;
        pw = cw;
        ph = ch;
        edgePageCanvas.width = Math.round(pw * pdpr);
        edgePageCanvas.height = Math.round(ph * pdpr);
        pCtx.setTransform(pdpr, 0, 0, pdpr, 0, 0);
      }

      function spawnMarginComet(clientX, pageY, side) {
        var dirY = Math.random() < 0.5 ? -1 : 1;
        var vx = (side === "left" ? 1 : -1) * (25 + Math.random() * 35);
        var vy = dirY * (85 + Math.random() * 75);
        comets.push({
          x: clientX,
          pageY: pageY,
          vx: vx,
          vy: vy,
          life: 0,
          maxLife: 1.15,
          trail: [],
        });
        starRipples.push({
          x: clientX,
          pageY: pageY,
          life: 0,
          maxLife: 0.9,
        });
      }

      document.addEventListener("pointermove", function (e) {
        pointer.x = e.clientX;
        pointer.y = e.clientY;
        pointer.active = true;
      }, { passive: true });

      document.addEventListener("pointerleave", function () {
        pointer.active = false;
      });

      document.addEventListener("pointerdown", function (e) {
        if (e.button !== 0 || !marginRoom.ok || isReduced()) return;
        if (e.target && e.target.closest && e.target.closest("#site-main, #edge-rail-right, .site-header, .site-footer, a, button")) {
          return;
        }
        var bRect = siteBody.getBoundingClientRect();
        var cx = e.clientX;
        var cy = e.clientY;
        if (cy < bRect.top || cy > bRect.bottom) return;
        var side = cx < marginRoom.mainLeft - 10 ? "left" : (cx > marginRoom.mainRight + 10 ? "right" : null);
        if (!side) return;
        spawnMarginComet(cx, cy - bRect.top, side);
      }, { passive: true });

      var prevTime = performance.now();
      function renderPageMarginFx(now) {
        requestAnimationFrame(renderPageMarginFx);
        var dt = Math.min(0.05, (now - prevTime) * 0.001);
        prevTime = now;

        if (document.hidden || isReduced() || !marginRoom.ok) return;
        resizePageCanvas();
        rebuildPageStars();

        var bRect = siteBody.getBoundingClientRect();
        var clipTop = Math.max(0, bRect.top);
        var clipBot = Math.min(ph, bRect.bottom);
        pCtx.clearRect(0, 0, pw, ph);
        if (clipBot <= clipTop) return;

        var leftLaneMax = Math.max(0, marginRoom.mainLeft - 12);
        var rightLaneMin = Math.min(pw, marginRoom.mainRight + 12);
        var colors = getSectorColors();
        var tSec = now * 0.001;

        // Строго обрезаем область рисования только боковыми полями (вне #site-main)
        pCtx.save();
        pCtx.beginPath();
        if (leftLaneMax > 14) {
          pCtx.rect(0, clipTop, leftLaneMax, clipBot - clipTop);
        }
        if (pw - rightLaneMin > 14) {
          pCtx.rect(rightLaneMin, clipTop, pw - rightLaneMin, clipBot - clipTop);
        }
        pCtx.clip();

        var activeStars = [];
        for (var i = 0; i < pageStars.length; i++) {
          var st = pageStars[i];
          var sy = bRect.top + st.pageY;
          if (sy < clipTop - 90 || sy > clipBot + 90) continue;

          var baseX = st.side === "left"
            ? 22 + st.rx * Math.max(24, leftLaneMax - 36)
            : rightLaneMin + 14 + st.rx * Math.max(24, pw - rightLaneMin - 78);

          // Магнитное притяжение к курсору
          var tx = 0;
          var ty = 0;
          var dist = 9999;
          if (pointer.active) {
            var dx = pointer.x - baseX;
            var dy = pointer.y - sy;
            dist = Math.hypot(dx, dy);
            if (dist < 175 && dist > 1) {
              var pull = (1 - dist / 175) * 14;
              tx = (dx / dist) * pull;
              ty = (dy / dist) * pull;
            }
          }
          st.ox += (tx - st.ox) * 0.14;
          st.oy += (ty - st.oy) * 0.14;

          var x = baseX + st.ox;
          var y = sy + st.oy;
          var twinkle = 0.45 + 0.35 * Math.sin(tSec * 1.4 + st.phase);
          var nearBoost = dist < 175 ? (1 - dist / 175) * 0.6 : 0;

          if (st.isBuoy) {
            // Орбитальный ромбик-маяк, вращающийся на месте
            pCtx.save();
            pCtx.translate(x, y);
            pCtx.rotate(tSec * 0.65 + st.phase);
            pCtx.strokeStyle = "rgba(" + colors.primary + ", " + (0.28 + nearBoost * 0.55).toFixed(2) + ")";
            pCtx.lineWidth = 1.2;
            pCtx.strokeRect(-4.5, -4.5, 9, 9);
            pCtx.restore();
          }

          pCtx.fillStyle = "rgba(" + colors.primary + ", " + Math.min(0.92, twinkle + nearBoost).toFixed(2) + ")";
          pCtx.beginPath();
          pCtx.arc(x, y, st.r + nearBoost * 1.6, 0, Math.PI * 2);
          pCtx.fill();

          if (dist < 185) {
            activeStars.push({ x: x, y: y, dist: dist });
          }
        }

        // Созвездия, связывающие ближайшие звёзды с курсором и между собой
        if (pointer.active && activeStars.length) {
          pCtx.lineWidth = 1.1;
          for (var a = 0; a < activeStars.length; a++) {
            var sa = activeStars[a];
            var pAlpha = (1 - sa.dist / 185) * 0.42;
            pCtx.strokeStyle = "rgba(" + colors.secondary + ", " + pAlpha.toFixed(3) + ")";
            pCtx.beginPath();
            pCtx.moveTo(sa.x, sa.y);
            pCtx.lineTo(pointer.x, pointer.y);
            pCtx.stroke();

            for (var b = a + 1; b < activeStars.length; b++) {
              var sb = activeStars[b];
              var dAB = Math.hypot(sa.x - sb.x, sa.y - sb.y);
              if (dAB < 125) {
                var eAlpha = (1 - dAB / 125) * 0.32;
                pCtx.strokeStyle = "rgba(" + colors.primary + ", " + eAlpha.toFixed(3) + ")";
                pCtx.beginPath();
                pCtx.moveTo(sa.x, sa.y);
                pCtx.lineTo(sb.x, sb.y);
                pCtx.stroke();
              }
            }
          }
        }

        // Звёздные волны от клика в боковом поле
        for (var rIdx = starRipples.length - 1; rIdx >= 0; rIdx--) {
          var rp = starRipples[rIdx];
          rp.life += dt;
          if (rp.life >= rp.maxLife) {
            starRipples.splice(rIdx, 1);
            continue;
          }
          var p = rp.life / rp.maxLife;
          var ry = bRect.top + rp.pageY;
          pCtx.strokeStyle = "rgba(" + colors.primary + ", " + ((1 - p) * 0.72).toFixed(3) + ")";
          pCtx.lineWidth = 1.6;
          pCtx.beginPath();
          pCtx.arc(rp.x, ry, 6 + p * 54, 0, Math.PI * 2);
          pCtx.stroke();
        }

        // Интерактивные кометы со шлейфом (привязаны к координатам страницы)
        for (var cIdx = comets.length - 1; cIdx >= 0; cIdx--) {
          var cm = comets[cIdx];
          cm.life += dt;
          if (cm.life >= cm.maxLife) {
            comets.splice(cIdx, 1);
            continue;
          }
          cm.x += cm.vx * dt;
          cm.pageY += cm.vy * dt;
          cm.trail.push({ x: cm.x, pageY: cm.pageY });
          if (cm.trail.length > 14) cm.trail.shift();

          var fade = 1 - cm.life / cm.maxLife;
          for (var t = 1; t < cm.trail.length; t++) {
            var p0 = cm.trail[t - 1];
            var p1 = cm.trail[t];
            var segAlpha = (t / cm.trail.length) * fade * 0.75;
            pCtx.strokeStyle = "rgba(" + colors.secondary + ", " + segAlpha.toFixed(3) + ")";
            pCtx.lineWidth = (t / cm.trail.length) * 3;
            pCtx.beginPath();
            pCtx.moveTo(p0.x, bRect.top + p0.pageY);
            pCtx.lineTo(p1.x, bRect.top + p1.pageY);
            pCtx.stroke();
          }

          pCtx.fillStyle = "rgba(255, 255, 255, " + fade.toFixed(2) + ")";
          pCtx.beginPath();
          pCtx.arc(cm.x, bRect.top + cm.pageY, 2.8, 0, Math.PI * 2);
          pCtx.fill();
        }

        pCtx.restore();
      }

      requestAnimationFrame(renderPageMarginFx);
    }
  }
})();
