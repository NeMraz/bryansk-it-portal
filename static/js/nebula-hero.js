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

  function createGravityPlanetarium() {
    var gCanvas = document.getElementById("gravity-grid-canvas");
    if (!gCanvas) return null;
    var gCtx = gCanvas.getContext("2d");
    if (!gCtx) return null;

    var coordEl = document.getElementById("hero-cursor-coords");
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var gw = 0;
    var gh = 0;

    // Правильная геодезическая 3D-сфера (подразделённый икосаэдр, 42 вершины, 120 равных рёбер)
    var icoPhi = (1 + Math.sqrt(5)) / 2;
    var baseRaw = [
      [-1, icoPhi, 0], [1, icoPhi, 0], [-1, -icoPhi, 0], [1, -icoPhi, 0],
      [0, -1, icoPhi], [0, 1, icoPhi], [0, -1, -icoPhi], [0, 1, -icoPhi],
      [icoPhi, 0, -1], [icoPhi, 0, 1], [-icoPhi, 0, -1], [-icoPhi, 0, 1],
    ];
    var sphereNodes = [];
    var midCache = {};
    var edgeSet = {};
    var sphereEdges = [];
    var colors = ["#27ea9a", "#38bdf8", "#fbbf24", "#a78bfa"];

    function normVec(v) {
      var len = Math.hypot(v[0], v[1], v[2]) || 1;
      return [v[0] / len, v[1] / len, v[2] / len];
    }

    function addNode(v, isPrimary) {
      var n = normVec(v);
      var idx = sphereNodes.length;
      sphereNodes.push({
        x: n[0],
        y: n[1],
        z: n[2],
        color: isPrimary ? "#27ea9a" : colors[idx % colors.length],
        size: isPrimary ? 3.1 : 2.1,
      });
      return idx;
    }

    for (var bi = 0; bi < baseRaw.length; bi++) {
      addNode(baseRaw[bi], true);
    }

    function midpointIdx(a, b) {
      var key = a < b ? a + "_" + b : b + "_" + a;
      if (midCache[key] !== undefined) return midCache[key];
      var va = sphereNodes[a];
      var vb = sphereNodes[b];
      var idx = addNode([(va.x + vb.x) * 0.5, (va.y + vb.y) * 0.5, (va.z + vb.z) * 0.5], false);
      midCache[key] = idx;
      return idx;
    }

    function addEdge(a, b) {
      var key = a < b ? a + "_" + b : b + "_" + a;
      if (edgeSet[key]) return;
      edgeSet[key] = true;
      sphereEdges.push([a, b]);
    }

    var icoFaces = [
      [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
      [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
      [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
      [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1],
    ];

    for (var fi = 0; fi < icoFaces.length; fi++) {
      var f = icoFaces[fi];
      var a = f[0], b = f[1], c = f[2];
      var ab = midpointIdx(a, b);
      var bc = midpointIdx(b, c);
      var ca = midpointIdx(c, a);
      addEdge(a, ab); addEdge(ab, ca); addEdge(ca, a);
      addEdge(b, bc); addEdge(bc, ab); addEdge(ab, b);
      addEdge(c, ca); addEdge(ca, bc); addEdge(bc, c);
      addEdge(ab, bc); addEdge(bc, ca); addEdge(ca, ab);
    }

    // Внутренний кристалл-ядро (правильный икосаэдр масштаба 0.36)
    var coreEdges = [
      [0, 11], [0, 5], [0, 1], [0, 7], [0, 10],
      [1, 5], [5, 11], [11, 10], [10, 7], [7, 1],
      [3, 9], [3, 4], [3, 2], [3, 6], [3, 8],
      [4, 9], [2, 4], [6, 2], [8, 6], [9, 8],
      [4, 5], [5, 9], [11, 4], [2, 11], [10, 2],
      [6, 10], [7, 6], [8, 7], [1, 8], [9, 1],
    ];

    function resizeGrid() {
      var cw = gCanvas.clientWidth || 1;
      var ch = gCanvas.clientHeight || 1;
      if (cw === gw && ch === gh) return;
      gw = cw;
      gh = ch;
      gCanvas.width = Math.round(gw * dpr);
      gCanvas.height = Math.round(gh * dpr);
      gCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function warpPoint(x, y, gx, gy, radius, pull) {
      var dx = gx - x;
      var dy = gy - y;
      var d2 = dx * dx + dy * dy;
      var r2 = radius * radius;
      if (d2 >= r2 || d2 < 1) return [x, y, 0];
      var d = Math.sqrt(d2);
      var f = Math.pow(1 - d / radius, 2);
      return [x + (dx / d) * pull * f, y + (dy / d) * pull * f, f];
    }

    function project3D(nx, ny, nz, ry, rx) {
      var cy = Math.cos(ry);
      var sy = Math.sin(ry);
      var x1 = nx * cy - nz * sy;
      var z1 = nx * sy + nz * cy;

      var cx = Math.cos(rx);
      var sx = Math.sin(rx);
      var y2 = ny * cx - z1 * sx;
      var z2 = ny * sx + z1 * cx;
      return { x: x1, y: y2, z: z2 };
    }

    function renderOverlay(tSec) {
      resizeGrid();
      gCtx.clearRect(0, 0, gw, gh);

      // 1. Гравитационная сетка пространства
      var wellX = gw * (0.5 + pointer.sx * 0.42);
      var wellY = gh * (0.5 + pointer.sy * 0.42);
      var radius = Math.min(240, Math.max(150, gw * 0.19));
      var step = 46;
      var cols = Math.ceil(gw / step) + 1;
      var rows = Math.ceil(gh / step) + 1;

      gCtx.lineWidth = 1;
      for (var c = 0; c <= cols; c++) {
        var bx = c * step;
        gCtx.beginPath();
        gCtx.strokeStyle = "rgba(39, 234, 154, 0.08)";
        for (var r = 0; r <= rows; r++) {
          var pt = warpPoint(bx, r * step, wellX, wellY, radius, 26);
          if (r === 0) gCtx.moveTo(pt[0], pt[1]);
          else gCtx.lineTo(pt[0], pt[1]);
        }
        gCtx.stroke();
      }

      for (var r2 = 0; r2 <= rows; r2++) {
        var by = r2 * step;
        gCtx.beginPath();
        gCtx.strokeStyle = "rgba(56, 189, 248, 0.07)";
        for (var c2 = 0; c2 <= cols; c2++) {
          var pt2 = warpPoint(c2 * step, by, wellX, wellY, radius, 26);
          if (c2 === 0) gCtx.moveTo(pt2[0], pt2[1]);
          else gCtx.lineTo(pt2[0], pt2[1]);
        }
        gCtx.stroke();
      }

      // Светящиеся узлы внутри гравитационной линзы
      for (var gx = 0; gx <= cols; gx++) {
        for (var gy = 0; gy <= rows; gy++) {
          var wp = warpPoint(gx * step, gy * step, wellX, wellY, radius, 26);
          if (wp[2] > 0.12) {
            gCtx.fillStyle = "rgba(39, 234, 154, " + (wp[2] * 0.6).toFixed(2) + ")";
            gCtx.fillRect(wp[0] - 1.2, wp[1] - 1.2, 2.4, 2.4);
          }
        }
      }

      // 2. Правильная геодезическая 3D-сфера в открытом слоте справа от карточек
      var slotEl = document.getElementById("hero-planetarium-slot");
      var gRect = gCanvas.getBoundingClientRect();
      var scx = gw * 0.84;
      var scy = gh * 0.48;
      var sRadius = Math.min(gw, gh) * 0.24;
      if (slotEl && gRect.width && gRect.height) {
        var sRect = slotEl.getBoundingClientRect();
        if (sRect.width >= 90 && sRect.height >= 90) {
          scx = (sRect.left - gRect.left) + sRect.width * 0.5;
          scy = (sRect.top - gRect.top) + Math.max(80, sRect.height - 26) * 0.48;
          sRadius = Math.min(sRect.width, Math.max(120, sRect.height - 26)) * 0.36;
        }
      }
      var rotY = tSec * 0.28 + pointer.sx * 0.55;
      var rotX = 0.34 + pointer.sy * 0.32;

      function projPt(nx, ny, nz, ry, rx, scaleR) {
        var p = project3D(nx, ny, nz, ry, rx);
        var persp = 3.2 / (3.2 - p.z * 0.72);
        return {
          x: scx + p.x * scaleR * persp,
          y: scy + p.y * scaleR * persp,
          z: p.z,
          persp: persp,
        };
      }

      // Настоящие 3D-орбиты гироскопа (2 пересекающихся круга + спутники)
      function drawOrbitRing(ringScale, tiltZ, phaseSpeed, ringColor, satColor) {
        var segs = 48;
        var ct = Math.cos(tiltZ);
        var st = Math.sin(tiltZ);
        gCtx.lineWidth = 1.15;
        gCtx.strokeStyle = ringColor;
        gCtx.beginPath();
        for (var s = 0; s <= segs; s++) {
          var ang = (s / segs) * Math.PI * 2;
          var rx0 = Math.cos(ang) * ringScale;
          var ry0 = Math.sin(ang) * ringScale;
          var rx1 = rx0 * ct;
          var ry1 = rx0 * st;
          var rz1 = ry0;
          var rp = projPt(rx1, ry1, rz1, rotY * 0.7, rotX, sRadius);
          if (s === 0) gCtx.moveTo(rp.x, rp.y);
          else gCtx.lineTo(rp.x, rp.y);
        }
        gCtx.stroke();

        var satAng = tSec * phaseSpeed;
        var sx0 = Math.cos(satAng) * ringScale;
        var sy0 = Math.sin(satAng) * ringScale;
        var sp = projPt(sx0 * ct, sx0 * st, sy0, rotY * 0.7, rotX, sRadius);
        gCtx.fillStyle = satColor;
        gCtx.beginPath();
        gCtx.arc(sp.x, sp.y, 3.2 * sp.persp, 0, Math.PI * 2);
        gCtx.fill();
      }

      drawOrbitRing(1.24, 0.38, 0.85, "rgba(39, 234, 154, 0.34)", "#27ea9a");
      drawOrbitRing(1.15, -0.72, -0.65, "rgba(56, 189, 248, 0.28)", "#facc15");

      // Внутренний светящийся ореол ядра и вращающийся икосаэдр внутри
      var coreGlow = gCtx.createRadialGradient(scx, scy, 2, scx, scy, sRadius * 0.55);
      coreGlow.addColorStop(0, "rgba(39, 234, 154, 0.22)");
      coreGlow.addColorStop(0.55, "rgba(56, 189, 248, 0.08)");
      coreGlow.addColorStop(1, "rgba(0, 0, 0, 0)");
      gCtx.fillStyle = coreGlow;
      gCtx.beginPath();
      gCtx.arc(scx, scy, sRadius * 0.55, 0, Math.PI * 2);
      gCtx.fill();

      var coreProjected = [];
      for (var ci = 0; ci < 12; ci++) {
        var cn = sphereNodes[ci];
        coreProjected.push(projPt(cn.x * 0.38, cn.y * 0.38, cn.z * 0.38, -rotY * 1.4, -rotX * 0.8, sRadius));
      }
      gCtx.lineWidth = 1;
      for (var ce = 0; ce < coreEdges.length; ce++) {
        var cA = coreProjected[coreEdges[ce][0]];
        var cB = coreProjected[coreEdges[ce][1]];
        gCtx.strokeStyle = "rgba(39, 234, 154, 0.34)";
        gCtx.beginPath();
        gCtx.moveTo(cA.x, cA.y);
        gCtx.lineTo(cB.x, cB.y);
        gCtx.stroke();
      }

      // Внешняя ровная геодезическая сфера
      var projected = sphereNodes.map(function (n) {
        var p = projPt(n.x, n.y, n.z, rotY, rotX, sRadius);
        return {
          x: p.x,
          y: p.y,
          z: p.z,
          persp: p.persp,
          color: n.color,
          size: n.size,
        };
      });

      gCtx.lineWidth = 1.15;
      for (var e = 0; e < sphereEdges.length; e++) {
        var pA = projected[sphereEdges[e][0]];
        var pB = projected[sphereEdges[e][1]];
        var zAvg = (pA.z + pB.z) * 0.5;
        var alpha = Math.max(0.11, Math.min(0.62, 0.30 + zAvg * 0.28));
        gCtx.strokeStyle = zAvg > 0.1
          ? "rgba(39, 234, 154, " + alpha.toFixed(3) + ")"
          : "rgba(56, 189, 248, " + alpha.toFixed(3) + ")";
        gCtx.beginPath();
        gCtx.moveTo(pA.x, pA.y);
        gCtx.lineTo(pB.x, pB.y);
        gCtx.stroke();
      }

      projected
        .slice()
        .sort(function (u, v) { return u.z - v.z; })
        .forEach(function (pt) {
          var depthAlpha = Math.max(0.28, Math.min(1, 0.66 + pt.z * 0.34));
          gCtx.globalAlpha = depthAlpha;
          gCtx.fillStyle = pt.color;
          gCtx.beginPath();
          gCtx.arc(pt.x, pt.y, pt.size * pt.persp, 0, Math.PI * 2);
          gCtx.fill();
        });
      gCtx.globalAlpha = 1;

      if (coordEl) {
        var lat = (53.2435 + pointer.sy * 0.08).toFixed(4);
        var lon = (34.3634 + pointer.sx * 0.12).toFixed(4);
        coordEl.textContent = "WARP // " + lat + "°N " + lon + "°E";
      }
    }

    return { render: renderOverlay };
  }

  var overlayRenderer = createGravityPlanetarium();

  function renderFrame(tSec) {
    renderer.render(tSec);
    if (overlayRenderer) overlayRenderer.render(tSec);
  }

  function updateToggleLabel() {
    if (!toggleBtn) return;
    var label = userPaused ? "Анимация космоса" : "Пауза космоса";
    if (window.IT32UiIcon) {
      window.IT32UiIcon.setContent(toggleBtn, userPaused ? "play" : "pause", label);
    } else {
      toggleBtn.textContent = label;
    }
  }

  function step(now) {
    if (!isVisible || userPaused) {
      rafId = 0;
      return;
    }
    pointer.sx += 0.045 * (pointer.x - pointer.sx);
    pointer.sy += 0.045 * (pointer.y - pointer.sy);
    var elapsed = (now - startTime - pauseOffset) * 0.001;
    renderFrame(elapsed);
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
  renderFrame(2.4);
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
    if (userPaused) renderFrame(2.4);
  });
})();
