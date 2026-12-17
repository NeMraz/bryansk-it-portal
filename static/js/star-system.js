(function () {
  var SVG_NS = "http://www.w3.org/2000/svg";
  var initialized = false;

  function mulberry32(seed) {
    var t = seed >>> 0;
    return function () {
      t = (t + 0x6d2b79f5) >>> 0;
      var r = Math.imul(t ^ (t >>> 15), 1 | t);
      r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }

  function truncate(str, max) {
    if (!str) return "";
    return str.length > max ? str.slice(0, max - 1) + "…" : str;
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function svgEl(tag, attrs, text) {
    var node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        node.setAttribute(k, String(attrs[k]));
      });
    }
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  // Спокойная палитра без кислотного резания глаз
  var CALM_COLORS = {
    violet: { core: "#a78bfa", rim: "#ddd6fe", glow: "#8b5cf6" },
    mint:   { core: "#34d399", rim: "#a7f3d0", glow: "#10b981" },
    cyan:   { core: "#38bdf8", rim: "#bae6fd", glow: "#0ea5e9" },
    gold:   { core: "#fbbf24", rim: "#fde68a", glow: "#f59e0b" },
  };

  function initStarSystem(section) {
    var scriptId = section.getAttribute("data-psys-script");
    var dataEl = scriptId ? document.getElementById(scriptId) : null;
    var svg = section.querySelector("[data-psys-svg]");
    if (!dataEl || !svg) return;

    var payload;
    try {
      payload = JSON.parse(dataEl.textContent);
    } catch (e) {
      return;
    }

    var stars = payload.stars || [];
    var orbits = payload.orbits || [];
    if (!stars.length || !orbits.length) return;

    var stageWrap = section.querySelector("[data-psys-stage-wrap]");
    var bgCanvas = section.querySelector("[data-psys-bg-canvas]");
    var bgCtx = bgCanvas ? bgCanvas.getContext("2d") : null;
    var tooltip = section.querySelector("[data-psys-tooltip]");
    var inspIndex = section.querySelector("[data-psys-index]");
    var inspBody = section.querySelector("[data-psys-insp-body]");
    var motionBtn = section.querySelector("[data-psys-motion]");
    var labelsBtn = section.querySelector("[data-psys-labels]");
    var expandBtn = section.querySelector("[data-psys-expand]");
    var zoomInBtn = section.querySelector('[data-psys-zoom="in"]');
    var zoomOutBtn = section.querySelector('[data-psys-zoom="out"]');
    var zoomResetBtn = section.querySelector('[data-psys-zoom="reset"]');
    var prevBtn = section.querySelector("[data-psys-prev]");
    var nextBtn = section.querySelector("[data-psys-next]");
    var orbitsBar = section.querySelector("[data-psys-orbits]");
    var constellationsBar = section.querySelector("[data-psys-constellations]");

    var cardsTargetId = section.getAttribute("data-psys-cards");
    var storageKey = section.getAttribute("data-psys-storage") || "psys_view_mode";
    var cardsSection = cardsTargetId ? document.getElementById(cardsTargetId) : null;
    var viewSwitchButtons = document.querySelectorAll(
      '[data-psys-view][data-psys-target="' + section.id + '"]'
    );
    var coreLabel = payload.core_label || "IT-БРЯНСК";
    var mode = payload.mode || "planetary";
    var uid = section.id || "ss";

    var sectorAngles =
      orbits.length <= 2
        ? [-2.62, 0.52]
        : orbits.length === 3
        ? [-2.48, -0.38, 1.57]
        : [-2.45, -0.7, 0.85, 2.35];

    var orbitMeta = {};
    orbits.forEach(function (orb, idx) {
      var tone = orb.tone || "mint";
      var palette = CALM_COLORS[tone] || CALM_COLORS.mint;
      orbitMeta[orb.id] = {
        id: orb.id,
        label: orb.label,
        roman: orb.roman || String(idx + 1),
        tone: tone,
        color: palette.core,
        rim: palette.rim,
        glow: palette.glow,
        orbitFactor: orb.factor || (0.3 + idx * 0.25),
        speed: orb.speed !== undefined ? orb.speed : 0.05 - idx * 0.012,
        sectorAngle: sectorAngles[idx % sectorAngles.length],
      };
    });

    var byOrbit = {};
    orbits.forEach(function (o) {
      byOrbit[o.id] = [];
    });
    stars.forEach(function (s) {
      var key = orbitMeta[s.orbit] ? s.orbit : orbits[0].id;
      s._orbit = key;
      byOrbit[key].push(s);
    });

    var starMap = {};
      stars.forEach(function (star, globalIdx) {
      var randG = mulberry32((Number(star.id) || globalIdx + 1) * 733 + globalIdx * 19);
      star._spiralT =
        stars.length < 3
          ? 0.28 + globalIdx * 0.34
          : Math.min(0.95, 0.1 + (globalIdx / Math.max(stars.length - 1, 1)) * 0.85);
      star._spiralPerp = ((globalIdx % 2 === 0 ? 1 : -1) * 0.042) + (randG() - 0.5) * 0.02;
      star._pulsePhase = randG();
    });

    Object.keys(byOrbit).forEach(function (orbitKey) {
      var group = byOrbit[orbitKey];
      var count = group.length || 1;
      var meta = orbitMeta[orbitKey];
      group.forEach(function (star, idx) {
        var rand = mulberry32((Number(star.id) || idx + 1) * 997 + idx * 31);
        star._angle0 = ((idx + 0.5) / count) * Math.PI * 2 + (rand() - 0.5) * (0.35 / count);
        var radialStagger = count > 3 ? (idx % 2 === 0 ? -0.032 : 0.032) : 0;
        star._radialOffset = radialStagger + (rand() - 0.5) * 0.025;
        star._orbitFactor = meta.orbitFactor + star._radialOffset;
        star._speed = meta.speed * (0.9 + rand() * 0.2);
        star._clusterR =
          count === 1
            ? 0.04
            : 0.14 + Math.sqrt((idx + 0.45) / count) * (orbits.length <= 2 ? 0.36 : 0.31);
        star._clusterA = idx * 2.39996 + meta.sectorAngle;
        star._driftPhase = rand() * Math.PI * 2;
        var weight = Number(star.weight || 0);
        var moons = Number(star.moons || 0);
        star._radius = 6 + Math.min(weight * 1.0 + moons * 0.7, 7.5);
        star._moonPhase = rand() * Math.PI * 2;
        star._tagIds = {};
        (star.tags || []).forEach(function (t) {
          star._tagIds[String(t.id)] = true;
        });
        star._sx = 0;
        star._sy = 0;
        star._sr = star._radius;
        star._tangent = 0;
        starMap[String(star.id)] = star;
      });
    });

    // Фоновые звёзды только на ambient-canvas (без текста — ноль мыла)
    var bgRand = mulberry32(654321 + stars.length * 17);
    var bgStars = [];
    for (var b = 0; b < 110; b++) {
      bgStars.push({
        x: bgRand(),
        y: bgRand(),
        r: 0.6 + bgRand() * 1.0,
        a: 0.15 + bgRand() * 0.35,
        phase: bgRand() * Math.PI * 2,
        speed: 0.4 + bgRand() * 0.9,
        tint:
          bgRand() < 0.22
            ? "52, 211, 153"
            : bgRand() < 0.45
            ? "125, 211, 252"
            : "226, 232, 240",
      });
    }

    var reducedQuery =
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
    var paused = !!(reducedQuery && reducedQuery.matches);
    var simTime = 0;
    var lastFrameTime = performance.now();
    var rafId = 0;
    var isInView = true;

    var activeOrbit = "all";
    var activeTagId = "";
    var selectedId = String(stars[0].id);
    var hoveredId = null;
    var labelMode = "auto";
    var isExpanded = false;

    var zoom = 1;
    var panX = 0;
    var panY = 0;
    var isDragging = false;
    var dragMoved = false;
    var dragStartX = 0;
    var dragStartY = 0;
    var dragPanX = 0;
    var dragPanY = 0;

    var viewW = 760;
    var viewH = 480;

    // Кэш SVG-элементов для плавного обновления позиций на 60fps без перестройки DOM
    var layers = { defs: null, guides: null, links: null, core: null, stars: null, labels: null };
    var nodeEls = {};
    var labelEls = {};
    var sectorLines = [];
    var spiralDustEls = [];
    var needsSceneRebuild = true;

    function updateMotionLabel() {
      if (motionBtn) {
        var pauseText = motionBtn.getAttribute("data-psys-pause-text") || "Пауза орбит";
        var playText = motionBtn.getAttribute("data-psys-play-text") || "Запустить";
        motionBtn.textContent = paused ? playText : pauseText;
      }
    }
    updateMotionLabel();

    function visibleStars() {
      return stars.filter(function (s) {
        return activeOrbit === "all" || s._orbit === activeOrbit;
      });
    }

    function starMatchesFilters(star) {
      var orbOk = activeOrbit === "all" || star._orbit === activeOrbit;
      var tagOk = !activeTagId || !!star._tagIds[String(activeTagId)];
      return orbOk && tagOk;
    }

    function ensureSelectionVisible() {
      var list = visibleStars();
      if (activeTagId) {
        var matching = list.filter(function (s) {
          return !!s._tagIds[String(activeTagId)];
        });
        if (matching.length) list = matching;
      }
      if (!list.length) return;
      if (
        !list.some(function (s) {
          return String(s.id) === selectedId;
        })
      ) {
        selectedId = String(list[0].id);
      }
    }

    function renderInspector() {
      if (!inspBody) return;
      var list = visibleStars();
      var current = starMap[selectedId] || list[0] || stars[0];
      selectedId = String(current.id);

      var posIdx = list.indexOf(current);
      if (inspIndex) {
        inspIndex.textContent =
          "SECTOR " +
          (posIdx >= 0 ? posIdx + 1 : 1) +
          " / " +
          (list.length || stars.length);
      }

      inspBody.innerHTML = "";

      if (current.image_url) {
        var imgWrap = el("div", "psys-insp-cover");
        var img = document.createElement("img");
        img.src = current.image_url;
        img.alt = current.title;
        img.loading = "lazy";
        imgWrap.appendChild(img);
        inspBody.appendChild(imgWrap);
      }

      var metaRow = el("div", "psys-insp-badges");
      var badgeClass = current.badge_class || "badge-approved";
      metaRow.appendChild(el("span", "badge " + badgeClass, current.orbit_label));
      if (current.highlight_pill) {
        metaRow.appendChild(el("span", "psys-mentor-pill", current.highlight_pill));
      }
      inspBody.appendChild(metaRow);

      var titleEl = el("h3", "psys-insp-title");
      var titleLink = el("a", "", current.title);
      titleLink.href = current.url;
      titleEl.appendChild(titleLink);
      inspBody.appendChild(titleEl);

      if (current.subtitle) {
        inspBody.appendChild(el("p", "psys-insp-subtitle", current.subtitle));
      }
      if (current.description) {
        inspBody.appendChild(el("p", "psys-insp-desc", current.description));
      }

      if (current.stats && current.stats.length) {
        var stats = el("div", "psys-insp-stats");
        stats.style.gridTemplateColumns = "repeat(" + current.stats.length + ", 1fr)";
        current.stats.forEach(function (st) {
          var box = el("div", "psys-stat-box");
          box.appendChild(el("strong", "", String(st.value)));
          box.appendChild(el("span", "", st.label));
          stats.appendChild(box);
        });
        inspBody.appendChild(stats);
      }

      if (current.meta_rows && current.meta_rows.length) {
        var people = el("div", "psys-insp-people");
        current.meta_rows.forEach(function (row) {
          var p = el("div", "psys-person-row");
          p.appendChild(el("span", "psys-person-lbl", row.label));
          if (row.url) {
            var a = el("a", "", row.value);
            a.href = row.url;
            p.appendChild(a);
          } else {
            p.appendChild(el("span", "", row.value));
          }
          if (row.suffix) {
            p.appendChild(el("span", "psys-person-date", row.suffix));
          }
          people.appendChild(p);
        });
        inspBody.appendChild(people);
      }

      if (current.tags && current.tags.length) {
        var tagsBox = el("div", "psys-insp-tags");
        current.tags.forEach(function (t) {
          var prefix = t.prefix !== undefined ? t.prefix : "#";
          var btn = el(
            "button",
            "psys-tag-chip" +
              (String(activeTagId) === String(t.id) ? " is-active" : ""),
            prefix + t.name
          );
          btn.type = "button";
          btn.title = "Подсветить созвездие";
          btn.addEventListener("click", function () {
            setActiveTag(
              String(activeTagId) === String(t.id) ? "" : String(t.id)
            );
          });
          tagsBox.appendChild(btn);
        });
        inspBody.appendChild(tagsBox);
      }

      var ctaWrap = el("div", "psys-insp-actions");
      var openBtn = el(
        "a",
        "btn btn-sm psys-open-btn",
        current.cta_label || "Открыть →"
      );
      openBtn.href = current.url;
      ctaWrap.appendChild(openBtn);
      inspBody.appendChild(ctaWrap);
    }

    function syncConstellationButtons() {
      if (!constellationsBar) return;
      constellationsBar.querySelectorAll("[data-tag-id]").forEach(function (b) {
        b.classList.toggle(
          "is-active",
          b.getAttribute("data-tag-id") === String(activeTagId)
        );
      });
    }

    function setActiveTag(tagId) {
      activeTagId = tagId || "";
      syncConstellationButtons();
      ensureSelectionVisible();
      renderInspector();
      needsSceneRebuild = true;
      updateFrame();
    }

    function setActiveOrbit(orbitKey) {
      activeOrbit = orbitKey || "all";
      if (orbitsBar) {
        orbitsBar.querySelectorAll("[data-orbit]").forEach(function (b) {
          b.classList.toggle(
            "is-active",
            b.getAttribute("data-orbit") === activeOrbit
          );
        });
      }
      ensureSelectionVisible();
      renderInspector();
      needsSceneRebuild = true;
      updateFrame();
    }

    function selectStar(id) {
      selectedId = String(id);
      renderInspector();
      refreshSelectionStyles();
      updateDynamicLinks();
    }

    function stepSelection(delta) {
      var list = visibleStars();
      if (activeTagId) {
        var matching = list.filter(function (s) {
          return !!s._tagIds[String(activeTagId)];
        });
        if (matching.length) list = matching;
      }
      if (!list.length) return;
      var idx = list.findIndex(function (s) {
        return String(s.id) === selectedId;
      });
      if (idx === -1) idx = 0;
      else idx = (idx + delta + list.length) % list.length;
      selectStar(list[idx].id);
    }

    function orbitPoint(orbitFactor, angle, cx, cy, baseScale) {
      var rx = orbitFactor * baseScale * 1.12;
      var ry = orbitFactor * baseScale * 0.74;
      var tilt = -0.11;
      var lx = Math.cos(angle) * rx;
      var ly = Math.sin(angle) * ry;
      return {
        x: cx + lx * Math.cos(tilt) - ly * Math.sin(tilt),
        y: cy + lx * Math.sin(tilt) + ly * Math.cos(tilt),
      };
    }

    function spiralPoint(t, perpOffset, cx, cy, baseScale) {
      var r = baseScale * (0.14 + t * 0.86 + (perpOffset || 0));
      var theta = -0.85 + t * 2.65 * Math.PI;
      var rx = r * 1.16;
      var ry = r * 0.8;
      var x = cx + Math.cos(theta) * rx;
      var y = cy + Math.sin(theta) * ry;
      var tangent = Math.atan2(Math.cos(theta) * 0.8, -Math.sin(theta) * 1.16);
      return { x: x, y: y, tangent: tangent };
    }

    function sectorCenter(meta, cx, cy, baseScale) {
      var dist = baseScale * (orbits.length <= 2 ? 0.56 : 0.58);
      return {
        x: cx + Math.cos(meta.sectorAngle) * dist * 1.24,
        y: cy + Math.sin(meta.sectorAngle) * dist * 0.82,
      };
    }

    function rectsOverlap(a, b, pad) {
      return !(
        a.x + a.w + pad <= b.x ||
        b.x + b.w + pad <= a.x ||
        a.y + a.h + pad <= b.y ||
        b.y + b.h + pad <= a.y
      );
    }

    function updateLabelsButton() {
      if (!labelsBtn) return;
      var map = {
        auto: "Подписи: авто",
        all: "Подписи: все",
        focus: "Подписи: фокус",
      };
      labelsBtn.textContent = map[labelMode] || map.auto;
      labelsBtn.classList.toggle("is-active", labelMode === "all");
    }
    updateLabelsButton();

    function drawAmbientCanvas() {
      if (!bgCanvas || !bgCtx) return;
      var dpr = window.devicePixelRatio || 1;
      var cw = bgCanvas.width;
      var ch = bgCanvas.height;
      bgCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      bgCtx.clearRect(0, 0, cw, ch);

      var grad = bgCtx.createRadialGradient(
        viewW * 0.5,
        viewH * 0.5,
        20,
        viewW * 0.5,
        viewH * 0.5,
        Math.max(viewW, viewH) * 0.75
      );
      grad.addColorStop(0, "#0b1324");
      grad.addColorStop(0.55, "#070c17");
      grad.addColorStop(1, "#04070e");
      bgCtx.fillStyle = grad;
      bgCtx.fillRect(0, 0, viewW, viewH);

      var mistA =
        mode === "timeline_spiral"
          ? "rgba(251, 191, 36, 0.045)"
          : mode === "constellations"
          ? "rgba(56, 189, 248, 0.05)"
          : "rgba(52, 211, 153, 0.045)";
      var mistB =
        mode === "constellations"
          ? "rgba(52, 211, 153, 0.04)"
          : "rgba(167, 139, 250, 0.045)";

      var g1 = bgCtx.createRadialGradient(viewW * 0.34, viewH * 0.42, 0, viewW * 0.34, viewH * 0.42, viewW * 0.44);
      g1.addColorStop(0, mistA);
      g1.addColorStop(1, "rgba(0,0,0,0)");
      bgCtx.fillStyle = g1;
      bgCtx.fillRect(0, 0, viewW, viewH);

      var g2 = bgCtx.createRadialGradient(viewW * 0.68, viewH * 0.6, 0, viewW * 0.68, viewH * 0.6, viewW * 0.42);
      g2.addColorStop(0, mistB);
      g2.addColorStop(1, "rgba(0,0,0,0)");
      bgCtx.fillStyle = g2;
      bgCtx.fillRect(0, 0, viewW, viewH);

      bgStars.forEach(function (bs) {
        var tw = paused ? 1 : 0.72 + 0.28 * Math.sin(simTime * bs.speed + bs.phase);
        bgCtx.fillStyle = "rgba(" + bs.tint + ", " + (bs.a * tw).toFixed(3) + ")";
        bgCtx.beginPath();
        bgCtx.arc(bs.x * viewW, bs.y * viewH, bs.r, 0, Math.PI * 2);
        bgCtx.fill();
      });
    }

    function buildDefs() {
      var defs = svgEl("defs");

      Object.keys(CALM_COLORS).forEach(function (tone) {
        var c = CALM_COLORS[tone];
        var rg = svgEl("radialGradient", { id: uid + "-glow-" + tone });
        rg.appendChild(svgEl("stop", { offset: "0%", "stop-color": c.glow, "stop-opacity": "0.42" }));
        rg.appendChild(svgEl("stop", { offset: "60%", "stop-color": c.glow, "stop-opacity": "0.12" }));
        rg.appendChild(svgEl("stop", { offset: "100%", "stop-color": c.glow, "stop-opacity": "0" }));
        defs.appendChild(rg);
      });

      var sunColor = mode === "constellations" ? "#38bdf8" : "#fde68a";
      var sunGlowColor = mode === "constellations" ? "#0ea5e9" : "#f59e0b";
      var coreRg = svgEl("radialGradient", { id: uid + "-core-glow" });
      coreRg.appendChild(svgEl("stop", { offset: "0%", "stop-color": sunColor, "stop-opacity": "0.65" }));
      coreRg.appendChild(svgEl("stop", { offset: "38%", "stop-color": sunGlowColor, "stop-opacity": "0.2" }));
      coreRg.appendChild(svgEl("stop", { offset: "100%", "stop-color": sunGlowColor, "stop-opacity": "0" }));
      defs.appendChild(coreRg);

      var tailGrad = svgEl("linearGradient", { id: uid + "-comet-tail", x1: "0%", y1: "0%", x2: "100%", y2: "0%" });
      tailGrad.appendChild(svgEl("stop", { offset: "0%", "stop-color": "#fbbf24", "stop-opacity": "0.48" }));
      tailGrad.appendChild(svgEl("stop", { offset: "100%", "stop-color": "#fbbf24", "stop-opacity": "0" }));
      defs.appendChild(tailGrad);

      var spGrad = svgEl("linearGradient", { id: uid + "-spiral-grad", x1: "0%", y1: "0%", x2: "100%", y2: "100%" });
      spGrad.appendChild(svgEl("stop", { offset: "0%", "stop-color": "#fbbf24", "stop-opacity": "0.52" }));
      spGrad.appendChild(svgEl("stop", { offset: "55%", "stop-color": "#34d399", "stop-opacity": "0.35" }));
      spGrad.appendChild(svgEl("stop", { offset: "100%", "stop-color": "#38bdf8", "stop-opacity": "0.18" }));
      defs.appendChild(spGrad);

      return defs;
    }

    function buildScene() {
      needsSceneRebuild = false;
      while (svg.firstChild) svg.removeChild(svg.firstChild);
      svg.setAttribute("viewBox", "0 0 " + viewW + " " + viewH);

      layers.defs = buildDefs();
      layers.guides = svgEl("g", { "data-layer": "guides" });
      layers.links = svgEl("g", { "data-layer": "links" });
      layers.core = svgEl("g", { "data-layer": "core" });
      layers.stars = svgEl("g", { "data-layer": "stars" });
      layers.labels = svgEl("g", { "data-layer": "labels" });

      svg.appendChild(layers.defs);
      svg.appendChild(layers.guides);
      svg.appendChild(layers.links);
      svg.appendChild(layers.core);
      svg.appendChild(layers.stars);
      svg.appendChild(layers.labels);

      nodeEls = {};
      labelEls = {};
      sectorLines = [];
      spiralDustEls = [];

      var cx = viewW * 0.5 + panX;
      var cy = viewH * 0.52 + panY;
      var baseScale = Math.min(viewW * 0.4, viewH * 0.44) * zoom;

      // 1. Векторная разметка по режиму
      if (mode === "constellations") {
        [0.32, 0.62, 0.92].forEach(function (rf) {
          layers.guides.appendChild(
            svgEl("ellipse", {
              cx: cx.toFixed(1),
              cy: cy.toFixed(1),
              rx: (rf * baseScale * 1.18).toFixed(1),
              ry: (rf * baseScale * 0.78).toFixed(1),
              fill: "none",
              stroke: "rgba(125, 211, 252, 0.14)",
              "stroke-width": "1",
            })
          );
        });
        for (var deg = 0; deg < 12; deg++) {
          var rad = (deg * Math.PI) / 6;
          layers.guides.appendChild(
            svgEl("line", {
              x1: (cx + Math.cos(rad) * baseScale * 0.16).toFixed(1),
              y1: (cy + Math.sin(rad) * baseScale * 0.11).toFixed(1),
              x2: (cx + Math.cos(rad) * baseScale * 1.12).toFixed(1),
              y2: (cy + Math.sin(rad) * baseScale * 0.75).toFixed(1),
              stroke: "rgba(125, 211, 252, 0.1)",
              "stroke-width": "1",
            })
          );
        }

        orbits.forEach(function (orb) {
          var meta = orbitMeta[orb.id];
          var isFocused = activeOrbit === "all" || activeOrbit === orb.id;
          var group = byOrbit[orb.id] || [];
          var hub = sectorCenter(meta, cx, cy, baseScale);

          if (group.length > 0 && isFocused) {
            for (var gi = 0; gi < group.length; gi++) {
              var sA = gi === 0 ? null : group[gi - 1];
              var sB = group[gi];
              var lineEl = svgEl("line", {
                stroke: meta.color,
                "stroke-opacity": "0.38",
                "stroke-width": "1.2",
                "stroke-dasharray": "4 5",
              });
              layers.guides.appendChild(lineEl);
              sectorLines.push({ el: lineEl, a: sA, b: sB, cx: cx, cy: cy });
            }
          }

          layers.guides.appendChild(
            svgEl("circle", {
              cx: hub.x.toFixed(1),
              cy: hub.y.toFixed(1),
              r: "2.5",
              fill: meta.color,
              opacity: isFocused ? "0.7" : "0.25",
            })
          );
          layers.guides.appendChild(
            svgEl(
              "text",
              {
                x: hub.x.toFixed(1),
                y: Math.max(24, hub.y - Math.max(46, baseScale * 0.34)).toFixed(1),
                "text-anchor": "middle",
                fill: meta.color,
                opacity: isFocused ? "0.85" : "0.3",
                "font-family": "'JetBrains Mono', monospace",
                "font-size": "10.5",
                "font-weight": "700",
                "letter-spacing": "0.08em",
              },
              meta.roman + " · " + meta.label.toUpperCase()
            )
          );
        });
      } else if (mode === "timeline_spiral") {
        [
          { r: 0.34, lbl: "СКОРО" },
          { r: 0.62, lbl: "ДАЛЕЕ" },
          { r: 0.92, lbl: "ГОРИЗОНТ" },
        ].forEach(function (ring) {
          layers.guides.appendChild(
            svgEl("ellipse", {
              cx: cx.toFixed(1),
              cy: cy.toFixed(1),
              rx: (ring.r * baseScale * 1.14).toFixed(1),
              ry: (ring.r * baseScale * 0.78).toFixed(1),
              fill: "none",
              stroke: "rgba(148, 163, 184, 0.18)",
              "stroke-width": "1",
              "stroke-dasharray": "3 7",
            })
          );
          layers.guides.appendChild(
            svgEl(
              "text",
              {
                x: cx.toFixed(1),
                y: (cy - ring.r * baseScale * 0.78 - 6).toFixed(1),
                "text-anchor": "middle",
                fill: "rgba(203, 213, 225, 0.48)",
                "font-family": "'JetBrains Mono', monospace",
                "font-size": "10",
                "font-weight": "700",
                "letter-spacing": "0.1em",
              },
              ring.lbl
            )
          );
        });

        var pathD = "";
        for (var si = 0; si <= 120; si++) {
          var sp = spiralPoint(si / 120, 0, cx, cy, baseScale);
          pathD += (si === 0 ? "M" : "L") + sp.x.toFixed(1) + "," + sp.y.toFixed(1) + " ";
        }
        layers.guides.appendChild(
          svgEl("path", {
            d: pathD,
            fill: "none",
            stroke: "url(#" + uid + "-spiral-grad)",
            "stroke-width": "2",
            "stroke-linecap": "round",
          })
        );

        for (var di = 0; di < 24; di++) {
          var cDust = svgEl("circle", {
            r: (1 + (di % 3) * 0.45).toFixed(1),
            fill: "#fde68a",
            opacity: (0.2 + (di % 4) * 0.08).toFixed(2),
          });
          layers.guides.appendChild(cDust);
          spiralDustEls.push({
            el: cDust,
            t0: di / 24,
            offset: ((di * 37) % 100 - 50) / 1400,
          });
        }
      } else {
        orbits.forEach(function (orb) {
          var meta = orbitMeta[orb.id];
          var isFocused = activeOrbit === "all" || activeOrbit === orb.id;
          var rx = (meta.orbitFactor * baseScale * 1.12).toFixed(1);
          var ry = (meta.orbitFactor * baseScale * 0.74).toFixed(1);
          layers.guides.appendChild(
            svgEl("ellipse", {
              cx: cx.toFixed(1),
              cy: cy.toFixed(1),
              rx: rx,
              ry: ry,
              transform: "rotate(-6.3 " + cx.toFixed(1) + " " + cy.toFixed(1) + ")",
              fill: "none",
              stroke: meta.color,
              "stroke-opacity": isFocused ? "0.3" : "0.1",
              "stroke-width": isFocused ? "1.3" : "1",
              "stroke-dasharray": "5 7",
            })
          );
          var markPt = orbitPoint(meta.orbitFactor, -Math.PI / 2, cx, cy, baseScale);
          layers.guides.appendChild(
            svgEl(
              "text",
              {
                x: markPt.x.toFixed(1),
                y: (markPt.y - 7).toFixed(1),
                "text-anchor": "middle",
                fill: meta.color,
                opacity: isFocused ? "0.78" : "0.28",
                "font-family": "'JetBrains Mono', monospace",
                "font-size": "10.5",
                "font-weight": "700",
                "letter-spacing": "0.08em",
              },
              meta.roman + " · " + meta.label.toUpperCase()
            )
          );
        });
      }

      // 2. Центральное ядро
      var coreG = svgEl("g", { transform: "translate(" + cx.toFixed(1) + "," + cy.toFixed(1) + ")" });
      var sunR = Math.max(10, (mode === "planetary" ? 13 : 11) * Math.min(zoom, 1.3));
      coreG.appendChild(svgEl("circle", { r: (sunR * 3.4).toFixed(1), fill: "url(#" + uid + "-core-glow)" }));
      if (mode === "constellations") {
        var cd = sunR * 0.72;
        coreG.appendChild(
          svgEl("polygon", {
            points: "0," + -cd + " " + cd + ",0 0," + cd + " " + -cd + ",0",
            fill: "#e0f2fe",
            stroke: "#38bdf8",
            "stroke-width": "1.2",
          })
        );
      } else {
        coreG.appendChild(
          svgEl("circle", {
            r: (sunR * 0.65).toFixed(1),
            fill: "#fef3c7",
            stroke: "rgba(251, 191, 36, 0.7)",
            "stroke-width": "1.2",
          })
        );
      }
      coreG.appendChild(
        svgEl(
          "text",
          {
            y: (sunR + 15).toFixed(1),
            "text-anchor": "middle",
            fill: "rgba(226, 232, 240, 0.85)",
            "font-family": "'JetBrains Mono', monospace",
            "font-size": "10",
            "font-weight": "700",
            "letter-spacing": "0.08em",
          },
          coreLabel
        )
      );
      layers.core.appendChild(coreG);

      // 3. Звёзды и подписи
      stars.forEach(function (s) {
        if (activeOrbit !== "all" && s._orbit !== activeOrbit) return;
        var meta = orbitMeta[s._orbit];
        var sr = s._radius * (0.8 + 0.2 * Math.min(zoom, 1.6));
        s._sr = sr;
        var matches = starMatchesFilters(s);
        var baseOpacity = matches ? 1 : 0.24;

        var g = svgEl("g", {
          class: "psys-node",
          "data-star-id": s.id,
          opacity: String(baseOpacity),
        });

        // Мягкое свечение
        g.appendChild(svgEl("circle", { r: (sr * 2.4).toFixed(1), fill: "url(#" + uid + "-glow-" + meta.tone + ")" }));

        // Кометный хвост для соревнований на спирали времени
        var tailEl = null;
        if (mode === "timeline_spiral" && s._orbit === "competition") {
          var tLen = sr * 4.5;
          tailEl = svgEl("polygon", {
            points: "0," + (-sr * 0.55).toFixed(1) + " " + tLen.toFixed(1) + ",0 0," + (sr * 0.55).toFixed(1),
            fill: "url(#" + uid + "-comet-tail)",
          });
          g.appendChild(tailEl);
        }

        // Радиоволна для открытых команд
        var waveEl = null;
        if (mode === "constellations" && s.is_open !== false && matches) {
          waveEl = svgEl("circle", {
            r: (sr + 5).toFixed(1),
            fill: "none",
            stroke: meta.color,
            "stroke-width": "1.1",
            opacity: "0",
          });
          g.appendChild(waveEl);
        }

        // Ореол наставника / события / сбора команд
        if (s.ring) {
          g.appendChild(
            svgEl("ellipse", {
              rx: (sr * 1.65).toFixed(1),
              ry: (sr * 0.7).toFixed(1),
              transform: "rotate(-20)",
              fill: "none",
              stroke: "#38bdf8",
              "stroke-width": "1.4",
              opacity: "0.9",
            })
          );
        }

        // Основное тело звезды
        if (mode === "constellations") {
          var dr = sr * 1.15;
          g.appendChild(
            svgEl("polygon", {
              points: "0," + -dr.toFixed(1) + " " + dr.toFixed(1) + ",0 0," + dr.toFixed(1) + " " + -dr.toFixed(1) + ",0",
              fill: meta.color,
              stroke: meta.rim,
              "stroke-width": "1.2",
            })
          );
        } else {
          g.appendChild(
            svgEl("circle", {
              r: sr.toFixed(1),
              fill: meta.color,
              stroke: meta.rim,
              "stroke-width": "1.2",
            })
          );
          g.appendChild(
            svgEl("circle", {
              cx: (-sr * 0.25).toFixed(1),
              cy: (-sr * 0.25).toFixed(1),
              r: (sr * 0.28).toFixed(1),
              fill: "#ffffff",
              opacity: "0.65",
            })
          );
        }

        // Спутники
        var moons = Math.min(Number(s.moons || 0), 5);
        var moonEls = [];
        for (var m = 0; m < moons; m++) {
          var mCircle = svgEl("circle", { r: "1.8", fill: "#e2e8f0" });
          g.appendChild(mCircle);
          moonEls.push({ el: mCircle, idx: m, total: moons, dist: sr + 5.5 + (m % 2) * 3 });
        }

        // Кольцо выделения
        var selRing = svgEl("circle", {
          r: (sr + 6).toFixed(1),
          fill: "none",
          stroke: "#f8fafc",
          "stroke-width": "1.6",
          opacity: "0",
        });
        g.appendChild(selRing);

        // Чип даты над событием на спирали времени
        if (mode === "timeline_spiral" && s.date_short) {
          g.appendChild(
            svgEl(
              "text",
              {
                y: (-sr - 8).toFixed(1),
                "text-anchor": "middle",
                fill: meta.rim,
                "font-family": "'JetBrains Mono', monospace",
                "font-size": "10",
                "font-weight": "700",
              },
              s.date_short.toUpperCase()
            )
          );
        }

        layers.stars.appendChild(g);
        nodeEls[String(s.id)] = {
          g: g,
          selRing: selRing,
          waveEl: waveEl,
          tailEl: tailEl,
          moonEls: moonEls,
          meta: meta,
        };

        // Чёткая векторная подпись в отдельном верхнем слое
        var shortTitle = truncate(s.title, 24);
        var lblG = svgEl("g", { class: "psys-lbl", "data-star-id": s.id });
        var rect = svgEl("rect", {
          x: "0",
          y: "-11",
          height: "22",
          rx: "4",
          fill: "rgba(9, 14, 26, 0.88)",
          stroke: "rgba(148, 163, 184, 0.3)",
          "stroke-width": "1",
        });
        var txt = svgEl(
          "text",
          {
            x: "8",
            y: "3.5",
            fill: "#e2e8f0",
            "font-family": "'Montserrat', sans-serif",
            "font-size": "11.5",
            "font-weight": "600",
          },
          shortTitle
        );
        lblG.appendChild(rect);
        lblG.appendChild(txt);
        layers.labels.appendChild(lblG);

        // Измеряем реальную ширину SVG-текста для точной рамки
        var textW = 0;
        try {
          textW = txt.getComputedTextLength();
        } catch (err) {}
        var pillW = Math.max(48, Math.ceil(textW || shortTitle.length * 6.8) + 16);
        rect.setAttribute("width", String(pillW));
        labelEls[String(s.id)] = { g: lblG, rect: rect, txt: txt, w: pillW };
      });

      refreshSelectionStyles();
    }

    function refreshSelectionStyles() {
      Object.keys(nodeEls).forEach(function (id) {
        var item = nodeEls[id];
        var lbl = labelEls[id];
        var isSel = id === selectedId;
        var isHov = id === String(hoveredId);
        var active = isSel || isHov;

        item.selRing.setAttribute("opacity", isSel ? "0.95" : "0");

        if (lbl) {
          lbl.rect.setAttribute("stroke", active ? "#34d399" : "rgba(148, 163, 184, 0.28)");
          lbl.rect.setAttribute("stroke-width", active ? "1.4" : "1");
          lbl.rect.setAttribute("fill", active ? "rgba(11, 18, 34, 0.96)" : "rgba(9, 14, 26, 0.84)");
          lbl.txt.setAttribute("fill", active ? "#ffffff" : "#cbd5e1");
          lbl.txt.setAttribute("font-weight", active ? "700" : "600");
        }
      });
      layoutLabels();
    }

    function layoutLabels() {
      if (!layers.labels) return;
      var vis = visibleStars().slice();
      if (!vis.length) return;

      // Приоритет: наведённый -> выбранный -> совпадающий тег -> больший вес
      vis.sort(function (a, b) {
        var aHov = String(a.id) === String(hoveredId) ? 1 : 0;
        var bHov = String(b.id) === String(hoveredId) ? 1 : 0;
        if (aHov !== bHov) return bHov - aHov;
        var aSel = String(a.id) === selectedId ? 1 : 0;
        var bSel = String(b.id) === selectedId ? 1 : 0;
        if (aSel !== bSel) return bSel - aSel;
        var aTag = activeTagId && a._tagIds[String(activeTagId)] ? 1 : 0;
        var bTag = activeTagId && b._tagIds[String(activeTagId)] ? 1 : 0;
        if (aTag !== bTag) return bTag - aTag;
        return (Number(b.weight || 0) + Number(b.moons || 0)) - (Number(a.weight || 0) + Number(a.moons || 0));
      });

      var maxBgLabels =
        labelMode === "focus"
          ? 0
          : labelMode === "all"
          ? vis.length
          : isExpanded || zoom >= 1.35
          ? 14
          : Math.min(6, Math.max(4, Math.floor(viewW / 145)));

      var placed = [];
      var bgShown = 0;

      // Размещаем активные и прочие без перекрытий (4 кандидата позиции вокруг узла)
      vis.forEach(function (s) {
        var id = String(s.id);
        var lbl = labelEls[id];
        if (!lbl) return;

        var isSel = id === selectedId;
        var isHov = id === String(hoveredId);
        var isFocus = isSel || isHov;
        var matches = starMatchesFilters(s);
        var tagFocus = !!(activeTagId && s._tagIds[String(activeTagId)]);

        if (!isFocus && labelMode === "focus" && !tagFocus) {
          lbl.g.setAttribute("display", "none");
          return;
        }
        if (!isFocus && !tagFocus && !matches) {
          lbl.g.setAttribute("display", "none");
          return;
        }
        if (!isFocus && !tagFocus && labelMode === "auto" && bgShown >= maxBgLabels) {
          lbl.g.setAttribute("display", "none");
          return;
        }

        var w = lbl.w;
        var h = 22;
        var gap = s._sr + 8;
        var candidates = [
          { x: s._sx + gap, y: s._sy - h / 2 },
          { x: s._sx - gap - w, y: s._sy - h / 2 },
          { x: s._sx - w / 2, y: s._sy - gap - h },
          { x: s._sx - w / 2, y: s._sy + gap },
        ];

        var chosen = null;
        for (var ci = 0; ci < candidates.length; ci++) {
          var cand = candidates[ci];
          var box = {
            x: Math.min(Math.max(8, cand.x), Math.max(8, viewW - w - 8)),
            y: Math.min(Math.max(36, cand.y), Math.max(36, viewH - h - 34)),
            w: w,
            h: h,
          };
          var collides = placed.some(function (pb) {
            return rectsOverlap(box, pb, 5);
          });
          if (!collides) {
            chosen = box;
            break;
          }
        }

        if (!chosen && isFocus) {
          chosen = {
            x: Math.min(Math.max(8, s._sx + gap), Math.max(8, viewW - w - 8)),
            y: Math.min(Math.max(36, s._sy - h / 2), Math.max(36, viewH - h - 34)),
            w: w,
            h: h,
          };
        } else if (!chosen && labelMode === "all") {
          chosen = {
            x: Math.min(Math.max(8, s._sx + gap), Math.max(8, viewW - w - 8)),
            y: Math.min(Math.max(36, s._sy - h / 2), Math.max(36, viewH - h - 34)),
            w: w,
            h: h,
          };
        }

        if (!chosen) {
          lbl.g.setAttribute("display", "none");
          return;
        }

        lbl.g.setAttribute("display", "inline");
        lbl.g.setAttribute(
          "transform",
          "translate(" + chosen.x.toFixed(1) + "," + (chosen.y + h / 2).toFixed(1) + ")"
        );
        placed.push(chosen);
        if (!isFocus) bgShown++;
      });

      // Поднимаем выделенную и наведённую подписи поверх остальных
      if (selectedId && labelEls[selectedId]) {
        layers.labels.appendChild(labelEls[selectedId].g);
      }
      if (hoveredId && labelEls[String(hoveredId)]) {
        layers.labels.appendChild(labelEls[String(hoveredId)].g);
      }
    }

    function updateDynamicLinks() {
      if (!layers.links) return;
      while (layers.links.firstChild) layers.links.removeChild(layers.links.firstChild);

      var cx = viewW * 0.5 + panX;
      var cy = viewH * 0.52 + panY;
      var vis = visibleStars();
      var focusStar = starMap[String(hoveredId)] || starMap[selectedId];

      function drawArc(a, b, color, opacity, width) {
        var mx = (a._sx + b._sx) * 0.5 + (cx - (a._sx + b._sx) * 0.5) * 0.16;
        var my = (a._sy + b._sy) * 0.5 + (cy - (a._sy + b._sy) * 0.5) * 0.16;
        layers.links.appendChild(
          svgEl("path", {
            d: "M" + a._sx.toFixed(1) + "," + a._sy.toFixed(1) + " Q" + mx.toFixed(1) + "," + my.toFixed(1) + " " + b._sx.toFixed(1) + "," + b._sy.toFixed(1),
            fill: "none",
            stroke: color,
            "stroke-opacity": String(opacity),
            "stroke-width": String(width),
          })
        );
      }

      if (activeTagId) {
        var tagged = vis.filter(function (s) {
          return !!s._tagIds[String(activeTagId)];
        });
        for (var i = 0; i < tagged.length - 1; i++) {
          drawArc(tagged[i], tagged[i + 1], "#34d399", 0.45, 1.5);
        }
      } else if (focusStar && focusStar.tags && focusStar.tags.length) {
        var fTags = focusStar._tagIds;
        vis.forEach(function (other) {
          if (String(other.id) === String(focusStar.id)) return;
          var shares = Object.keys(fTags).some(function (tid) {
            return !!other._tagIds[tid];
          });
          if (shares) drawArc(focusStar, other, "#38bdf8", 0.36, 1.3);
        });
      }
    }

    function updateFrame() {
      if (!stageWrap) return;
      if (needsSceneRebuild) buildScene();
      drawAmbientCanvas();

      var cx = viewW * 0.5 + panX;
      var cy = viewH * 0.52 + panY;
      var baseScale = Math.min(viewW * 0.4, viewH * 0.44) * zoom;

      stars.forEach(function (s) {
        if (mode === "constellations") {
          var meta = orbitMeta[s._orbit];
          var hub = sectorCenter(meta, cx, cy, baseScale);
          var sx = paused ? 0 : Math.cos(simTime * 0.5 + s._driftPhase) * 3.0;
          var sy = paused ? 0 : Math.sin(simTime * 0.42 + s._driftPhase) * 2.5;
          s._sx = hub.x + Math.cos(s._clusterA) * s._clusterR * baseScale * 1.05 + sx;
          s._sy = hub.y + Math.sin(s._clusterA) * s._clusterR * baseScale * 0.78 + sy;
        } else if (mode === "timeline_spiral") {
          var driftT = paused ? 0 : Math.sin(simTime * 0.55 + s._pulsePhase * Math.PI * 2) * 0.005;
          var sp = spiralPoint(s._spiralT + driftT, s._spiralPerp, cx, cy, baseScale);
          s._sx = sp.x;
          s._sy = sp.y;
          s._tangent = sp.tangent;
        } else {
          var angle = s._angle0 + simTime * s._speed;
          var op = orbitPoint(s._orbitFactor, angle, cx, cy, baseScale);
          s._sx = op.x;
          s._sy = op.y;
        }

        var item = nodeEls[String(s.id)];
        if (item) {
          item.g.setAttribute("transform", "translate(" + s._sx.toFixed(1) + "," + s._sy.toFixed(1) + ")");
          if (item.tailEl) {
            var tailDeg = ((s._tangent + Math.PI) * 180) / Math.PI;
            item.tailEl.setAttribute("transform", "rotate(" + tailDeg.toFixed(1) + ")");
          }
          if (item.waveEl) {
            if (paused) {
              item.waveEl.setAttribute("opacity", "0");
            } else {
              var wt = (simTime * 0.42 + s._pulsePhase) % 1;
              item.waveEl.setAttribute("r", (s._sr + 4 + wt * 18).toFixed(1));
              item.waveEl.setAttribute("opacity", ((1 - wt) * 0.45).toFixed(2));
            }
          }
          item.moonEls.forEach(function (me) {
            var mAng = s._moonPhase + (me.idx / me.total) * Math.PI * 2 + simTime * 0.85;
            me.el.setAttribute("cx", (Math.cos(mAng) * me.dist).toFixed(1));
            me.el.setAttribute("cy", (Math.sin(mAng) * me.dist).toFixed(1));
          });
        }
      });

      // Лёгкое расталкивание узлов, чтобы звёзды в созвездиях/спирали не слипались
      var activeList = visibleStars();
      if (mode !== "planetary" && activeList.length > 1) {
        for (var pass = 0; pass < 3; pass++) {
          for (var ia = 0; ia < activeList.length; ia++) {
            for (var ib = ia + 1; ib < activeList.length; ib++) {
              var sa = activeList[ia];
              var sb = activeList[ib];
              var dx = sb._sx - sa._sx;
              var dy = sb._sy - sa._sy;
              var d = Math.hypot(dx, dy) || 0.01;
              var minDist = sa._sr + sb._sr + 22;
              if (d < minDist) {
                var push = (minDist - d) * 0.5;
                var ux = dx / d;
                var uy = dy / d;
                sa._sx -= ux * push;
                sa._sy -= uy * push;
                sb._sx += ux * push;
                sb._sy += uy * push;
                if (nodeEls[String(sa.id)]) {
                  nodeEls[String(sa.id)].g.setAttribute("transform", "translate(" + sa._sx.toFixed(1) + "," + sa._sy.toFixed(1) + ")");
                }
                if (nodeEls[String(sb.id)]) {
                  nodeEls[String(sb.id)].g.setAttribute("transform", "translate(" + sb._sx.toFixed(1) + "," + sb._sy.toFixed(1) + ")");
                }
              }
            }
          }
        }
      }

      layoutLabels();

      sectorLines.forEach(function (sl) {
        var x1 = sl.a ? sl.a._sx : sl.cx;
        var y1 = sl.a ? sl.a._sy : sl.cy;
        sl.el.setAttribute("x1", x1.toFixed(1));
        sl.el.setAttribute("y1", y1.toFixed(1));
        sl.el.setAttribute("x2", sl.b._sx.toFixed(1));
        sl.el.setAttribute("y2", sl.b._sy.toFixed(1));
      });

      spiralDustEls.forEach(function (de) {
        var tCur = paused ? de.t0 : (de.t0 + simTime * 0.04) % 1;
        var dp = spiralPoint(tCur, de.offset, cx, cy, baseScale);
        de.el.setAttribute("cx", dp.x.toFixed(1));
        de.el.setAttribute("cy", dp.y.toFixed(1));
      });

      updateDynamicLinks();
    }

    function resizeStage() {
      if (!stageWrap) return;
      var rect = stageWrap.getBoundingClientRect();
      var w = Math.max(300, rect.width);
      var h = Math.max(400, rect.height);
      var dpr = window.devicePixelRatio || 1;
      viewW = w;
      viewH = h;
      if (bgCanvas) {
        var pxW = Math.round(w * dpr);
        var pxH = Math.round(h * dpr);
        if (bgCanvas.width !== pxW || bgCanvas.height !== pxH) {
          bgCanvas.width = pxW;
          bgCanvas.height = pxH;
        }
      }
      needsSceneRebuild = true;
      updateFrame();
    }

    function findStarAt(x, y) {
      var best = null;
      var bestDist = Infinity;
      stars.forEach(function (s) {
        if (activeOrbit !== "all" && s._orbit !== activeOrbit) return;
        var dist = Math.hypot(x - s._sx, y - s._sy);
        if (dist <= Math.max(s._sr + 12, 18) && dist < bestDist) {
          best = s;
          bestDist = dist;
        }
      });
      return best;
    }

    function showTooltip(star, x, y) {
      if (!tooltip) return;
      tooltip.textContent = star.tooltip || (star.title + " · " + star.orbit_label);
      tooltip.hidden = false;
      var tx = Math.min(Math.max(12, x + 14), viewW - 240);
      var ty = Math.max(12, y - 36);
      tooltip.style.transform = "translate(" + tx.toFixed(0) + "px, " + ty.toFixed(0) + "px)";
    }

    function hideTooltip() {
      if (tooltip) tooltip.hidden = true;
    }

    svg.addEventListener("pointerdown", function (e) {
      isDragging = true;
      dragMoved = false;
      dragStartX = e.clientX;
      dragStartY = e.clientY;
      dragPanX = panX;
      dragPanY = panY;
      if (svg.setPointerCapture) {
        try {
          svg.setPointerCapture(e.pointerId);
        } catch (err) {}
      }
    });

    svg.addEventListener("pointermove", function (e) {
      var rect = svg.getBoundingClientRect();
      var lx = e.clientX - rect.left;
      var ly = e.clientY - rect.top;

      if (isDragging) {
        var dx = e.clientX - dragStartX;
        var dy = e.clientY - dragStartY;
        if (Math.hypot(dx, dy) > 5) dragMoved = true;
        panX = dragPanX + dx;
        panY = dragPanY + dy;
        hideTooltip();
        needsSceneRebuild = true;
        updateFrame();
        return;
      }

      var targetEl = e.target && e.target.closest ? e.target.closest("[data-star-id]") : null;
      var hit = targetEl ? starMap[targetEl.getAttribute("data-star-id")] : findStarAt(lx, ly);
      var nextHover = hit ? String(hit.id) : null;
      if (nextHover !== hoveredId) {
        hoveredId = nextHover;
        svg.style.cursor = hit ? "pointer" : "grab";
        refreshSelectionStyles();
        updateDynamicLinks();
      }
      if (hit) showTooltip(hit, lx, ly);
      else hideTooltip();
    });

    svg.addEventListener("pointerup", function (e) {
      if (!isDragging) return;
      isDragging = false;
      if (!dragMoved) {
        var rect = svg.getBoundingClientRect();
        var targetEl = e.target && e.target.closest ? e.target.closest("[data-star-id]") : null;
        var hit = targetEl
          ? starMap[targetEl.getAttribute("data-star-id")]
          : findStarAt(e.clientX - rect.left, e.clientY - rect.top);
        if (hit) {
          if (selectedId === String(hit.id) && e.detail >= 2) {
            window.location.href = hit.url;
            return;
          }
          selectStar(hit.id);
        }
      }
    });

    svg.addEventListener("pointerleave", function () {
      isDragging = false;
      hoveredId = null;
      hideTooltip();
      refreshSelectionStyles();
      updateDynamicLinks();
    });

    svg.addEventListener(
      "wheel",
      function (e) {
        e.preventDefault();
        var factor = e.deltaY < 0 ? 1.12 : 0.89;
        zoom = Math.min(2.5, Math.max(0.65, zoom * factor));
        needsSceneRebuild = true;
        updateFrame();
      },
      { passive: false }
    );

    svg.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        stepSelection(1);
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        stepSelection(-1);
      } else if (e.key === "Enter" && starMap[selectedId]) {
        window.location.href = starMap[selectedId].url;
      }
    });

    if (motionBtn) {
      motionBtn.addEventListener("click", function () {
        paused = !paused;
        updateMotionLabel();
        lastFrameTime = performance.now();
        ensureLoop();
      });
    }
    if (labelsBtn) {
      labelsBtn.addEventListener("click", function () {
        labelMode =
          labelMode === "auto" ? "all" : labelMode === "all" ? "focus" : "auto";
        updateLabelsButton();
        layoutLabels();
      });
    }
    function setExpanded(next) {
      isExpanded = !!next;
      section.classList.toggle("is-expanded", isExpanded);
      document.body.classList.toggle("psys-scroll-locked", isExpanded);
      if (expandBtn) {
        expandBtn.setAttribute("aria-pressed", isExpanded ? "true" : "false");
        expandBtn.classList.toggle("is-active", isExpanded);
        if (window.IT32UiIcon) {
          window.IT32UiIcon.setContent(expandBtn, isExpanded ? "close" : "expand", isExpanded ? "Свернуть" : "Развернуть");
        } else {
          expandBtn.textContent = isExpanded ? "Свернуть" : "Развернуть";
        }
      }
      window.requestAnimationFrame(resizeStage);
    }
    if (expandBtn) {
      expandBtn.addEventListener("click", function () {
        setExpanded(!isExpanded);
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && isExpanded) {
          setExpanded(false);
        }
      });
    }
    if (zoomInBtn) {
      zoomInBtn.addEventListener("click", function () {
        zoom = Math.min(2.5, zoom * 1.2);
        needsSceneRebuild = true;
        updateFrame();
      });
    }
    if (zoomOutBtn) {
      zoomOutBtn.addEventListener("click", function () {
        zoom = Math.max(0.65, zoom / 1.2);
        needsSceneRebuild = true;
        updateFrame();
      });
    }
    if (zoomResetBtn) {
      zoomResetBtn.addEventListener("click", function () {
        zoom = 1;
        panX = 0;
        panY = 0;
        needsSceneRebuild = true;
        updateFrame();
      });
    }
    if (prevBtn) prevBtn.addEventListener("click", function () { stepSelection(-1); });
    if (nextBtn) nextBtn.addEventListener("click", function () { stepSelection(1); });

    if (orbitsBar) {
      orbitsBar.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-orbit]");
        if (btn) setActiveOrbit(btn.getAttribute("data-orbit"));
      });
    }
    if (constellationsBar) {
      constellationsBar.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-tag-id]");
        if (btn) setActiveTag(btn.getAttribute("data-tag-id"));
      });
    }

    function applyViewMode(modeName) {
      viewSwitchButtons.forEach(function (b) {
        b.classList.toggle("is-active", b.getAttribute("data-psys-view") === modeName);
      });
      section.hidden = modeName === "cards";
      if (cardsSection) cardsSection.hidden = modeName === "cosmos";
      try {
        window.localStorage.setItem(storageKey, modeName);
      } catch (e) {}
      if (modeName !== "cards") resizeStage();
      ensureLoop();
    }

    if (viewSwitchButtons.length) {
      viewSwitchButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
          applyViewMode(btn.getAttribute("data-psys-view"));
        });
      });
      try {
        var savedMode = window.localStorage.getItem(storageKey);
        if (savedMode === "cosmos" || savedMode === "cards" || savedMode === "both") {
          applyViewMode(savedMode);
        }
      } catch (e) {}
    }

    function tick(now) {
      rafId = 0;
      if (paused || !isInView || section.hidden) return;
      var dt = Math.min(0.05, Math.max(0, (now - lastFrameTime) / 1000));
      lastFrameTime = now;
      simTime += dt;
      updateFrame();
      rafId = window.requestAnimationFrame(tick);
    }

    function ensureLoop() {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
      if (!paused && isInView && !section.hidden) {
        lastFrameTime = performance.now();
        rafId = window.requestAnimationFrame(tick);
      } else {
        updateFrame();
      }
    }

    if (window.IntersectionObserver) {
      var io = new IntersectionObserver(
        function (entries) {
          isInView = entries.some(function (en) {
            return en.isIntersecting;
          });
          ensureLoop();
        },
        { threshold: 0.05 }
      );
      io.observe(section);
    }

    if (window.ResizeObserver && stageWrap) {
      var resizeRaf = 0;
      var ro = new ResizeObserver(function () {
        if (resizeRaf) window.cancelAnimationFrame(resizeRaf);
        resizeRaf = window.requestAnimationFrame(resizeStage);
      });
      ro.observe(stageWrap);
    } else {
      window.addEventListener("resize", resizeStage);
    }

    renderInspector();
    resizeStage();
    ensureLoop();
  }

  function boot() {
    if (initialized) return;
    initialized = true;
    document.querySelectorAll(".psys-shell[data-psys-script]").forEach(initStarSystem);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
