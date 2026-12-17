(function () {
  var reducedQuery =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  function isReduced() {
    return !!(reducedQuery && reducedQuery.matches);
  }

  /* ---------- 1. Переключение радара миссии ---------- */
  var radar = document.getElementById("about-radar");
  var radarBtn = document.getElementById("about-radar-toggle");
  var radarPaused = isReduced();

  function syncRadar() {
    if (!radar || !radarBtn) return;
    radar.classList.toggle("is-paused", radarPaused);
    if (window.IT32UiIcon) {
      window.IT32UiIcon.setContent(radarBtn, radarPaused ? "play" : "pause", "Радар");
    } else {
      radarBtn.textContent = "Радар";
    }
  }

  if (radar && radarBtn) {
    syncRadar();
    radarBtn.addEventListener("click", function () {
      radarPaused = !radarPaused;
      syncRadar();
    });
  }

  /* ---------- 2. Терминал миссии с эффектом печати ---------- */
  var termLog = document.getElementById("about-term-log");
  var termTabs = document.querySelectorAll("[data-term-key]");
  var TERM_LINES = {
    mission:
      "> INIT IT-BRYANSK // 53.2435°N 34.3634°E\n> Цель: портфолио, команды и события для школьников.\n> Статус: модерация + безопасный профиль (152-ФЗ).",
    tools:
      "> MODULES LOADED: [PORTFOLIO, TEAM_RADAR, KANBAN, DEVLOG]\n> Навыки: интерактивный 3D-граф + радар компетенций.\n> Поиск: полнотекстовый FTS5 индекс с подсветкой.",
    safety:
      "> PRIVACY SHIELD: ACTIVE (152-ФЗ)\n> Фильтры: автоблокировка телефонов, email и ссылок в чатах.\n> Данные: экспорт в JSON и удаление аккаунта в 1 клик.",
    crew:
      "> CREW CHANNEL: BRYANSK-ORBIT // ONLINE\n> В деле: школьники, тимлиды, дизайнеры и наставники.\n> Сектор: динозавры-космонавты патрулируют боковые поля.",
  };

  var typingTimer = 0;
  function writeTerminalText(text) {
    if (!termLog) return;
    if (typingTimer) {
      clearInterval(typingTimer);
      typingTimer = 0;
    }
    if (isReduced()) {
      termLog.textContent = text;
      return;
    }
    termLog.textContent = "";
    var idx = 0;
    typingTimer = setInterval(function () {
      idx += 3;
      termLog.textContent = text.slice(0, idx);
      if (idx >= text.length) {
        clearInterval(typingTimer);
        typingTimer = 0;
      }
    }, 16);
  }

  termTabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      var key = tab.getAttribute("data-term-key");
      termTabs.forEach(function (btn) {
        var on = btn === tab;
        btn.classList.toggle("is-on", on);
        btn.setAttribute("aria-selected", on ? "true" : "false");
      });
      if (TERM_LINES[key]) {
        writeTerminalText(TERM_LINES[key]);
      }
    });
  });

  /* ---------- 3. Сигнал маяка и запуск космо-динозавра ---------- */
  var pingBtn = document.getElementById("about-ping-btn");
  var dinoBtn = document.getElementById("about-dino-btn");
  var pingOut = document.getElementById("about-ping-readout");
  var pingCount = 0;
  var PING_MESSAGES = [
    "SIGNAL OK // Пинг до Брянск-32: 0.4 мс · Все системы портала в норме",
    "TELEMETRY // На орбите замечен динозавр Rex-32 в герметичном скафандре",
    "ORBIT LOCK // Канбан-доски и чаты команд синхронизированы",
    "ATLAS SYNC // Школы Брянской области готовы к новым хакатонам",
  ];

  if (pingBtn && pingOut) {
    pingBtn.addEventListener("click", function () {
      pingOut.textContent = PING_MESSAGES[pingCount % PING_MESSAGES.length];
      pingCount += 1;
      pingBtn.classList.remove("is-pulsing");
      void pingBtn.offsetWidth;
      pingBtn.classList.add("is-pulsing");
    });
  }

  if (dinoBtn) {
    dinoBtn.addEventListener("click", function () {
      window.dispatchEvent(new CustomEvent("it32:spawn-dino"));
      if (pingOut) {
        var wide = (document.documentElement.clientWidth || window.innerWidth) >= 1380;
        pingOut.textContent = wide
          ? "DINO LAUNCH // Космо-динозаврик отправлен в боковой орбитальный коридор!"
          : "DINO READY // На широких экранах (>= 1380px) космо-динозавры летают по боковым полям!";
      }
    });
  }

  /* ---------- 4. Счётчики статистики ---------- */
  var statNums = document.querySelectorAll(".about-stat-num[data-count-to]");
  function animateCounter(el) {
    if (el.dataset.counted === "1") return;
    el.dataset.counted = "1";
    var target = parseInt(el.getAttribute("data-count-to") || "0", 10);
    if (!target || isReduced()) {
      el.textContent = String(target);
      return;
    }
    var start = performance.now();
    var dur = 750;
    function tick(now) {
      var p = Math.min(1, (now - start) / dur);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = String(Math.round(target * eased));
      if (p < 1) requestAnimationFrame(tick);
      else el.textContent = String(target);
    }
    requestAnimationFrame(tick);
  }

  /* ---------- 5. Плавное появление блоков при прокрутке ---------- */
  var revealEls = document.querySelectorAll("[data-about-reveal]");
  if (revealEls.length && "IntersectionObserver" in window && !isReduced()) {
    revealEls.forEach(function (el) {
      el.classList.add("about-reveal-init");
    });
    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            var num = entry.target.querySelector(".about-stat-num[data-count-to]");
            if (num) animateCounter(num);
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    revealEls.forEach(function (el) {
      io.observe(el);
    });
  } else {
    statNums.forEach(animateCounter);
  }

  /* ---------- 6. 3D-наклон карточек арсенала ---------- */
  var tiltCards = document.querySelectorAll("[data-tilt-card]");
  tiltCards.forEach(function (card) {
    card.addEventListener(
      "pointermove",
      function (e) {
        if (isReduced()) return;
        var rect = card.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        var nx = (e.clientX - rect.left) / rect.width;
        var ny = (e.clientY - rect.top) / rect.height;
        card.style.setProperty("--ab-rx", ((0.5 - ny) * 7).toFixed(2) + "deg");
        card.style.setProperty("--ab-ry", ((nx - 0.5) * 8).toFixed(2) + "deg");
        card.style.setProperty("--ab-gx", (nx * 100).toFixed(1) + "%");
        card.style.setProperty("--ab-gy", (ny * 100).toFixed(1) + "%");
        card.classList.add("is-tilting");
      },
      { passive: true }
    );

    card.addEventListener("pointerleave", function () {
      card.classList.remove("is-tilting");
    });
  });

  /* ---------- 7. Траектория 4 орбит ---------- */
  var flowBtns = document.querySelectorAll("[data-flow-step]");
  var flowBar = document.getElementById("about-flow-bar");
  var flowBadge = document.getElementById("about-flow-badge");
  var flowTitle = document.getElementById("about-flow-title");
  var flowDesc = document.getElementById("about-flow-desc");

  var FLOW_STEPS = [
    {
      badge: "STAGE 01 // СТАРТ",
      title: "Создай профиль и отметь свои навыки",
      desc: "Выбери языки и инструменты в профиле — система сразу построит персональный радар компетенций и сгенерирует голографический Кибер-Пропуск IT-32.",
    },
    {
      badge: "STAGE 02 // ЭКИПАЖ",
      title: "Найди напарников в звёздной системе команд",
      desc: "Открой доску объявлений, включи умное сопоставление по своим навыкам и отправь отклик — роли в команде распределяются прямо внутри проекта.",
    },
    {
      badge: "STAGE 03 // СБОРКА",
      title: "Управляй задачами на канбане и общайся в чате",
      desc: "После одобрения модератором проект получает закрытый командный чат, канбан-доску задач и быструю публикацию отчётов в devlog.",
    },
    {
      badge: "STAGE 04 // ЗАЩИТА",
      title: "Получи отзыв наставника и выходи на хакатон",
      desc: "Собирай реакции участников, прикрепляй наставника для экспертной оценки и связывай проект с региональными конкурсами из афиши.",
    },
  ];

  function selectFlowStep(idx) {
    var safeIdx = Math.max(0, Math.min(FLOW_STEPS.length - 1, idx));
    flowBtns.forEach(function (btn, i) {
      var on = i === safeIdx;
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (flowBar) {
      flowBar.style.width = ((safeIdx + 1) / FLOW_STEPS.length) * 100 + "%";
    }
    var item = FLOW_STEPS[safeIdx];
    if (flowBadge) flowBadge.textContent = item.badge;
    if (flowTitle) flowTitle.textContent = item.title;
    if (flowDesc) flowDesc.textContent = item.desc;
  }

  if (flowBtns.length) {
    selectFlowStep(0);
    flowBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        selectFlowStep(parseInt(btn.getAttribute("data-flow-step") || "0", 10));
      });
      btn.addEventListener("keydown", function (e) {
        var cur = parseInt(btn.getAttribute("data-flow-step") || "0", 10);
        if (e.key === "ArrowRight") {
          e.preventDefault();
          var next = (cur + 1) % FLOW_STEPS.length;
          selectFlowStep(next);
          flowBtns[next].focus();
        } else if (e.key === "ArrowLeft") {
          e.preventDefault();
          var prev = (cur - 1 + FLOW_STEPS.length) % FLOW_STEPS.length;
          selectFlowStep(prev);
          flowBtns[prev].focus();
        }
      });
    });
  }
})();
