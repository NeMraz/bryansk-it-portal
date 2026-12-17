(function () {
  var shell = document.querySelector(".chat-shell");
  var stream = document.getElementById("chat-stream");
  var form = document.getElementById("chat-form");
  var textarea = document.getElementById("chat-text");
  var errorBox = document.getElementById("chat-composer-error");
  var sendBtn = document.getElementById("chat-send-btn");
  if (!shell || !stream) return;

  var sidebar = shell.querySelector(".chat-sidebar");
  var drawerBtn = document.getElementById("chat-drawer-toggle");
  var pinnedStrip = document.getElementById("chat-pinned-strip");
  var pinnedTitle = document.getElementById("chat-pinned-title");
  var pinnedPreview = document.getElementById("chat-pinned-preview");
  var pinnedList = document.getElementById("chat-pinned-list");
  if (sidebar && drawerBtn) {
    drawerBtn.addEventListener("click", function () {
      var open = sidebar.classList.toggle("is-drawer-open");
      drawerBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  function syncMobileChatHeight() {
    if (window.innerWidth > 820) {
      shell.style.removeProperty("--chat-mobile-top");
      return;
    }
    var top = Math.max(0, Math.round(shell.getBoundingClientRect().top));
    shell.style.setProperty("--chat-mobile-top", top + "px");
  }
  syncMobileChatHeight();
  window.addEventListener("resize", syncMobileChatHeight, { passive: true });

  var pollUrl = shell.getAttribute("data-chat-poll-url");
  var latestId = parseInt(shell.getAttribute("data-latest-id") || "0", 10) || 0;
  var csrfInput = form ? form.querySelector('input[name="csrfmiddlewaretoken"]') : null;
  var csrfToken = csrfInput ? csrfInput.value : "";

  function scrollToBottom() {
    stream.scrollTop = stream.scrollHeight;
  }

  function isNearBottom() {
    return stream.scrollHeight - stream.scrollTop - stream.clientHeight < 110;
  }

  if (!location.search) {
    scrollToBottom();
  }

  function showError(msg) {
    if (!errorBox) return;
    if (!msg) {
      errorBox.hidden = true;
      errorBox.textContent = "";
      return;
    }
    errorBox.textContent = msg;
    errorBox.hidden = false;
  }

  function autoSizeTextarea() {
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = Math.min(textarea.scrollHeight, 140) + "px";
  }

  function appendMultilineText(container, text) {
    var lines = (text || "").split("\n");
    for (var i = 0; i < lines.length; i++) {
      if (i > 0) container.appendChild(document.createElement("br"));
      container.appendChild(document.createTextNode(lines[i]));
    }
  }

  function markRowDeleted(row) {
    if (!row || row.classList.contains("is-deleted")) return;
    row.classList.add("is-deleted");
    row.classList.remove("is-pinned");
    var body = row.querySelector(".chat-bubble-text");
    if (body) {
      body.className = "chat-deleted-text";
      body.textContent = "Сообщение удалено.";
    }
    var actions = row.querySelector(".chat-bubble-actions");
    if (actions) actions.remove();
    var pinTag = row.querySelector(".chat-pin-tag");
    if (pinTag) pinTag.remove();
  }

  function setRowPinned(row, isPinned) {
    if (!row || row.classList.contains("is-deleted")) return;
    row.classList.toggle("is-pinned", isPinned);
    var head = row.querySelector(".chat-bubble-head");
    var pinTag = row.querySelector(".chat-pin-tag");
    if (isPinned && head && !pinTag) {
      pinTag = document.createElement("span");
      pinTag.className = "chat-pin-tag";
      pinTag.title = "Закреплено";
      if (window.IT32UiIcon) {
        pinTag.appendChild(window.IT32UiIcon.create("pin"));
      } else {
        pinTag.textContent = "Закреплено";
      }
      head.appendChild(pinTag);
    } else if (!isPinned && pinTag) {
      pinTag.remove();
    }
    row.querySelectorAll('form[action*="/pin/"] button').forEach(function (btn) {
      btn.textContent = isPinned ? "Открепить" : "Закрепить";
    });
  }

  function renderPinnedStrip(pinnedItems) {
    if (!pinnedStrip || !pinnedList || !Array.isArray(pinnedItems)) return;
    if (!pinnedItems.length) {
      pinnedStrip.hidden = true;
      pinnedStrip.removeAttribute("open");
      if (pinnedTitle) {
        if (window.IT32UiIcon) {
          window.IT32UiIcon.setContent(pinnedTitle, "pin", "ЗАКРЕПЛЕНО (0)");
        } else {
          pinnedTitle.textContent = "ЗАКРЕПЛЕНО (0)";
        }
      }
      if (pinnedPreview) pinnedPreview.textContent = "";
      pinnedList.innerHTML = "";
      return;
    }
    pinnedStrip.hidden = false;
    if (pinnedTitle) {
      var pinnedLabel = "ЗАКРЕПЛЕНО (" + pinnedItems.length + ")";
      if (window.IT32UiIcon) {
        window.IT32UiIcon.setContent(pinnedTitle, "pin", pinnedLabel);
      } else {
        pinnedTitle.textContent = pinnedLabel;
      }
    }
    if (pinnedPreview) {
      var first = pinnedItems[0];
      var previewText = (first.text || "").replace(/\s+/g, " ").trim();
      if (previewText.length > 70) previewText = previewText.slice(0, 69) + "…";
      pinnedPreview.textContent = first.author + ": " + previewText;
    }
    pinnedList.innerHTML = "";
    pinnedItems.forEach(function (item) {
      var wrap = document.createElement("div");
      wrap.className = "chat-pinned-item";
      wrap.setAttribute("data-pinned-id", String(item.id));

      var link = document.createElement("a");
      link.href = "#m" + item.id;
      var authorBold = document.createElement("b");
      authorBold.textContent = item.author;
      link.appendChild(authorBold);
      wrap.appendChild(link);

      wrap.appendChild(document.createTextNode(" "));
      var timeSpan = document.createElement("span");
      timeSpan.className = "meta";
      timeSpan.textContent = "· " + item.time;
      wrap.appendChild(timeSpan);

      var bodyP = document.createElement("p");
      appendMultilineText(bodyP, item.text);
      wrap.appendChild(bodyP);

      pinnedList.appendChild(wrap);
    });
  }

  function attachRowActions(container) {
    container.querySelectorAll("form.inline-form").forEach(function (actForm) {
      if (actForm.dataset.ajaxBound) return;
      actForm.dataset.ajaxBound = "1";
      actForm.addEventListener("submit", function (event) {
        if (!window.fetch) return;
        if (actForm.action.indexOf("/delete/") !== -1 && !actForm.dataset.skipConfirm) {
          // Убираем inline onsubmit, подтверждаем один раз здесь
          if (!window.confirm("Удалить сообщение?")) {
            event.preventDefault();
            return;
          }
        }
        event.preventDefault();
        fetch(actForm.action, {
          method: "POST",
          headers: { "X-Requested-With": "XMLHttpRequest" },
          body: new FormData(actForm),
          credentials: "same-origin",
        })
          .then(function (r) { return r.json(); })
          .then(function (data) {
            if (!data) return;
            var row = actForm.closest(".chat-bubble-row");
            if (data.ok) {
              showError("");
              if (data.deleted_id) markRowDeleted(row);
              if (typeof data.is_pinned === "boolean") setRowPinned(row, data.is_pinned);
              if (Array.isArray(data.pinned)) renderPinnedStrip(data.pinned);
            } else if (data.error) {
              showError(data.error);
            }
          })
          .catch(function () {});
      });
      if (actForm.hasAttribute("onsubmit")) {
        actForm.removeAttribute("onsubmit");
      }
    });
  }

  function makeActionForm(actionUrl, label, danger) {
    var f = document.createElement("form");
    f.method = "post";
    f.action = actionUrl;
    f.className = "inline-form";
    var token = document.createElement("input");
    token.type = "hidden";
    token.name = "csrfmiddlewaretoken";
    token.value = csrfToken;
    f.appendChild(token);

    var btn = document.createElement("button");
    btn.type = "submit";
    btn.className = "chat-act-btn" + (danger ? " is-danger" : "");
    btn.textContent = label;
    f.appendChild(btn);
    return f;
  }

  function ensureDateDivider(dateLabel) {
    var dividers = stream.querySelectorAll(".chat-date-divider");
    var last = dividers.length ? dividers[dividers.length - 1] : null;
    if (last && last.getAttribute("data-date") === dateLabel) return;
    var div = document.createElement("div");
    div.className = "chat-date-divider";
    div.setAttribute("data-date", dateLabel);
    var span = document.createElement("span");
    span.textContent = dateLabel;
    div.appendChild(span);
    var bottom = document.getElementById("bottom");
    stream.insertBefore(div, bottom);
  }

  function renderMessage(m) {
    if (stream.querySelector('[data-msg-id="' + m.id + '"]')) return;
    var empty = document.getElementById("chat-empty-state");
    if (empty) empty.remove();

    ensureDateDivider(m.date_label);

    var row = document.createElement("div");
    row.id = "m" + m.id;
    row.setAttribute("data-msg-id", String(m.id));
    row.className =
      "chat-bubble-row " +
      (m.is_own ? "is-own" : "is-other") +
      (m.deleted ? " is-deleted" : "") +
      (m.is_pinned ? " is-pinned" : "");

    if (!m.is_own) {
      var avatar = document.createElement("a");
      avatar.href = m.author_url;
      avatar.className = "chat-msg-avatar";
      avatar.title = m.author;
      avatar.textContent = m.author_initial;
      row.appendChild(avatar);
    }

    var bubble = document.createElement("div");
    bubble.className = "chat-bubble";

    var head = document.createElement("div");
    head.className = "chat-bubble-head";
    var authorLink = document.createElement("a");
    authorLink.href = m.author_url;
    authorLink.className = "chat-author-name";
    authorLink.textContent = m.author;
    head.appendChild(authorLink);

    if (m.is_author) {
      var roleAuthor = document.createElement("span");
      roleAuthor.className = "chat-role-pill";
      roleAuthor.textContent = "Автор";
      head.appendChild(roleAuthor);
    }
    if (m.is_mentor) {
      var roleMentor = document.createElement("span");
      roleMentor.className = "chat-role-pill is-mentor";
      roleMentor.textContent = "Наставник";
      head.appendChild(roleMentor);
    }
    if (m.is_pinned && !m.deleted) {
      var pinTag = document.createElement("span");
      pinTag.className = "chat-pin-tag";
      pinTag.title = "Закреплено";
      if (window.IT32UiIcon) {
        pinTag.appendChild(window.IT32UiIcon.create("pin"));
      } else {
        pinTag.textContent = "Закреплено";
      }
      head.appendChild(pinTag);
    }
    bubble.appendChild(head);

    var bodyP = document.createElement("p");
    if (m.deleted) {
      bodyP.className = "chat-deleted-text";
      bodyP.textContent = "Сообщение удалено.";
    } else {
      bodyP.className = "chat-bubble-text";
      appendMultilineText(bodyP, m.text);
    }
    bubble.appendChild(bodyP);

    var foot = document.createElement("div");
    foot.className = "chat-bubble-foot";
    var timeSpan = document.createElement("span");
    timeSpan.className = "chat-time";
    timeSpan.textContent = m.time;
    foot.appendChild(timeSpan);

    if (!m.deleted) {
      var actions = document.createElement("div");
      actions.className = "chat-bubble-actions";
      if (m.can_pin) {
        actions.appendChild(
          makeActionForm(m.pin_url, m.is_pinned ? "Открепить" : "Закрепить", false)
        );
      }
      if (m.can_delete) {
        actions.appendChild(
          makeActionForm(m.delete_url, "Удалить", true)
        );
      }
      if (!m.is_own) {
        var reportLink = document.createElement("a");
        reportLink.href = m.report_url;
        reportLink.className = "chat-act-btn";
        reportLink.textContent = "Пожаловаться";
        actions.appendChild(reportLink);
      }
      foot.appendChild(actions);
    }

    bubble.appendChild(foot);
    row.appendChild(bubble);

    var bottom = document.getElementById("bottom");
    stream.insertBefore(row, bottom);
    attachRowActions(row);
  }

  attachRowActions(stream);

  if (textarea && form) {
    textarea.addEventListener("input", autoSizeTextarea);

    textarea.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        if (event.isComposing || event.keyCode === 229) return;
        if (textarea.value.trim()) {
          form.requestSubmit();
        }
      }
    });

    form.addEventListener("submit", function (event) {
      if (!window.fetch) return;
      event.preventDefault();
      var text = textarea.value.trim();
      if (!text) {
        showError("Напишите сообщение перед отправкой.");
        return;
      }

      showError("");
      if (sendBtn) sendBtn.disabled = true;

      var body = new FormData(form);
      fetch(form.action, {
        method: "POST",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        body: body,
        credentials: "same-origin",
      })
        .then(function (resp) {
          return resp.json().then(function (data) {
            return { status: resp.status, data: data };
          });
        })
        .then(function (res) {
          if (res.data && res.data.ok && res.data.message) {
            renderMessage(res.data.message);
            latestId = Math.max(latestId, res.data.message.id);
            textarea.value = "";
            autoSizeTextarea();
            scrollToBottom();
          } else {
            showError((res.data && res.data.error) || "Не удалось отправить сообщение.");
          }
        })
        .catch(function () {
          showError("Ошибка соединения. Попробуйте ещё раз.");
        })
        .finally(function () {
          if (sendBtn) sendBtn.disabled = false;
          textarea.focus();
        });
    });
  }

  if (pollUrl && !location.search) {
    setInterval(function () {
      if (document.hidden) return;
      fetch(pollUrl + "?after=" + latestId, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      })
        .then(function (resp) {
          if (!resp.ok) return null;
          return resp.json();
        })
        .then(function (data) {
          if (!data) return;
          if (data.deleted_ids && data.deleted_ids.length) {
            data.deleted_ids.forEach(function (did) {
              markRowDeleted(stream.querySelector('[data-msg-id="' + did + '"]'));
            });
          }
          if (Array.isArray(data.pinned_ids)) {
            var pinSet = {};
            data.pinned_ids.forEach(function (pid) { pinSet[pid] = true; });
            stream.querySelectorAll(".chat-bubble-row[data-msg-id]").forEach(function (row) {
              var id = parseInt(row.getAttribute("data-msg-id"), 10);
              setRowPinned(row, !!pinSet[id]);
            });
          }
          if (Array.isArray(data.pinned)) {
            renderPinnedStrip(data.pinned);
          }
          if (!data.messages || !data.messages.length) return;
          var stickBottom = isNearBottom();
          data.messages.forEach(renderMessage);
          latestId = Math.max(latestId, data.latest_id || 0);
          if (stickBottom) scrollToBottom();
        })
        .catch(function () {});
    }, 5000);
  }
})();
