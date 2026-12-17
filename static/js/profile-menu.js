(function () {
  var shell = document.getElementById("prof-tabs-shell");
  var tablist = document.getElementById("prof-tablist");
  var glide = document.getElementById("prof-tab-glide");
  var orbitBtn = document.getElementById("prof-orbit-toggle");
  var hero = document.getElementById("prof-hero");

  var reducedQuery =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduced = !!(reducedQuery && reducedQuery.matches);

  // Пауза/запуск орбиты вокруг аватара (WCAG 2.2.2)
  if (hero && orbitBtn) {
    var paused = reduced;
    function syncOrbitState() {
      hero.classList.toggle("is-paused", paused);
      orbitBtn.textContent = paused ? "Запустить орбиту" : "Пауза орбиты";
    }
    syncOrbitState();
    orbitBtn.addEventListener("click", function () {
      paused = !paused;
      syncOrbitState();
    });
  }

  // Лёгкий count-up для счётчиков при первом открытии профиля
  if (!reduced) {
    document.querySelectorAll("[data-prof-count]").forEach(function (el) {
      var target = parseInt(el.getAttribute("data-prof-count") || "0", 10);
      if (!target || target <= 0 || isNaN(target)) return;
      var start = performance.now();
      var duration = 420;
      function step(now) {
        var progress = Math.min(1, (now - start) / duration);
        var eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = String(Math.round(target * eased));
        if (progress < 1) {
          window.requestAnimationFrame(step);
        } else {
          el.textContent = String(target);
        }
      }
      window.requestAnimationFrame(step);
    });
  }

  if (!shell || !tablist) return;

  var tabs = Array.prototype.slice.call(tablist.querySelectorAll('[role="tab"]'));
  var panels = Array.prototype.slice.call(shell.querySelectorAll('[role="tabpanel"]'));
  if (!tabs.length || !panels.length) return;

  function positionGlide(activeTab) {
    if (!glide || !activeTab) return;
    var left = activeTab.offsetLeft;
    var width = activeTab.offsetWidth;
    glide.style.transform =
      "translateX(" + left + "px) scaleX(" + Math.max(0.01, width / 100) + ")";
    glide.style.opacity = "1";
  }

  function activateTab(tabKey, options) {
    var opts = options || {};
    var targetTab =
      tabs.find(function (t) {
        return t.getAttribute("data-prof-tab") === tabKey;
      }) || tabs[0];
    var targetKey = targetTab.getAttribute("data-prof-tab");

    tabs.forEach(function (tab) {
      var isSelected = tab === targetTab;
      tab.setAttribute("aria-selected", isSelected ? "true" : "false");
      tab.tabIndex = isSelected ? 0 : -1;
    });

    panels.forEach(function (panel) {
      var isMatch = panel.getAttribute("data-prof-panel") === targetKey;
      if (isMatch) {
        panel.removeAttribute("hidden");
        panel.setAttribute("tabindex", "0");
        panel.classList.remove("is-entering");
        if (!reduced) {
          void panel.offsetWidth;
          panel.classList.add("is-entering");
        }
      } else {
        panel.setAttribute("hidden", "until-found");
        panel.removeAttribute("tabindex");
        panel.classList.remove("is-entering");
      }
    });

    if (opts.scrollTab && targetTab.scrollIntoView) {
      targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
    if (opts.focusTab) {
      targetTab.focus();
    }
    if (opts.updateHash && window.history && window.history.replaceState) {
      var nextHash = targetKey === "overview" ? "" : "#" + targetKey;
      window.history.replaceState(
        null,
        "",
        window.location.pathname + window.location.search + nextHash
      );
    }

    positionGlide(targetTab);
  }

  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      activateTab(tab.getAttribute("data-prof-tab"), {
        updateHash: true,
        scrollTab: true,
      });
    });
  });

  tablist.addEventListener("keydown", function (e) {
    var currentIdx = tabs.indexOf(document.activeElement);
    if (currentIdx === -1) return;
    var nextIdx = -1;
    if (e.key === "ArrowRight") nextIdx = (currentIdx + 1) % tabs.length;
    else if (e.key === "ArrowLeft") nextIdx = (currentIdx - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = tabs.length - 1;
    if (nextIdx !== -1) {
      e.preventDefault();
      activateTab(tabs[nextIdx].getAttribute("data-prof-tab"), {
        focusTab: true,
        updateHash: true,
        scrollTab: true,
      });
    }
  });

  // Автоматическое раскрытие вкладки при нативном поиске по странице (Ctrl+F)
  panels.forEach(function (panel) {
    panel.addEventListener("beforematch", function () {
      activateTab(panel.getAttribute("data-prof-panel"), { updateHash: false });
    });
  });

  function resolveInitialTab() {
    var hash = (window.location.hash || "").replace(/^#/, "");
    if (!hash) return "overview";
    if (hash.indexOf("wall") === 0) return "wall";
    var direct = tabs.find(function (t) {
      return t.getAttribute("data-prof-tab") === hash;
    });
    return direct ? hash : "overview";
  }

  activateTab(resolveInitialTab(), { updateHash: false });

  window.addEventListener("hashchange", function () {
    activateTab(resolveInitialTab(), { updateHash: false, scrollTab: true });
  });

  if (window.ResizeObserver) {
    var glideRaf = 0;
    var ro = new ResizeObserver(function () {
      if (glideRaf) window.cancelAnimationFrame(glideRaf);
      glideRaf = window.requestAnimationFrame(function () {
        var active = tabs.find(function (t) {
          return t.getAttribute("aria-selected") === "true";
        });
        positionGlide(active);
      });
    });
    ro.observe(tablist);
  }

  /* ---------- Интерактивный SVG-радар навыков ---------- */
  var radarDataEl = document.getElementById("prof-radar-data");
  var radarCard = document.getElementById("prof-radar-card");
  var radarSvg = document.getElementById("prof-radar-svg");
  var radarDetail = document.getElementById("prof-radar-detail");
  var radarCompareBtn = document.getElementById("prof-radar-compare");
  var radarExpandBtn = document.getElementById("prof-radar-expand");

  if (radarExpandBtn && radarCard) {
    function setRadarExpanded(expanded) {
      radarCard.classList.toggle("is-expanded", expanded);
      document.body.classList.toggle("psys-scroll-locked", expanded);
      radarExpandBtn.setAttribute("aria-pressed", expanded ? "true" : "false");
      radarExpandBtn.classList.toggle("is-active", expanded);
      if (window.IT32UiIcon) {
        window.IT32UiIcon.setContent(radarExpandBtn, expanded ? "close" : "expand", expanded ? "Свернуть" : "Развернуть");
      } else {
        radarExpandBtn.textContent = expanded ? "Свернуть" : "Развернуть";
      }
    }
    radarExpandBtn.addEventListener("click", function () {
      setRadarExpanded(!radarCard.classList.contains("is-expanded"));
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && radarCard.classList.contains("is-expanded")) {
        setRadarExpanded(false);
      }
    });
  }

  if (radarDataEl && radarSvg) {
    var radarData = null;
    try {
      radarData = JSON.parse(radarDataEl.textContent);
    } catch (e) {}

    var axes = (radarData && radarData.axes) || [];
    var viewerAxes = (radarData && radarData.viewer) || null;
    var viewerName = (radarData && radarData.viewer_name) || "";
    var showCompare = false;

    if (axes.length >= 3) {
      var SVG_NS = "http://www.w3.org/2000/svg";
      var activeAxisIdx = 0;
      var bestIdx = 0;
      axes.forEach(function (a, i) {
        if (a.score > axes[bestIdx].score) bestIdx = i;
      });
      activeAxisIdx = bestIdx;

      function sEl(tag, attrs, text) {
        var el = document.createElementNS(SVG_NS, tag);
        if (attrs) {
          Object.keys(attrs).forEach(function (k) {
            el.setAttribute(k, String(attrs[k]));
          });
        }
        if (text !== undefined && text !== null) el.textContent = String(text);
        return el;
      }

      function axisPt(idx, normRadius, cx, cy, maxR) {
        var angle = -Math.PI / 2 + (idx * Math.PI * 2) / axes.length;
        return {
          x: cx + Math.cos(angle) * maxR * normRadius,
          y: cy + Math.sin(angle) * maxR * normRadius,
          angle: angle,
        };
      }

      function polyPoints(values, cx, cy, maxR) {
        return values
          .map(function (v, idx) {
            var r = Math.max(0.08, Math.min(1, Number(v || 0) / 100));
            var p = axisPt(idx, r, cx, cy, maxR);
            return p.x.toFixed(1) + "," + p.y.toFixed(1);
          })
          .join(" ");
      }

      function renderRadarDetail() {
        if (!radarDetail) return;
        radarDetail.innerHTML = "";
        var ax = axes[activeAxisIdx] || axes[0];

        var head = document.createElement("div");
        head.className = "prof-radar-detail-head";
        var h3 = document.createElement("h3");
        h3.textContent = ax.label;
        var badge = document.createElement("span");
        badge.className = "prof-radar-score-pill";
        badge.textContent = ax.score + "%";
        head.appendChild(h3);
        head.appendChild(badge);
        radarDetail.appendChild(head);

        if (showCompare && viewerAxes && viewerAxes[activeAxisIdx]) {
          var cmp = document.createElement("p");
          cmp.className = "prof-radar-cmp-note";
          cmp.textContent =
            "Ваш показатель (" +
            viewerName +
            "): " +
            viewerAxes[activeAxisIdx].score +
            "%";
          radarDetail.appendChild(cmp);
        }

        if (ax.skills && ax.skills.length) {
          var list = document.createElement("ul");
          list.className = "prof-radar-skill-list";
          ax.skills.forEach(function (sk) {
            var li = document.createElement("li");
            var name = document.createElement("b");
            name.textContent = sk.name;
            var lvl = document.createElement("span");
            lvl.className = "badge";
            lvl.textContent = sk.level;
            li.appendChild(name);
            li.appendChild(lvl);
            list.appendChild(li);
          });
          radarDetail.appendChild(list);
        } else {
          var empty = document.createElement("p");
          empty.className = "meta";
          empty.textContent = "Навыки в этом направлении пока не указаны.";
          radarDetail.appendChild(empty);
        }

        var summary = document.createElement("div");
        summary.className = "prof-radar-legend-row";
        var ownDot = document.createElement("span");
        ownDot.textContent = "● Профиль";
        ownDot.style.color = "#34d399";
        summary.appendChild(ownDot);
        if (showCompare && viewerAxes) {
          var vDot = document.createElement("span");
          vDot.textContent = "◌ Вы (" + viewerName + ")";
          vDot.style.color = "#38bdf8";
          summary.appendChild(vDot);
        }
        radarDetail.appendChild(summary);
      }

      function renderRadarSvg() {
        while (radarSvg.firstChild) radarSvg.removeChild(radarSvg.firstChild);
        radarSvg.setAttribute("viewBox", "0 0 480 280");
        var cx = 240;
        var cy = 142;
        var maxR = 80;

        // Концентрические пятиугольники сетки
        [0.2, 0.4, 0.6, 0.8, 1.0].forEach(function (lvl) {
          var pts = axes
            .map(function (_, i) {
              var p = axisPt(i, lvl, cx, cy, maxR);
              return p.x.toFixed(1) + "," + p.y.toFixed(1);
            })
            .join(" ");
          radarSvg.appendChild(
            sEl("polygon", {
              points: pts,
              fill: "none",
              stroke: "rgba(148, 163, 184, " + (lvl === 1 ? "0.3" : "0.16") + ")",
              "stroke-width": lvl === 1 ? "1.3" : "1",
            })
          );
        });

        // Лучи осей
        axes.forEach(function (ax, i) {
          var pEnd = axisPt(i, 1, cx, cy, maxR);
          radarSvg.appendChild(
            sEl("line", {
              x1: cx,
              y1: cy,
              x2: pEnd.x.toFixed(1),
              y2: pEnd.y.toFixed(1),
              stroke: i === activeAxisIdx ? "#34d399" : "rgba(148, 163, 184, 0.22)",
              "stroke-width": i === activeAxisIdx ? "1.5" : "1",
            })
          );
        });

        // Полигон сравнения (если включён)
        if (showCompare && viewerAxes) {
          var vPts = polyPoints(
            viewerAxes.map(function (a) { return a.score; }),
            cx,
            cy,
            maxR
          );
          radarSvg.appendChild(
            sEl("polygon", {
              points: vPts,
              fill: "rgba(56, 189, 248, 0.14)",
              stroke: "#38bdf8",
              "stroke-width": "1.8",
              "stroke-dasharray": "4 3",
            })
          );
        }

        // Полигон владельца профиля
        var ownerPts = polyPoints(
          axes.map(function (a) { return a.score; }),
          cx,
          cy,
          maxR
        );
        radarSvg.appendChild(
          sEl("polygon", {
            points: ownerPts,
            fill: "rgba(52, 211, 153, 0.22)",
            stroke: "#34d399",
            "stroke-width": "2.2",
            "stroke-linejoin": "round",
          })
        );

        // Вершины и кликабельные подписи осей
        axes.forEach(function (ax, i) {
          var normR = Math.max(0.08, Math.min(1, ax.score / 100));
          var pVal = axisPt(i, normR, cx, cy, maxR);
          var pEnd = axisPt(i, 1, cx, cy, maxR);
          var pLbl = axisPt(i, 1.22, cx, cy, maxR);
          var isAct = i === activeAxisIdx;

          radarSvg.appendChild(
            sEl("circle", {
              cx: pVal.x.toFixed(1),
              cy: pVal.y.toFixed(1),
              r: isAct ? "5.2" : "3.8",
              fill: isAct ? "#ffffff" : "#34d399",
              stroke: "#34d399",
              "stroke-width": "2",
            })
          );

          var hitG = sEl("g", {
            class: "prof-radar-axis-btn",
            tabindex: "0",
            role: "button",
            "aria-label": ax.label + ": " + ax.score + "%",
          });
          var anchor =
            Math.cos(pLbl.angle) > 0.25
              ? "start"
              : Math.cos(pLbl.angle) < -0.25
              ? "end"
              : "middle";
          var txt = sEl(
            "text",
            {
              x: pLbl.x.toFixed(1),
              y: pLbl.y.toFixed(1),
              "text-anchor": anchor,
              "dominant-baseline": "central",
              fill: isAct ? "#ffffff" : "#cbd5e1",
              "font-family": "'JetBrains Mono', monospace",
              "font-size": "11",
              "font-weight": isAct ? "700" : "600",
            },
            ax.label + " " + ax.score + "%"
          );
          hitG.appendChild(sEl("line", { x1: cx, y1: cy, x2: pLbl.x.toFixed(1), y2: pLbl.y.toFixed(1), stroke: "transparent", "stroke-width": "26" }));
          hitG.appendChild(sEl("circle", { cx: pEnd.x.toFixed(1), cy: pEnd.y.toFixed(1), r: "20", fill: "transparent" }));
          hitG.appendChild(sEl("circle", { cx: pLbl.x.toFixed(1), cy: pLbl.y.toFixed(1), r: "24", fill: "transparent" }));
          hitG.appendChild(txt);
          hitG.addEventListener("click", function () {
            activeAxisIdx = i;
            renderRadarSvg();
            renderRadarDetail();
          });
          hitG.addEventListener("keydown", function (e) {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              activeAxisIdx = i;
              renderRadarSvg();
              renderRadarDetail();
            }
          });
          radarSvg.appendChild(hitG);
        });
      }

      if (radarCompareBtn && viewerAxes) {
        radarCompareBtn.addEventListener("click", function () {
          showCompare = !showCompare;
          radarCompareBtn.setAttribute("aria-pressed", showCompare ? "true" : "false");
          radarCompareBtn.classList.toggle("is-active", showCompare);
          radarCompareBtn.textContent = showCompare ? "Скрыть сравнение" : "Сравнить с моим стеком";
          renderRadarSvg();
          renderRadarDetail();
        });
      }

      renderRadarSvg();
      renderRadarDetail();
    }
  }

  /* ---------- Карточка-пропуск участника (Canvas PNG + диалог) ---------- */
  var passBtn = document.getElementById("prof-pass-btn");
  var passDialog = document.getElementById("prof-pass-dialog");
  var passClose = document.getElementById("prof-pass-close");
  var passCanvas = document.getElementById("prof-pass-canvas");
  var passDownload = document.getElementById("prof-pass-download");
  var passCopy = document.getElementById("prof-pass-copy");
  var passStatus = document.getElementById("prof-pass-status");
  var passDataEl = document.getElementById("prof-passport-data");

  if (passBtn && passDialog && passCanvas && passDataEl) {
    var passData = null;
    try {
      passData = JSON.parse(passDataEl.textContent);
    } catch (e) {}

    function drawRoundRect(ctx, x, y, w, h, r) {
      var rr = Math.min(r, w / 2, h / 2);
      ctx.beginPath();
      ctx.moveTo(x + rr, y);
      ctx.arcTo(x + w, y, x + w, y + h, rr);
      ctx.arcTo(x + w, y + h, x, y + h, rr);
      ctx.arcTo(x, y + h, x, y, rr);
      ctx.arcTo(x, y, x + w, y, rr);
      ctx.closePath();
    }

    function fitText(ctx, text, maxWidth) {
      var val = String(text || "");
      if (ctx.measureText(val).width <= maxWidth) return val;
      while (val.length > 1 && ctx.measureText(val + "…").width > maxWidth) {
        val = val.slice(0, -1);
      }
      return val + "…";
    }

    function drawPassport(imgObj) {
      var ctx = passCanvas.getContext("2d");
      if (!ctx || !passData) return;
      var W = 820;
      var H = 470;
      var scale = Math.max(2, Math.min(3, window.devicePixelRatio || 2));
      passCanvas.width = Math.round(W * scale);
      passCanvas.height = Math.round(H * scale);
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";

      // Спокойный матовый тёмно-сланцевый фон
      var bg = ctx.createLinearGradient(0, 0, W, H);
      bg.addColorStop(0, "#0b1120");
      bg.addColorStop(0.55, "#111a2e");
      bg.addColorStop(1, "#090e1a");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, W, H);

      // Мягкая глубина без режущего неона
      var nebA = ctx.createRadialGradient(140, 120, 10, 140, 120, 290);
      nebA.addColorStop(0, "rgba(52, 211, 153, 0.10)");
      nebA.addColorStop(1, "rgba(52, 211, 153, 0)");
      ctx.fillStyle = nebA;
      ctx.fillRect(0, 0, W, H);

      var nebB = ctx.createRadialGradient(W - 120, H - 90, 10, W - 120, H - 90, 250);
      nebB.addColorStop(0, "rgba(56, 189, 248, 0.08)");
      nebB.addColorStop(1, "rgba(56, 189, 248, 0)");
      ctx.fillStyle = nebB;
      ctx.fillRect(0, 0, W, H);

      // Деликатная рамка и верхняя акцентная полоса
      drawRoundRect(ctx, 18, 18, W - 36, H - 36, 14);
      ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      var barGrad = ctx.createLinearGradient(42, 0, W - 42, 0);
      barGrad.addColorStop(0, "#34d399");
      barGrad.addColorStop(0.6, "#38bdf8");
      barGrad.addColorStop(1, "rgba(56, 189, 248, 0.15)");
      drawRoundRect(ctx, 40, 34, W - 80, 3, 2);
      ctx.fillStyle = barGrad;
      ctx.fill();

      // Колонтитул
      ctx.fillStyle = "#6ee7b7";
      ctx.font = "700 12px 'JetBrains Mono', Consolas, monospace";
      ctx.fillText("IT·БРЯНСК // ПРОПУСК УЧАСТНИКА", 40, 62);
      ctx.fillStyle = "#94a3b8";
      ctx.textAlign = "right";
      ctx.fillText(String(passData.role || "УЧАСТНИК").toUpperCase() + " · С " + passData.joined, W - 40, 62);
      ctx.textAlign = "left";

      // Аватар / монограмма со скруглением
      var ax = 40;
      var ay = 94;
      var aSize = 96;
      ctx.save();
      drawRoundRect(ctx, ax, ay, aSize, aSize, 14);
      ctx.clip();
      if (imgObj) {
        var iw = imgObj.naturalWidth || imgObj.width || aSize;
        var ih = imgObj.naturalHeight || imgObj.height || aSize;
        var side = Math.min(iw, ih);
        ctx.drawImage(imgObj, (iw - side) / 2, (ih - side) / 2, side, side, ax, ay, aSize, aSize);
      } else {
        ctx.fillStyle = "#162033";
        ctx.fillRect(ax, ay, aSize, aSize);
        ctx.fillStyle = "#6ee7b7";
        ctx.font = "800 40px 'JetBrains Mono', Consolas, monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(passData.initial, ax + aSize / 2, ay + aSize / 2 + 2);
        ctx.textAlign = "left";
        ctx.textBaseline = "alphabetic";
      }
      ctx.restore();
      drawRoundRect(ctx, ax, ay, aSize, aSize, 14);
      ctx.strokeStyle = "rgba(110, 231, 183, 0.55)";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // Имя и площадка
      ctx.fillStyle = "#f8fafc";
      ctx.font = "800 32px 'Montserrat', 'Segoe UI', system-ui, sans-serif";
      ctx.fillText(fitText(ctx, passData.username, W - 210), 158, 126);

      ctx.fillStyle = "#cbd5e1";
      ctx.font = "500 15px 'Montserrat', 'Segoe UI', system-ui, sans-serif";
      ctx.fillText(fitText(ctx, passData.school + " · " + passData.city, W - 210), 158, 154);

      // Навыки (скруглённые пилюли)
      var sx = 158;
      var sy = 176;
      ctx.font = "600 12px 'JetBrains Mono', Consolas, monospace";
      (passData.skills || []).forEach(function (sk) {
        var label = fitText(ctx, sk, 165);
        var w = ctx.measureText(label).width + 22;
        if (sx + w > W - 44) return;
        drawRoundRect(ctx, sx, sy, w, 26, 6);
        ctx.fillStyle = "rgba(52, 211, 153, 0.11)";
        ctx.fill();
        ctx.strokeStyle = "rgba(110, 231, 183, 0.35)";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillStyle = "#d1fae5";
        ctx.fillText(label, sx + 11, sy + 17);
        sx += w + 8;
      });

      // Счётчики активности
      var stats = passData.stats || [];
      var boxW = 132;
      stats.forEach(function (st, idx) {
        var bx = 40 + idx * (boxW + 12);
        var by = 252;
        drawRoundRect(ctx, bx, by, boxW, 88, 10);
        ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
        ctx.fill();
        ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.fillStyle = "#6ee7b7";
        ctx.font = "800 28px 'Montserrat', 'Segoe UI', system-ui, sans-serif";
        ctx.fillText(String(st.value), bx + 16, by + 43);
        ctx.fillStyle = "#94a3b8";
        ctx.font = "600 11px 'JetBrains Mono', Consolas, monospace";
        ctx.fillText(String(st.label || "").toUpperCase(), bx + 16, by + 68);
      });

      // Лаконичная орбитальная печать справа вместо резкой шумной матрицы
      var cx = W - 110;
      var cy = 296;
      ctx.save();
      ctx.strokeStyle = "rgba(110, 231, 183, 0.35)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(cx, cy, 46, 0, Math.PI * 2);
      ctx.stroke();

      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(125, 211, 252, 0.35)";
      ctx.beginPath();
      ctx.arc(cx, cy, 35, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.fillStyle = "#6ee7b7";
      ctx.font = "700 13px 'JetBrains Mono', Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("IT·32", cx, cy - 7);
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "600 10px 'JetBrains Mono', Consolas, monospace";
      ctx.fillText("VERIFIED", cx, cy + 10);
      ctx.restore();
      ctx.textAlign = "left";
      ctx.textBaseline = "alphabetic";

      // Нижняя разделительная линия и ссылка
      ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(40, H - 62);
      ctx.lineTo(W - 40, H - 62);
      ctx.stroke();

      ctx.fillStyle = "#94a3b8";
      ctx.font = "500 12px 'JetBrains Mono', Consolas, monospace";
      ctx.fillText(fitText(ctx, passData.profile_url, W - 80), 40, H - 36);
    }

    function openPassportModal() {
      if (passStatus) passStatus.textContent = "";
      if (typeof passDialog.showModal === "function") passDialog.showModal();
      else passDialog.setAttribute("open", "open");

      var fontsReady =
        document.fonts && document.fonts.ready
          ? document.fonts.ready
          : Promise.resolve();

      fontsReady.then(function () {
        if (passData && passData.avatar_url) {
          var img = new Image();
          img.onload = function () { drawPassport(img); };
          img.onerror = function () { drawPassport(null); };
          img.src = passData.avatar_url;
        } else {
          drawPassport(null);
        }
      });
    }

    passBtn.addEventListener("click", openPassportModal);
    if (passClose) {
      passClose.addEventListener("click", function () {
        if (typeof passDialog.close === "function") passDialog.close();
        else passDialog.removeAttribute("open");
      });
    }
    passDialog.addEventListener("click", function (e) {
      if (e.target === passDialog && typeof passDialog.close === "function") {
        passDialog.close();
      }
    });

    if (passDownload) {
      passDownload.addEventListener("click", function () {
        if (!passData) return;
        var a = document.createElement("a");
        a.download = "it-bryansk-pass-" + passData.username + ".png";
        a.href = passCanvas.toDataURL("image/png");
        a.click();
        if (passStatus) passStatus.textContent = "PNG сохранён.";
      });
    }

    if (passCopy && passData) {
      passCopy.addEventListener("click", function () {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(passData.profile_url).then(function () {
            if (passStatus) passStatus.textContent = "Ссылка скопирована!";
          });
        } else if (passStatus) {
          passStatus.textContent = passData.profile_url;
        }
      });
    }
  }
})();
