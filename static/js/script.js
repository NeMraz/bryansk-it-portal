(function () {
  function createSvgIcon(iconName) {
    var NS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ui-ico");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS(NS, "use");
    use.setAttribute("href", "#ico-" + iconName);
    svg.appendChild(use);
    return svg;
  }

  function setUiIconContent(el, iconName, text) {
    if (!el) return;
    var nodes = [createSvgIcon(iconName)];
    if (text) {
      var span = document.createElement("span");
      span.textContent = text;
      nodes.push(span);
    }
    el.replaceChildren.apply(el, nodes);
  }

  window.IT32UiIcon = {
    create: createSvgIcon,
    setContent: setUiIconContent,
  };

  /* ---------- Тема оформления ---------- */
  var html = document.documentElement;
  var themeButtons = document.querySelectorAll(".theme-toggle");
  var compactThemeButtons = document.querySelectorAll("[data-theme-toggle-compact]");

  function applyTheme(theme) {
    html.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("theme", theme);
    } catch (e) {}
    var isDark = theme === "dark";
    var label = isDark ? "Переключить на светлую тему" : "Переключить на тёмную тему";
    var themeIcon = isDark ? "sun" : "moon";
    themeButtons.forEach(function (btn) {
      btn.setAttribute("aria-pressed", isDark ? "true" : "false");
      setUiIconContent(btn, themeIcon, "Тема");
      btn.setAttribute("aria-label", label);
    });
    compactThemeButtons.forEach(function (btn) {
      btn.setAttribute("aria-pressed", isDark ? "true" : "false");
      setUiIconContent(btn, themeIcon, "");
      btn.setAttribute("aria-label", label);
      btn.setAttribute("title", label);
    });
  }

  if (themeButtons.length || compactThemeButtons.length) {
    var stored = null;
    try {
      stored = localStorage.getItem("theme");
    } catch (e) {}
    var prefersDark = window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(stored || (prefersDark ? "dark" : "light"));

    function onThemeToggleClick() {
      applyTheme(html.getAttribute("data-theme") === "dark" ? "light" : "dark");
    }

    themeButtons.forEach(function (btn) {
      btn.addEventListener("click", onThemeToggleClick);
    });
    compactThemeButtons.forEach(function (btn) {
      btn.addEventListener("click", onThemeToggleClick);
    });

    window.addEventListener("storage", function (event) {
      if (event.key === "theme" && (event.newValue === "light" || event.newValue === "dark")) {
        applyTheme(event.newValue);
      }
    });
  }

  /* ---------- Переключатель космического перехода между вкладками ---------- */
  var WARP_STORAGE_KEY = "it32:cosmic_warp";
  var warpToggles = document.querySelectorAll("[data-warp-toggle]");
  var warpCompactToggles = document.querySelectorAll("[data-warp-toggle-compact]");
  var reducedMotionQuery = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");

  function getWarpEnabled() {
    if (reducedMotionQuery && reducedMotionQuery.matches) return false;
    try {
      return localStorage.getItem(WARP_STORAGE_KEY) !== "off";
    } catch (e) {
      return html.getAttribute("data-warp") !== "off";
    }
  }

  function applyWarpState(enabled, persist) {
    var on = !!enabled && !(reducedMotionQuery && reducedMotionQuery.matches);
    html.setAttribute("data-warp", on ? "on" : "off");
    if (persist) {
      try {
        localStorage.setItem(WARP_STORAGE_KEY, on ? "on" : "off");
      } catch (e) {}
    }
    if (!on) {
      try { sessionStorage.removeItem("it32:warp_jump"); } catch (e) {}
    }
    var tip = on
      ? "Космический переход: Вкл (нажмите, чтобы отключить)"
      : "Космический переход: Выкл (нажмите, чтобы включить)";

    var warpIcon = on ? "warp-on" : "warp-off";
    warpToggles.forEach(function (btn) {
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.classList.toggle("is-off", !on);
      btn.setAttribute("title", tip);
      btn.setAttribute("aria-label", tip);
      if (btn.classList.contains("mbn-link")) {
        setUiIconContent(btn, warpIcon, on ? "Космический переход: Вкл" : "Космический переход: Выкл");
      } else {
        setUiIconContent(btn, warpIcon, "Варп");
      }
    });

    warpCompactToggles.forEach(function (btn) {
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.classList.toggle("is-off", !on);
      setUiIconContent(btn, warpIcon, "");
      btn.setAttribute("title", tip);
      btn.setAttribute("aria-label", tip);
    });
  }

  if (warpToggles.length || warpCompactToggles.length) {
    applyWarpState(getWarpEnabled(), false);

    function onWarpToggleClick() {
      applyWarpState(html.getAttribute("data-warp") === "off", true);
    }

    warpToggles.forEach(function (btn) {
      btn.addEventListener("click", onWarpToggleClick);
    });
    warpCompactToggles.forEach(function (btn) {
      btn.addEventListener("click", onWarpToggleClick);
    });

    window.addEventListener("storage", function (event) {
      if (event.key === WARP_STORAGE_KEY) {
        applyWarpState(event.newValue !== "off", false);
      }
    });
  }

  /* ---------- Прокрутка на лендинге (переключение тёмной космической шапки) ---------- */
  if (html.classList.contains("landing-boot")) {
    var heroEl = document.querySelector(".cosmic-hero");
    var syncNavbarSurface = function () {
      var threshold = heroEl ? Math.max(80, heroEl.offsetHeight - 80) : 220;
      html.classList.toggle("landing-scrolled", window.scrollY > threshold);
    };
    syncNavbarSurface();
    window.addEventListener("scroll", syncNavbarSurface, { passive: true });
    window.addEventListener("resize", syncNavbarSurface, { passive: true });
  }

  /* ---------- Выпадающее меню кабинета ---------- */
  var cabinetGroup = document.getElementById("cabinet-group");
  var cabinetTrigger = document.getElementById("cabinet-trigger");
  var cabinetMenu = document.getElementById("cabinet-menu");
  if (cabinetGroup && cabinetTrigger && cabinetMenu) {
    var menuItems = Array.prototype.slice.call(
      cabinetMenu.querySelectorAll('[role="menuitem"]')
    );

    function setCabinetOpen(open) {
      cabinetGroup.classList.toggle("open", open);
      cabinetTrigger.setAttribute("aria-expanded", open ? "true" : "false");
    }

    cabinetTrigger.addEventListener("click", function (e) {
      e.stopPropagation();
      setCabinetOpen(!cabinetGroup.classList.contains("open"));
    });

    cabinetTrigger.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          setCabinetOpen(true);
          if (menuItems.length) menuItems[0].focus();
        }
      }
    });

    cabinetMenu.addEventListener("keydown", function (e) {
      if (!menuItems.length) return;
      var idx = menuItems.indexOf(document.activeElement);
      if (e.key === "ArrowDown") {
        e.preventDefault();
        menuItems[(idx + 1 + menuItems.length) % menuItems.length].focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        menuItems[(idx - 1 + menuItems.length) % menuItems.length].focus();
      } else if (e.key === "Home") {
        e.preventDefault();
        menuItems[0].focus();
      } else if (e.key === "End") {
        e.preventDefault();
        menuItems[menuItems.length - 1].focus();
      } else if (e.key === "Escape") {
        setCabinetOpen(false);
        cabinetTrigger.focus();
      }
    });

    document.addEventListener("click", function (e) {
      if (!cabinetGroup.contains(e.target)) {
        setCabinetOpen(false);
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && cabinetGroup.classList.contains("open")) {
        setCabinetOpen(false);
        cabinetTrigger.focus();
      }
    });
  }

  /* ---------- Мобильная нижняя навигация и радиальный оверлей ---------- */
  var mbnBurger = document.getElementById("mbn-burger");
  var mbnOverlay = document.getElementById("mbn-overlay");
  var mbnBar = document.querySelector(".mobile-bottom-nav");
  if (mbnBurger && mbnOverlay && mbnBar) {
    var savedScrollY = 0;

    function setMbnOpen(open) {
      if (open) {
        savedScrollY = window.scrollY || window.pageYOffset || 0;
        document.body.style.top = -savedScrollY + "px";
        mbnOverlay.hidden = false;
        // Двойной rAF чтобы сработал CSS transition
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            mbnOverlay.classList.add("active");
          });
        });
      } else {
        mbnOverlay.classList.remove("active");
        setTimeout(function () {
          if (!mbnOverlay.classList.contains("active")) {
            mbnOverlay.hidden = true;
          }
        }, 420);
      }
      mbnBurger.classList.toggle("active", open);
      mbnBar.classList.toggle("menu-open", open);
      document.documentElement.classList.toggle("mbn-open", open);
      document.body.classList.toggle("mbn-open", open);
      if (!open) {
        document.body.style.top = "";
        window.scrollTo({ top: savedScrollY, behavior: "instant" });
      }
      mbnBurger.setAttribute("aria-expanded", open ? "true" : "false");
    }

    mbnBurger.addEventListener("click", function () {
      setMbnOpen(!mbnBurger.classList.contains("active"));
    });

    mbnOverlay.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        setMbnOpen(false);
      });
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && mbnBurger.classList.contains("active")) {
        setMbnOpen(false);
      }
    });
  }

  /* ---------- Интерактивный стенд «Как работает платформа» (ProcessDemo) ---------- */
  var processDemo = document.getElementById("process-demo");
  if (processDemo) {
    var stepButtons = processDemo.querySelectorAll("[data-step-idx]");
    var panels = processDemo.querySelectorAll("[data-step-panel]");
    var demoToggle = document.getElementById("process-demo-toggle");
    var scoreEl = document.getElementById("process-demo-score");
    var meterFill = document.getElementById("process-demo-fill");
    var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var activeIdx = 0;
    var autoPlay = !reducedMotion;
    var timerId = 0;

    var scores = ["25%", "50%", "75%", "100%"];

    function showStep(idx) {
      activeIdx = idx;
      stepButtons.forEach(function (btn, i) {
        var isCurrent = i === idx;
        btn.classList.toggle("step-on", isCurrent);
        btn.classList.toggle("step-done", i < idx);
        btn.setAttribute("aria-selected", isCurrent ? "true" : "false");
      });
      panels.forEach(function (panel, i) {
        panel.hidden = i !== idx;
      });
      if (scoreEl) scoreEl.textContent = scores[idx] || "100%";
      if (meterFill) meterFill.style.width = scores[idx] || "100%";
    }

    function stopAuto() {
      if (timerId) {
        clearInterval(timerId);
        timerId = 0;
      }
    }

    function startAuto() {
      stopAuto();
      if (!autoPlay) return;
      timerId = setInterval(function () {
        showStep((activeIdx + 1) % stepButtons.length);
      }, 4500);
    }

    function updateDemoToggle() {
      if (!demoToggle) return;
      setUiIconContent(demoToggle, autoPlay ? "pause" : "play", autoPlay ? "Пауза" : "Автопоказ");
    }

    stepButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var idx = parseInt(btn.getAttribute("data-step-idx"), 10) || 0;
        showStep(idx);
        if (autoPlay) startAuto();
      });
    });

    if (demoToggle) {
      demoToggle.addEventListener("click", function () {
        autoPlay = !autoPlay;
        updateDemoToggle();
        if (autoPlay) startAuto();
        else stopAuto();
      });
    }

    showStep(0);
    updateDemoToggle();
    startAuto();
  }

  /* ---------- Интерактивное дерево навыков и направлений ---------- */
  var skillTree = document.getElementById("skill-tree-demo");
  if (skillTree) {
    var catButtons = skillTree.querySelectorAll("[data-skill-cat]");
    var catPanels = skillTree.querySelectorAll("[data-skill-panel]");
    catButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-skill-cat");
        catButtons.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle("is-active", on);
          b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        catPanels.forEach(function (p) {
          p.hidden = p.getAttribute("data-skill-panel") !== target;
        });
      });
    });
  }

  /* ---------- CSP-совместимые подтверждения действий (без inline-обработчиков) ---------- */
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || typeof form.getAttribute !== "function") return;
    var msg = form.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) {
      event.preventDefault();
    }
  });

  document.addEventListener("click", function (event) {
    var btn = event.target && event.target.closest ? event.target.closest("button[data-confirm], input[data-confirm]") : null;
    if (!btn) return;
    var msg = btn.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) {
      event.preventDefault();
    }
  });
})();
