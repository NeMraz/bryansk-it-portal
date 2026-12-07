(function () {
  var KEYWORDS = new Set([
    "def", "class", "return", "if", "elif", "else", "for", "while", "import", "from", "as",
    "try", "except", "finally", "with", "pass", "break", "continue", "True", "False", "None",
    "and", "or", "not", "in", "is", "async", "await", "lambda", "yield",
    "function", "const", "let", "var", "true", "false", "null", "undefined", "new", "switch", "case",
    "int", "void", "bool", "float", "double", "char", "struct", "include", "public", "private"
  ]);

  var TOKEN_RE = /(#[^\n]*|\/\/[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;

  function highlightCodeElement(codeEl) {
    if (!codeEl || codeEl.dataset.highlighted) return;
    codeEl.dataset.highlighted = "1";
    var raw = codeEl.textContent || "";
    var frag = document.createDocumentFragment();
    var last = 0;
    var match;
    TOKEN_RE.lastIndex = 0;

    while ((match = TOKEN_RE.exec(raw)) !== null) {
      if (match.index > last) {
        frag.appendChild(document.createTextNode(raw.slice(last, match.index)));
      }
      var tok = match[0];
      var cls = null;
      if (tok.charAt(0) === "#" || tok.slice(0, 2) === "//") {
        cls = "tok-com";
      } else if (tok.charAt(0) === '"' || tok.charAt(0) === "'") {
        cls = "tok-str";
      } else if (/^\d/.test(tok)) {
        cls = "tok-num";
      } else if (KEYWORDS.has(tok)) {
        cls = "tok-kw";
      }

      if (cls) {
        var span = document.createElement("span");
        span.className = cls;
        span.textContent = tok;
        frag.appendChild(span);
      } else {
        frag.appendChild(document.createTextNode(tok));
      }
      last = match.index + tok.length;
    }
    if (last < raw.length) {
      frag.appendChild(document.createTextNode(raw.slice(last)));
    }
    codeEl.textContent = "";
    codeEl.appendChild(frag);
  }

  function highlightAll(root) {
    (root || document).querySelectorAll(".md-code code").forEach(highlightCodeElement);
  }

  function escapeHtml(s) {
    return s
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderInlineSafe(text) {
    var stash = [];
    var escaped = escapeHtml(text);
    escaped = escaped.replace(/`([^`\n]+)`/g, function (_, code) {
      var idx = stash.length;
      stash.push("<code>" + code + "</code>");
      return "\u0000MD" + idx + "\u0000";
    });
    escaped = escaped.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (_, label, rawUrl) {
      var decoded = rawUrl.replace(/&amp;/g, "&");
      if (!/^https?:\/\/[^\s"'<>]+$/i.test(decoded)) {
        return label + " (" + rawUrl + ")";
      }
      var idx = stash.length;
      stash.push(
        '<a href="' + escapeHtml(decoded) + '" target="_blank" rel="nofollow noopener noreferrer">' + label + "</a>"
      );
      return "\u0000MD" + idx + "\u0000";
    });
    escaped = escaped.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    escaped = escaped.replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
    for (var i = 0; i < stash.length; i++) {
      escaped = escaped.replace("\u0000MD" + i + "\u0000", stash[i]);
    }
    return escaped;
  }

  function renderPreviewSafe(raw) {
    if (!raw || !raw.trim()) {
      return '<p class="meta">Пока пусто. Введите текст во вкладке «Редактор».</p>';
    }
    var lines = raw.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    var out = [];
    var i = 0;

    while (i < lines.length) {
      var s = lines[i].trim();
      if (!s) { i++; continue; }

      var fence = s.match(/^```([a-zA-Z0-9_+-]{0,24})\s*$/);
      if (fence) {
        var lang = escapeHtml(fence[1].toLowerCase());
        var code = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith("```")) {
          code.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        out.push(
          '<pre class="md-code"' +
            (lang ? ' data-lang="' + lang + '"' : "") +
            "><code>" +
            escapeHtml(code.join("\n")) +
            "</code></pre>"
        );
        continue;
      }

      var hd = s.match(/^(#{1,4})\s+(.+)$/);
      if (hd) {
        var tag = hd[1].length <= 2 ? "h3" : "h4";
        out.push("<" + tag + ">" + renderInlineSafe(hd[2].trim()) + "</" + tag + ">");
        i++;
        continue;
      }

      if (/^>\s?/.test(s)) {
        var q = [];
        while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
          q.push(renderInlineSafe(lines[i].trim().replace(/^>\s?/, "")));
          i++;
        }
        out.push("<blockquote>" + q.join("<br>") + "</blockquote>");
        continue;
      }

      if (/^[-*]\s+/.test(s)) {
        var ul = [];
        while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
          ul.push("<li>" + renderInlineSafe(lines[i].trim().replace(/^[-*]\s+/, "")) + "</li>");
          i++;
        }
        out.push("<ul>" + ul.join("") + "</ul>");
        continue;
      }

      if (/^\d+\.\s+/.test(s)) {
        var ol = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          ol.push("<li>" + renderInlineSafe(lines[i].trim().replace(/^\d+\.\s+/, "")) + "</li>");
          i++;
        }
        out.push("<ol>" + ol.join("") + "</ol>");
        continue;
      }

      var para = [];
      while (i < lines.length) {
        var cs = lines[i].trim();
        if (!cs || /^```/.test(cs) || /^#{1,4}\s+/.test(cs) || /^[-*]\s+/.test(cs) || /^\d+\.\s+/.test(cs) || /^>\s?/.test(cs)) {
          break;
        }
        para.push(renderInlineSafe(lines[i]));
        i++;
      }
      out.push("<p>" + para.join("<br>") + "</p>");
    }

    return '<div class="md-body">' + out.join("") + "</div>";
  }

  document.querySelectorAll(".md-editor").forEach(function (editor) {
    var editPane = editor.querySelector('[data-md-pane="edit"]');
    var previewPane = editor.querySelector('[data-md-pane="preview"]');
    var textarea = editPane ? editPane.querySelector("textarea") : null;
    var tabs = editor.querySelectorAll("[data-md-mode]");
    if (!editPane || !previewPane || !textarea) return;

    tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        var mode = tab.getAttribute("data-md-mode");
        tabs.forEach(function (t) { t.classList.toggle("is-active", t === tab); });
        if (mode === "preview") {
          previewPane.innerHTML = renderPreviewSafe(textarea.value);
          highlightAll(previewPane);
          editPane.hidden = true;
          previewPane.hidden = false;
        } else {
          previewPane.hidden = true;
          editPane.hidden = false;
        }
      });
    });
  });

  highlightAll(document);
})();
