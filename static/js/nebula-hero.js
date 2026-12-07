(function () {
  var canvas = document.getElementById("nebula-canvas");
  if (!canvas) return;

  var hero = canvas.closest(".cosmic-hero");
  var toggleBtn = document.getElementById("nebula-toggle");
  var reducedQuery = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  var userPaused = !!(reducedQuery && reducedQuery.matches);
  var isVisible = true;
  var rafId = 0;
  var startTime = performance.now();
  var pauseOffset = 0;
  var pausedAt = 0;

  var pointer = { x: 0, y: 0, sx: 0, sy: 0 };

  function mulberry32(seed) {
    var t = seed >>> 0;
    return function () {
      t = (t + 0x6d2b79f5) >>> 0;
      var r = Math.imul(t ^ (t >>> 15), 1 | t);
      r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }

  function lerpColor(a, b, t) {
    return [
      a[0] + (b[0] - a[0]) * t,
      a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t,
    ];
  }

  var PALETTE = {
    core: [1.0, 0.88, 0.56],
    white: [0.93, 0.98, 1.0],
    mint: [0.15, 0.92, 0.60],
    teal: [0.30, 0.96, 0.80],
    cyan: [0.30, 0.76, 1.0],
    blue: [0.38, 0.50, 1.0],
    violet: [0.64, 0.42, 1.0],
    coral: [1.0, 0.44, 0.36],
  };

  function buildParticles(countNebula, countStars) {
    var rand = mulberry32(6543);
    var particles = [];

    // Концентрические оболочки и струи туманности (в стиле NGC 6543)
    for (var i = 0; i < countNebula; i++) {
      var u = rand();
      var shell = i % 5;
      var angle = rand() * Math.PI * 2;
      var tilt = 0.62 + 0.14 * Math.sin(shell * 1.4);
      var baseR = 0.16 + shell * 0.165 + (rand() - 0.5) * 0.085;
      var pinch = 1 + 0.22 * Math.cos(angle * 2.0 + shell * 0.7);
      var r = baseR * pinch;

      var x = Math.cos(angle) * r;
      var y = Math.sin(angle) * r * tilt;
      var z = Math.sin(angle * 3.0 + shell) * 0.25 + (rand() - 0.5) * 0.15;

      // Разворот эллипсов на ~24 градуса
      var rot = -0.42 + shell * 0.12;
      var rx = x * Math.cos(rot) - y * Math.sin(rot);
      var ry = x * Math.sin(rot) + y * Math.cos(rot);

      var color;
      if (r < 0.22) {
        color = lerpColor(PALETTE.core, PALETTE.white, rand() * 0.5);
      } else if (shell <= 1) {
        color = lerpColor(PALETTE.mint, PALETTE.teal, u);
      } else if (shell === 2) {
        color = lerpColor(PALETTE.cyan, PALETTE.blue, u);
      } else if (shell === 3) {
        color = lerpColor(PALETTE.blue, PALETTE.violet, u);
      } else {
        color = rand() < 0.28
          ? lerpColor(PALETTE.coral, PALETTE.core, rand() * 0.4)
          : lerpColor(PALETTE.mint, PALETTE.cyan, u);
      }

      particles.push({
        x: rx,
        y: ry,
        z: z,
        r: color[0],
        g: color[1],
        b: color[2],
        size: 1.6 + rand() * 3.8,
        alpha: 0.28 + rand() * 0.58,
        phase: rand() * Math.PI * 2,
        speed: 0.15 + rand() * 0.35,
        kind: 1.0,
      });
    }

    // Дальние звёзды фона
    for (var s = 0; s < countStars; s++) {
      var sx = (rand() - 0.5) * 2.4;
      var sy = (rand() - 0.5) * 2.0;
      var sc = rand() < 0.25 ? PALETTE.cyan : rand() < 0.5 ? PALETTE.mint : PALETTE.white;
      particles.push({
        x: sx,
        y: sy,
        z: -0.6 - rand() * 0.8,
        r: sc[0],
        g: sc[1],
        b: sc[2],
        size: 1.0 + rand() * 2.1,
        alpha: 0.25 + rand() * 0.65,
        phase: rand() * Math.PI * 2,
        speed: 0.4 + rand() * 1.1,
        kind: 0.0,
      });
    }

    return particles;
  }

  function createWebGLRenderer() {
    var gl = canvas.getContext("webgl", {
      alpha: true,
      antialias: false,
      powerPreference: "low-power",
    });
    if (!gl) return null;

    var vertSrc = [
      "attribute vec3 aPos;",
      "attribute vec3 aColor;",
      "attribute vec4 aMeta;",
      "uniform float uTime;",
      "uniform vec2 uPointer;",
      "uniform vec2 uAspect;",
      "uniform float uDpr;",
      "varying vec3 vColor;",
      "varying float vAlpha;",
      "void main() {",
      "  float isNebula = aMeta.w;",
      "  float angle = uTime * 0.045 * isNebula;",
      "  float ca = cos(angle);",
      "  float sa = sin(angle);",
      "  vec2 p = aPos.xy;",
      "  if (isNebula > 0.5) {",
      "    p = vec2(p.x * ca - p.y * sa, p.x * sa + p.y * ca);",
      "    float dist = length(p);",
      "    float wave = exp(-pow((dist - mod(uTime * 0.16, 1.35)) * 7.5, 2.0));",
      "    p *= 1.0 + wave * 0.035;",
      "  }",
      "  vec2 offset = uPointer * (isNebula > 0.5 ? 0.055 : 0.02);",
      "  vec2 finalPos = (p + offset);",
      "  finalPos.x *= uAspect.x;",
      "  finalPos.y *= uAspect.y;",
      "  gl_Position = vec4(finalPos, 0.0, 1.0);",
      "  float twinkle = 0.72 + 0.28 * sin(uTime * aMeta.z + aMeta.y);",
      "  gl_PointSize = aMeta.x * uDpr * (isNebula > 0.5 ? (0.95 + 0.2 * twinkle) : twinkle);",
      "  vColor = aColor;",
      "  vAlpha = aPos.z < -0.5 ? (0.35 + 0.45 * twinkle) : (0.52 + 0.35 * twinkle);",
      "}",
    ].join("\n");

    var fragSrc = [
      "precision mediump float;",
      "varying vec3 vColor;",
      "varying float vAlpha;",
      "void main() {",
      "  vec2 c = gl_PointCoord - vec2(0.5);",
      "  float d = length(c);",
      "  if (d > 0.5) discard;",
      "  float soft = smoothstep(0.5, 0.04, d);",
      "  gl_FragColor = vec4(vColor, soft * soft * vAlpha);",
      "}",
    ].join("\n");

    function compile(type, src) {
      var shader = gl.createShader(type);
      gl.shaderSource(shader, src);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        gl.deleteShader(shader);
        return null;
      }
      return shader;
    }

    var vs = compile(gl.VERTEX_SHADER, vertSrc);
    var fs = compile(gl.FRAGMENT_SHADER, fragSrc);
    if (!vs || !fs) return null;

    var program = gl.createProgram();
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;

    var particles = buildParticles(1900, 320);
    var count = particles.length;
    var posArr = new Float32Array(count * 3);
    var colArr = new Float32Array(count * 3);
    var metaArr = new Float32Array(count * 4);

    for (var i = 0; i < count; i++) {
      var pt = particles[i];
      posArr[i * 3] = pt.x;
      posArr[i * 3 + 1] = pt.y;
      posArr[i * 3 + 2] = pt.z;
      colArr[i * 3] = pt.r;
      colArr[i * 3 + 1] = pt.g;
      colArr[i * 3 + 2] = pt.b;
      metaArr[i * 4] = pt.size;
      metaArr[i * 4 + 1] = pt.phase;
      metaArr[i * 4 + 2] = pt.speed;
      metaArr[i * 4 + 3] = pt.kind;
    }

    function makeBuf(data) {
      var buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      return buf;
    }

    var posBuf = makeBuf(posArr);
    var colBuf = makeBuf(colArr);
    var metaBuf = makeBuf(metaArr);

    gl.useProgram(program);
    var aPos = gl.getAttribLocation(program, "aPos");
    var aColor = gl.getAttribLocation(program, "aColor");
    var aMeta = gl.getAttribLocation(program, "aMeta");
    var uTime = gl.getUniformLocation(program, "uTime");
    var uPointer = gl.getUniformLocation(program, "uPointer");
    var uAspect = gl.getUniformLocation(program, "uAspect");
    var uDpr = gl.getUniformLocation(program, "uDpr");

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE);

    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = 0;
    var h = 0;

    function resize() {
      var cw = canvas.clientWidth || 1;
      var ch = canvas.clientHeight || 1;
      if (cw === w && ch === h) return;
      w = cw;
      h = ch;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      gl.viewport(0, 0, canvas.width, canvas.height);
    }

    function render(tSec) {
      resize();
      gl.clearColor(0.008, 0.012, 0.024, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      var aspect = w / Math.max(1, h);
      var sx = aspect >= 1 ? 0.92 / Math.min(aspect, 1.65) : 0.95;
      var sy = aspect >= 1 ? 0.95 : 0.85 * aspect;

      gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, colBuf);
      gl.enableVertexAttribArray(aColor);
      gl.vertexAttribPointer(aColor, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, metaBuf);
      gl.enableVertexAttribArray(aMeta);
      gl.vertexAttribPointer(aMeta, 4, gl.FLOAT, false, 0, 0);

      gl.uniform1f(uTime, tSec);
      gl.uniform2f(uPointer, pointer.sx, -pointer.sy);
      gl.uniform2f(uAspect, sx, sy);
      gl.uniform1f(uDpr, dpr);

      gl.drawArrays(gl.POINTS, 0, count);
    }

    return { render: render };
  }

  function create2DRenderer() {
    var ctx = canvas.getContext("2d");
    if (!ctx) return null;
    var particles = buildParticles(460, 140);
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = 0;
    var h = 0;

    function resize() {
      var cw = canvas.clientWidth || 1;
      var ch = canvas.clientHeight || 1;
      if (cw === w && ch === h) return;
      w = cw;
      h = ch;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function render(tSec) {
      resize();
      ctx.fillStyle = "#020306";
      ctx.fillRect(0, 0, w, h);

      var cx = w * (0.58 + pointer.sx * 0.03);
      var cy = h * (0.5 + pointer.sy * 0.03);
      var scale = Math.min(w, h) * 0.45;
      var rot = tSec * 0.045;
      var cr = Math.cos(rot);
      var sr = Math.sin(rot);

      ctx.globalCompositeOperation = "lighter";
      for (var i = 0; i < particles.length; i++) {
        var pt = particles[i];
        var px = pt.x;
        var py = pt.y;
        if (pt.kind > 0.5) {
          px = pt.x * cr - pt.y * sr;
          py = pt.x * sr + pt.y * cr;
        }
        var x = cx + px * scale;
        var y = cy + py * scale;
        var twinkle = 0.7 + 0.3 * Math.sin(tSec * pt.speed + pt.phase);
        ctx.fillStyle =
          "rgba(" +
          Math.round(pt.r * 255) + "," +
          Math.round(pt.g * 255) + "," +
          Math.round(pt.b * 255) + "," +
          (pt.alpha * twinkle).toFixed(3) +
          ")";
        ctx.beginPath();
        ctx.arc(x, y, pt.size * 0.65, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
    }

    return { render: render };
  }

  var renderer = createWebGLRenderer() || create2DRenderer();
  if (!renderer) return;

  function updateToggleLabel() {
    if (!toggleBtn) return;
    toggleBtn.textContent = userPaused ? "▶ Анимация фона" : "⏸ Пауза фона";
  }

  function step(now) {
    if (!isVisible || userPaused) {
      rafId = 0;
      return;
    }
    pointer.sx += 0.045 * (pointer.x - pointer.sx);
    pointer.sy += 0.045 * (pointer.y - pointer.sy);
    var elapsed = (now - startTime - pauseOffset) * 0.001;
    renderer.render(elapsed);
    rafId = requestAnimationFrame(step);
  }

  function startLoop() {
    if (userPaused || !isVisible || rafId) return;
    if (pausedAt) {
      pauseOffset += performance.now() - pausedAt;
      pausedAt = 0;
    }
    rafId = requestAnimationFrame(step);
  }

  function stopLoop() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    if (!pausedAt) {
      pausedAt = performance.now();
    }
  }

  // Первый статичный кадр отрисовываем сразу (и для reduced-motion)
  renderer.render(2.4);
  updateToggleLabel();

  if (!userPaused) {
    startLoop();
  }

  if (hero) {
    hero.addEventListener("pointermove", function (e) {
      var rect = hero.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      pointer.x = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      pointer.y = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    }, { passive: true });
  }

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      userPaused = !userPaused;
      updateToggleLabel();
      if (userPaused) {
        stopLoop();
      } else {
        startLoop();
      }
    });
  }

  if ("IntersectionObserver" in window && hero) {
    var io = new IntersectionObserver(function (entries) {
      isVisible = entries[0] && entries[0].isIntersecting;
      if (isVisible && !userPaused) {
        startLoop();
      } else if (!isVisible) {
        stopLoop();
      }
    }, { threshold: 0.05 });
    io.observe(hero);
  }

  window.addEventListener("resize", function () {
    if (userPaused) renderer.render(2.4);
  });
})();
