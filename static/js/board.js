(function () {
  var board = document.getElementById("kanban-board");
  if (!board) return;

  var progressFill = document.getElementById("board-progress-fill");
  var progressText = document.getElementById("board-progress-text");
  var draggedCard = null;

  function getCsrf(card) {
    var inp = card.querySelector('input[name="csrfmiddlewaretoken"]');
    return inp ? inp.value : "";
  }

  function syncCounters(counts, total, percent) {
    if (counts) {
      Object.keys(counts).forEach(function (colKey) {
        var el = board.querySelector('[data-col-count="' + colKey + '"]');
        if (el) el.textContent = String(counts[colKey]);
      });
    }
    if (progressFill && percent !== undefined) {
      progressFill.style.width = percent + "%";
    }
    if (progressText && counts && total !== undefined) {
      progressText.textContent =
        (counts.done || 0) + " из " + total + " (" + (percent || 0) + "%)";
    }
  }

  function moveCardViaFetch(card, targetCol) {
    var url = card.getAttribute("data-move-url");
    if (!url) return;
    var body = new URLSearchParams();
    body.set("column", targetCol);

    fetch(url, {
      method: "POST",
      headers: {
        "X-Requested-With": "XMLHttpRequest",
        "X-CSRFToken": getCsrf(card),
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: body.toString(),
    })
      .then(function (resp) {
        return resp.ok ? resp.json() : null;
      })
      .then(function (data) {
        if (!data || !data.ok) return;
        // Перезагрузим страницу, чтобы обновить кнопки «В девлог» и переходы колонки cleanly
        syncCounters(data.counts, data.total, data.percent);
        window.location.reload();
      })
      .catch(function () {});
  }

  board.querySelectorAll(".board-card").forEach(function (card) {
    card.addEventListener("dragstart", function (e) {
      draggedCard = card;
      card.classList.add("is-dragging");
      if (e.dataTransfer) {
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", card.getAttribute("data-task-id") || "");
      }
    });

    card.addEventListener("dragend", function () {
      card.classList.remove("is-dragging");
      draggedCard = null;
      board.querySelectorAll(".board-col.is-drop-over").forEach(function (c) {
        c.classList.remove("is-drop-over");
      });
    });
  });

  board.querySelectorAll(".board-col").forEach(function (colEl) {
    var targetCol = colEl.getAttribute("data-col");
    colEl.addEventListener("dragover", function (e) {
      if (!draggedCard) return;
      e.preventDefault();
      colEl.classList.add("is-drop-over");
    });
    colEl.addEventListener("dragleave", function (e) {
      if (!colEl.contains(e.relatedTarget)) {
        colEl.classList.remove("is-drop-over");
      }
    });
    colEl.addEventListener("drop", function (e) {
      e.preventDefault();
      colEl.classList.remove("is-drop-over");
      if (!draggedCard) return;
      var currentCol = draggedCard.closest(".board-col");
      if (currentCol && currentCol.getAttribute("data-col") === targetCol) return;
      moveCardViaFetch(draggedCard, targetCol);
    });
  });
})();
