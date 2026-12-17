(function () {
  var dataEl = document.getElementById("skill-graph-data");
  var root = document.getElementById("skill-tree-demo");
  if (!dataEl || !root) return;

  var graphData;
  try {
    graphData = JSON.parse(dataEl.textContent);
  } catch (e) {
    return;
  }

  var skills = graphData.skills || [];
  var categories = graphData.categories || [];
  if (!skills.length) return;

  var svg = document.getElementById("skill-graph-svg");
  var catsBar = document.getElementById("skill-graph-cats");
  var searchInput = document.getElementById("skill-graph-search");
  var expandBtn = document.getElementById("skill-graph-expand");
  var inspector = document.getElementById("skill-inspector");
  var fallbackList = document.getElementById("skill-fallback-list");
  if (!svg || !catsBar || !inspector) return;

  if (fallbackList) fallbackList.hidden = true;

  var activeCat = "all";
  var searchTerm = "";
  var isExpanded = false;
  var activeSkill =
    skills.find(function (s) {
      return s.projects.length > 0 && s.users.length > 0;
    }) ||
    skills.find(function (s) {
      return s.projects.length > 0 || s.users.length > 0;
    }) ||
    skills[0];

  var SVG_NS = "http://www.w3.org/2000/svg";
  function svgEl(tag, attrs, text) {
    var el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        el.setAttribute(k, String(attrs[k]));
      });
    }
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function truncate(str, max) {
    if (!str) return "";
    return str.length > max ? str.slice(0, max - 1) + "…" : str;
  }

  function filteredSkills() {
    var q = searchTerm.trim().toLowerCase();
    return skills.filter(function (s) {
      var catOk = activeCat === "all" || s.category === activeCat;
      var qOk = !q || s.name.toLowerCase().indexOf(q) !== -1;
      return catOk && qOk;
    });
  }

  function renderCategories() {
    catsBar.innerHTML = "";
    var allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "sg-cat-pill" + (activeCat === "all" ? " is-active" : "");
    allBtn.textContent = "Все (" + skills.length + ")";
    allBtn.addEventListener("click", function () {
      activeCat = "all";
      ensureActiveSkillVisible();
      renderAll();
    });
    catsBar.appendChild(allBtn);

    categories.forEach(function (cat) {
      var count = skills.filter(function (s) {
        return s.category === cat.id;
      }).length;
      if (!count) return;
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sg-cat-pill" + (activeCat === cat.id ? " is-active" : "");
      btn.textContent = cat.label + " (" + count + ")";
      btn.addEventListener("click", function () {
        activeCat = cat.id;
        ensureActiveSkillVisible();
        renderAll();
      });
      catsBar.appendChild(btn);
    });
  }

  function ensureActiveSkillVisible() {
    var list = filteredSkills();
    if (!list.length) return;
    if (
      !activeSkill ||
      !list.some(function (s) {
        return s.id === activeSkill.id;
      })
    ) {
      activeSkill =
        list.find(function (s) {
          return s.projects.length > 0 || s.users.length > 0;
        }) || list[0];
    }
  }

  function renderSvg() {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var list = filteredSkills();
    if (!list.length) {
      svg.setAttribute("viewBox", "0 0 760 220");
      svg.appendChild(
        svgEl("text", { x: 380, y: 115, "text-anchor": "middle", class: "sg-empty-txt" }, "Навыки по запросу не найдены")
      );
      return;
    }

    // В компактном виде ограничиваем до 10 навыков, в развёрнутом показываем все
    var visibleSkills = isExpanded ? list.slice() : list.slice(0, 10);
    if (
      activeSkill &&
      !visibleSkills.some(function (s) {
        return s.id === activeSkill.id;
      })
    ) {
      visibleSkills[visibleSkills.length - 1] = activeSkill;
    }

    var linkedProjects = activeSkill
      ? isExpanded
        ? activeSkill.projects
        : activeSkill.projects.slice(0, 5)
      : [];
    var linkedUsers = activeSkill
      ? isExpanded
        ? activeSkill.users
        : activeSkill.users.slice(0, 6)
      : [];

    var rightCount = linkedProjects.length + linkedUsers.length;
    var rowCount = Math.max(visibleSkills.length, rightCount, 5);
    var extraFooter = !isExpanded && list.length > visibleSkills.length ? 30 : 0;
    var height = Math.max(360, rowCount * 46 + 44 + extraFooter);
    var width = 760;
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);

    // Заголовки колонок внутри SVG
    svg.appendChild(svgEl("text", { x: 24, y: 24, class: "sg-col-title" }, "НАВЫКИ (" + list.length + ")"));
    svg.appendChild(svgEl("text", { x: 430, y: 24, class: "sg-col-title" }, "ПРОЕКТЫ И УЧАСТНИКИ"));

    var skillX = 24;
    var skillW = 240;
    var skillH = 34;
    var startY = 42;
    var stepY = Math.min(44, (height - 56) / Math.max(1, visibleSkills.length));

    var activeCenter = { x: skillX + skillW, y: height / 2 };
    var skillPositions = [];

    visibleSkills.forEach(function (skill, idx) {
      var y = startY + idx * stepY;
      var isSel = activeSkill && skill.id === activeSkill.id;
      if (isSel) {
        activeCenter = { x: skillX + skillW, y: y + skillH / 2 };
      }
      skillPositions.push({ skill: skill, x: skillX, y: y, isSel: isSel });
    });

    // Правые узлы: проекты + участники/наставники
    var rightItems = [];
    linkedProjects.forEach(function (p) {
      rightItems.push({ kind: "project", data: p });
    });
    linkedUsers.forEach(function (u) {
      rightItems.push({ kind: "user", data: u });
    });

    var rightX = 430;
    var rightW = 306;
    var rightH = 36;
    var rightStep = rightItems.length ? Math.min(54, (height - 56) / rightItems.length) : 44;
    var rightStartY = Math.max(42, (height - rightItems.length * rightStep) / 2);

    // 1) Сначала рисуем связи от выбранного навыка
    rightItems.forEach(function (item, idx) {
      var ry = rightStartY + idx * rightStep + rightH / 2;
      var mx = (activeCenter.x + rightX) / 2;
      var d =
        "M " +
        activeCenter.x +
        " " +
        activeCenter.y +
        " C " +
        mx +
        " " +
        activeCenter.y +
        ", " +
        mx +
        " " +
        ry +
        ", " +
        rightX +
        " " +
        ry;
      var edgeClass =
        "sg-edge " +
        (item.kind === "project"
          ? "is-project"
          : item.data.is_mentor
          ? "is-mentor"
          : "is-user");
      svg.appendChild(svgEl("path", { d: d, class: edgeClass }));
    });

    // 2) Узлы навыков слева
    skillPositions.forEach(function (pos) {
      var g = svgEl("g", {
        class: "sg-node sg-skill-node" + (pos.isSel ? " is-active" : ""),
        tabindex: "0",
        role: "button",
        "aria-pressed": pos.isSel ? "true" : "false",
        "aria-label": "Навык " + pos.skill.name,
      });

      g.appendChild(
        svgEl("rect", {
          x: pos.x,
          y: pos.y,
          width: skillW,
          height: skillH,
          class: "sg-rect",
        })
      );
      g.appendChild(
        svgEl(
          "text",
          { x: pos.x + 12, y: pos.y + 22, class: "sg-label" },
          truncate(pos.skill.name, 22)
        )
      );

      var totalLinks = pos.skill.projects.length + pos.skill.users.length;
      if (totalLinks > 0) {
        g.appendChild(
          svgEl("rect", {
            x: pos.x + skillW - 36,
            y: pos.y + 7,
            width: 26,
            height: 20,
            class: "sg-pill-bg",
          })
        );
        g.appendChild(
          svgEl(
            "text",
            { x: pos.x + skillW - 23, y: pos.y + 21, "text-anchor": "middle", class: "sg-pill-txt" },
            String(totalLinks)
          )
        );
      }

      function selectThis() {
        activeSkill = pos.skill;
        renderSvg();
        renderInspector();
      }
      g.addEventListener("click", selectThis);
      g.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          selectThis();
        }
      });

      svg.appendChild(g);
    });

    // 3) Правые узлы: проекты, участники, наставники
    if (!rightItems.length) {
      svg.appendChild(
        svgEl("rect", { x: rightX, y: height / 2 - 28, width: rightW, height: 56, class: "sg-empty-box" })
      );
      svg.appendChild(
        svgEl(
          "text",
          { x: rightX + rightW / 2, y: height / 2 + 5, "text-anchor": "middle", class: "sg-empty-txt" },
          "Связи появятся после добавления проектов"
        )
      );
      return;
    }

    rightItems.forEach(function (item, idx) {
      var y = rightStartY + idx * rightStep;
      var link = svgEl("a", {
        href: item.data.url,
        class: "sg-node sg-target-node is-" + (item.kind === "project" ? "project" : item.data.is_mentor ? "mentor" : "user"),
      });

      link.appendChild(
        svgEl("rect", {
          x: rightX,
          y: y,
          width: rightW,
          height: rightH,
          class: "sg-rect",
        })
      );

      var badgeText =
        item.kind === "project"
          ? "ПРОЕКТ"
          : item.data.is_mentor
          ? "НАСТАВНИК"
          : "УЧАСТНИК";
      var labelText =
        item.kind === "project"
          ? truncate(item.data.title, 25)
          : truncate(item.data.username + " · " + item.data.level_label, 27);

      link.appendChild(
        svgEl("text", { x: rightX + 12, y: y + 14, class: "sg-sub" }, badgeText)
      );
      link.appendChild(
        svgEl("text", { x: rightX + 12, y: y + 29, class: "sg-label" }, labelText)
      );
      svg.appendChild(link);
    });

    if (!isExpanded && list.length > visibleSkills.length) {
      var moreTxt = svgEl(
        "text",
        { x: skillX + 6, y: height - 14, class: "sg-col-title", style: "cursor:pointer;" },
        "+ ещё " + (list.length - visibleSkills.length) + " навыков (нажмите «Развернуть»)"
      );
      moreTxt.addEventListener("click", function () {
        if (expandBtn) expandBtn.click();
      });
      svg.appendChild(moreTxt);
    }
  }

  function renderInspector() {
    inspector.innerHTML = "";
    if (!activeSkill) return;

    var head = document.createElement("div");
    head.className = "sg-ins-head";
    var kicker = document.createElement("span");
    kicker.className = "mono-kicker";
    kicker.textContent = activeSkill.category_label;
    var title = document.createElement("h3");
    title.textContent = activeSkill.name;
    head.appendChild(kicker);
    head.appendChild(title);
    inspector.appendChild(head);

    var projWrap = document.createElement("div");
    projWrap.className = "sg-ins-block";
    var projTitle = document.createElement("p");
    projTitle.className = "mono-kicker";
    projTitle.textContent = "ПРОЕКТЫ (" + activeSkill.projects.length + ")";
    projWrap.appendChild(projTitle);

    if (activeSkill.projects.length) {
      activeSkill.projects.forEach(function (p) {
        var card = document.createElement("a");
        card.href = p.url;
        card.className = "sg-ins-link";
        var nameSpan = document.createElement("span");
        nameSpan.textContent = p.title;
        var stSpan = document.createElement("span");
        stSpan.className = "badge stage-" + p.stage;
        stSpan.textContent = p.stage_label;
        card.appendChild(nameSpan);
        card.appendChild(stSpan);
        projWrap.appendChild(card);
      });
    } else {
      var noProj = document.createElement("p");
      noProj.className = "meta";
      noProj.textContent = "Проектов с этим навыком пока нет — можно сделать первый!";
      projWrap.appendChild(noProj);
    }
    inspector.appendChild(projWrap);

    var userWrap = document.createElement("div");
    userWrap.className = "sg-ins-block";
    var userTitle = document.createElement("p");
    userTitle.className = "mono-kicker";
    userTitle.textContent = "УЧАСТНИКИ И НАСТАВНИКИ (" + activeSkill.users.length + ")";
    userWrap.appendChild(userTitle);

    if (activeSkill.users.length) {
      var listDiv = document.createElement("div");
      listDiv.className = "sg-ins-users";
      activeSkill.users.forEach(function (u) {
        var uLink = document.createElement("a");
        uLink.href = u.url;
        uLink.className = "sg-ins-user-chip" + (u.is_mentor ? " is-mentor" : "");
        uLink.textContent = u.username + " (" + u.level_label + ")";
        if (u.is_mentor) {
          var mSpan = document.createElement("span");
          mSpan.className = "badge badge-pending";
          mSpan.textContent = "Наставник";
          uLink.appendChild(document.createTextNode(" "));
          uLink.appendChild(mSpan);
        }
        listDiv.appendChild(uLink);
      });
      userWrap.appendChild(listDiv);
    } else {
      var noUsers = document.createElement("p");
      noUsers.className = "meta";
      noUsers.textContent = "Пока никто не отметил этот навык в профиле.";
      userWrap.appendChild(noUsers);
    }
    inspector.appendChild(userWrap);
  }

  function renderAll() {
    renderCategories();
    renderSvg();
    renderInspector();
  }

  if (searchInput) {
    searchInput.addEventListener("input", function () {
      searchTerm = searchInput.value;
      ensureActiveSkillVisible();
      renderSvg();
      renderInspector();
    });
  }

  function setExpanded(next) {
    isExpanded = !!next;
    root.classList.toggle("is-expanded", isExpanded);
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
    renderSvg();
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

  renderAll();
})();
