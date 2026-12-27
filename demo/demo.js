(function () {
  "use strict";

  var DEMO_DURATION = 16.0;
  var PALETTE_STEPS = 12;

  var DEMO_BEATS = [
    { id: "act1-solid",       time: 0.45,  label: "Act 1 — Opening solid ink (Boulangerie)" },
    { id: "act1-boulangerie", time: 2.25,  label: "Act 1 — 8 silent letters + OH LÀ LÀ stamp" },
    { id: "mut1-before",      time: 3.45,  label: "Act 2.1 — Un œuf (f solid)" },
    { id: "mut1-after",       time: 5.10,  label: "Act 2.1 — Des œufs (f & s vanished)" },
    { id: "mut2-before",      time: 6.10,  label: "Act 2.2 — Six croissants (x silent)" },
    { id: "mut2-after",       time: 7.80,  label: "Act 2.2 — Six escargots (x solid liaison)" },
    { id: "mut3-before",      time: 8.85,  label: "Act 2.3 — Le président (noun -en solid)" },
    { id: "mut3-after",       time: 10.40, label: "Act 2.3 — Ils président (3pl -ent faded)" },
    { id: "act3-selection",   time: 12.15, label: "Act 3 — Plain text selection sweep" },
    { id: "act3-ardoise",     time: 13.05, label: "Act 3 — L\u2019Ardoise native dark CPAL palette" },
    { id: "act4-exhale",      time: 14.55, label: "Act 4 — Muet Sans exhale + VOILÀ pop-in" },
    { id: "act4-colophon",    time: 15.50, label: "Act 4 — Parisian bistro colophon" }
  ];

  var ACT1_TEXT = "Les croissants chauds sont pr\u00eats !";
  var ACT3_TEXT = "Sept croissants, vingt\u00a0escargots, deux caf\u00e9s.";
  var ACT4_WORDMARK = "Muet Sans";

  // Query parameters (?record=1, ?aspect=16x9|9x16, optional preview ?t=)
  var params = new URLSearchParams(window.location.search);
  var isRecordMode = params.get("record") === "1" || params.get("record") === "true";
  var currentAspect = params.get("aspect") === "9x16" ? "9x16" : "16x9";

  var root = document.documentElement;
  root.dataset.record = isRecordMode ? "1" : "0";
  root.dataset.aspect = currentAspect;

  // DOM references
  var stageEl = document.getElementById("stage");
  var actPillEl = document.getElementById("act-pill");
  var folioTagEl = document.getElementById("folio-tag");
  var timelineFillEl = document.getElementById("timeline-fill");

  var selectionLayerEl = document.getElementById("selection-layer");
  var selectionRectEls = Array.prototype.slice.call(
    selectionLayerEl.querySelectorAll(".selection-rect")
  );
  var caretEl = document.getElementById("caret");

  var act1El = document.getElementById("act-1");
  var act1StampEl = document.getElementById("act1-stamp");
  var act1TextEl = document.getElementById("act1-text");
  var act1MarginaliaEl = document.getElementById("act1-marginalia");

  var act2El = document.getElementById("act-2");
  var act2AnchorEl = document.getElementById("act2-anchor");
  var act2TextEl = document.getElementById("act2-text");
  var act2CaptionMainEl = document.getElementById("act2-caption-main");
  var act2CaptionPillEl = document.getElementById("act2-caption-pill");
  var mutDotEls = [
    document.getElementById("mut-dot-0"),
    document.getElementById("mut-dot-1"),
    document.getElementById("mut-dot-2")
  ];

  var act3El = document.getElementById("act-3");
  var act3TextEl = document.getElementById("act3-text");
  var act3MarginaliaEl = document.getElementById("act3-marginalia");
  var act3CaptionEl = document.getElementById("act3-caption");

  var act4El = document.getElementById("act-4");
  var act4StampEl = document.getElementById("act4-stamp");
  var act4WordmarkEl = document.getElementById("act4-wordmark");
  var act4MetaEl = document.getElementById("act4-meta");

  // Preview HUD elements
  var hudPlayEl = document.getElementById("hud-play");
  var hudScrubberEl = document.getElementById("hud-scrubber");
  var hudTimeEl = document.getElementById("hud-time");
  var hudAspectEl = document.getElementById("hud-aspect");

  // --------------------------------------------------------------------------
  // Pure math & deterministic easing helpers
  // --------------------------------------------------------------------------
  function clamp(value, min, max) {
    return value < min ? min : value > max ? max : value;
  }

  function norm(t, start, end) {
    if (end <= start) {
      return t >= end ? 1 : 0;
    }
    return clamp((t - start) / (end - start), 0, 1);
  }

  function easeInOutCubic(p) {
    var x = clamp(p, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function easeOutCubic(p) {
    var x = clamp(p, 0, 1);
    return 1 - Math.pow(1 - x, 3);
  }

  function easeInCubic(p) {
    var x = clamp(p, 0, 1);
    return x * x * x;
  }

  function easeOutBack(p) {
    var x = clamp(p, 0, 1);
    var c1 = 1.70158;
    var c3 = c1 + 1;
    return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
  }

  function paletteName(theme, easedProgress) {
    var step = Math.round(clamp(easedProgress, 0, 1) * PALETTE_STEPS);
    if (theme === "dark") {
      return step >= PALETTE_STEPS ? "--dark-muet" : "--dark-" + step;
    }
    return "--ink-" + step;
  }

  function applyStampPop(el, rawProgress, restAngleDeg) {
    var p = clamp(rawProgress, 0, 1);
    if (p <= 0.001) {
      el.style.opacity = "0";
      el.style.transform =
        "rotate(" + (restAngleDeg - 7).toFixed(2) + "deg) scale(0.45)";
      return;
    }
    var spring = easeOutBack(p);
    var fade = easeOutCubic(clamp(p * 2.2, 0, 1));
    var scale = 0.45 + 0.55 * spring;
    var angle = restAngleDeg - 7 * (1 - easeOutCubic(p));
    el.style.opacity = fade.toFixed(4);
    el.style.transform =
      "rotate(" + angle.toFixed(2) + "deg) scale(" + scale.toFixed(4) + ")";
  }

  // Deterministic caret opacity: solid while typing/moving, rhythmic blink on holds
  function caretOpacity(t, isActiveTyping, holdStart) {
    if (isActiveTyping) {
      return 1;
    }
    var elapsed = Math.max(0, t - holdStart);
    if (elapsed < 0.34) {
      return 1;
    }
    var cycle = ((elapsed - 0.34) % 0.88) / 0.88;
    return cycle < 0.52 ? 1 : 0.14;
  }

  // --------------------------------------------------------------------------
  // Stage scaling (exact 1:1 when viewport matches logical canvas)
  // --------------------------------------------------------------------------
  function getLogicalSize() {
    return currentAspect === "9x16"
      ? { w: 1080, h: 1920 }
      : { w: 1920, h: 1080 };
  }

  var lastScaledVw = -1;
  var lastScaledVh = -1;
  var lastScaledAspect = "";

  function updateStageScale() {
    var size = getLogicalSize();
    var vw = window.innerWidth || size.w;
    var vh = window.innerHeight || size.h;
    if (vw === lastScaledVw && vh === lastScaledVh && currentAspect === lastScaledAspect) {
      return;
    }
    lastScaledVw = vw;
    lastScaledVh = vh;
    lastScaledAspect = currentAspect;
    var scale = Math.min(vw / size.w, vh / size.h);
    if (Math.abs(scale - 1) < 0.0005 && vw === size.w && vh === size.h) {
      stageEl.style.transform = "";
    } else {
      stageEl.style.transform = "scale(" + scale.toFixed(6) + ")";
    }
  }

  // --------------------------------------------------------------------------
  // Single-Text-Node updater (NEVER splits French strings into spans)
  // --------------------------------------------------------------------------
  function setSingleText(el, str) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || el.childNodes.length !== 1) {
      el.textContent = str;
      return el.firstChild;
    }
    if (node.nodeValue !== str) {
      node.nodeValue = str;
    }
    return node;
  }

  // --------------------------------------------------------------------------
  // Range-based Caret & Multi-Line Selection Measurement (zero DOM splitting)
  // --------------------------------------------------------------------------
  function getStageTransformScale() {
    var size = getLogicalSize();
    var stageRect = stageEl.getBoundingClientRect();
    return {
      rect: stageRect,
      sx: stageRect.width > 0 ? stageRect.width / size.w : 1,
      sy: stageRect.height > 0 ? stageRect.height / size.h : 1
    };
  }

  function hideSelection() {
    for (var i = 0; i < selectionRectEls.length; i++) {
      selectionRectEls[i].style.display = "none";
    }
  }

  function hideCaret() {
    caretEl.style.display = "none";
  }

  function renderSelectionRange(el, startFloat, endFloat, opacity) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || opacity <= 0.001) {
      hideSelection();
      return;
    }
    var text = node.nodeValue || "";
    var len = text.length;
    var s = clamp(startFloat, 0, len);
    var e = clamp(endFloat, s, len);
    if (len === 0 || e - s <= 0.001) {
      hideSelection();
      return;
    }

    var metrics = getStageTransformScale();
    var stageRect = metrics.rect;
    var sx = metrics.sx;
    var sy = metrics.sy;

    var startIdx = Math.floor(s);
    var endIdx = Math.floor(e);
    var endFrac = e - endIdx;

    var rawBoxes = [];
    var range = document.createRange();

    if (endIdx > startIdx) {
      range.setStart(node, startIdx);
      range.setEnd(node, endIdx);
      var fullRects = range.getClientRects();
      for (var i = 0; i < fullRects.length; i++) {
        var fr = fullRects[i];
        if (fr.width > 0.25 && fr.height > 0.25) {
          rawBoxes.push({
            x: (fr.left - stageRect.left) / sx,
            y: (fr.top - stageRect.top) / sy,
            w: fr.width / sx,
            h: fr.height / sy
          });
        }
      }
    }

    if (endFrac > 0.001 && endIdx < len) {
      range.setStart(node, endIdx);
      range.setEnd(node, endIdx + 1);
      var partRects = range.getClientRects();
      if (partRects.length > 0) {
        var pr = partRects[partRects.length - 1];
        if (pr.width > 0.25 && pr.height > 0.25) {
          rawBoxes.push({
            x: (pr.left - stageRect.left) / sx,
            y: (pr.top - stageRect.top) / sy,
            w: (pr.width / sx) * endFrac,
            h: pr.height / sy
          });
        }
      }
    }

    // Merge contiguous rects on the same visual line to eliminate seams
    var merged = [];
    for (var j = 0; j < rawBoxes.length; j++) {
      var box = rawBoxes[j];
      var last = merged.length > 0 ? merged[merged.length - 1] : null;
      if (last && Math.abs(last.y - box.y) < 8) {
        var right = Math.max(last.x + last.w, box.x + box.w);
        var bottom = Math.max(last.y + last.h, box.y + box.h);
        last.x = Math.min(last.x, box.x);
        last.y = Math.min(last.y, box.y);
        last.w = right - last.x;
        last.h = bottom - last.y;
      } else {
        merged.push({ x: box.x, y: box.y, w: box.w, h: box.h });
      }
    }

    for (var k = 0; k < selectionRectEls.length; k++) {
      var rectEl = selectionRectEls[k];
      if (k < merged.length) {
        var b = merged[k];
        var padX = 5;
        var padY = 2;
        rectEl.style.display = "block";
        rectEl.style.left = (b.x - padX).toFixed(2) + "px";
        rectEl.style.top = (b.y - padY).toFixed(2) + "px";
        rectEl.style.width = (b.w + padX * 2).toFixed(2) + "px";
        rectEl.style.height = (b.h + padY * 2).toFixed(2) + "px";
        rectEl.style.opacity = opacity.toFixed(3);
      } else {
        rectEl.style.display = "none";
      }
    }
  }

  function renderCaretAtOffset(el, offset, opacity) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || opacity <= 0.001) {
      hideCaret();
      return;
    }
    var text = node.nodeValue || "";
    var len = text.length;
    var pos = clamp(Math.round(offset), 0, len);

    var metrics = getStageTransformScale();
    var stageRect = metrics.rect;
    var sx = metrics.sx;
    var sy = metrics.sy;

    var range = document.createRange();
    var targetRect = null;
    var atRightEdge = true;

    if (pos > 0) {
      range.setStart(node, pos - 1);
      range.setEnd(node, pos);
      var prevRects = range.getClientRects();
      if (prevRects.length > 0) {
        targetRect = prevRects[prevRects.length - 1];
        atRightEdge = true;
      }
    } else if (len > 0) {
      range.setStart(node, 0);
      range.setEnd(node, 1);
      var firstRects = range.getClientRects();
      if (firstRects.length > 0) {
        targetRect = firstRects[0];
        atRightEdge = false;
      }
    }

    if (!targetRect || targetRect.height <= 0.25) {
      targetRect = el.getBoundingClientRect();
      atRightEdge = pos > 0;
    }

    var x = ((atRightEdge ? targetRect.right : targetRect.left) - stageRect.left) / sx;
    var y = (targetRect.top - stageRect.top) / sy;
    var h = targetRect.height / sy;

    var trimTop = h * 0.10;
    var caretHeight = h * 0.80;

    caretEl.style.display = "block";
    caretEl.style.left = (x + 2).toFixed(2) + "px";
    caretEl.style.top = (y + trimTop).toFixed(2) + "px";
    caretEl.style.height = caretHeight.toFixed(2) + "px";
    caretEl.style.opacity = opacity.toFixed(3);
  }

  // --------------------------------------------------------------------------
  // Act visibility helper (uses visibility + opacity, never display:none)
  // --------------------------------------------------------------------------
  function setActLayer(el, opacity, offsetY) {
    if (opacity <= 0.001) {
      el.style.visibility = "hidden";
      el.style.opacity = "0";
      el.style.transform = "translate3d(0, 0, 0)";
    } else {
      el.style.visibility = "visible";
      el.style.opacity = opacity.toFixed(4);
      el.style.transform = "translate3d(0, " + offsetY.toFixed(2) + "px, 0)";
    }
  }

  // --------------------------------------------------------------------------
  // Act 2 State Evaluator (3.00s – 11.10s)
  // --------------------------------------------------------------------------
  function computeAct2State(t) {
    // Mutation 1 (3.00s – 5.70s): Un œuf -> Des œufs
    if (t < 5.70) {
      var enter1 = easeOutCubic(norm(t, 3.00, 3.20));
      var exit1 = easeInCubic(norm(t, 5.48, 5.70));
      var alpha1 = enter1 * (1 - exit1);
      var y1 = (1 - enter1) * 14 - exit1 * 10;

      var text1 = "Un \u0153uf";
      var selStart1 = 0;
      var selEnd1 = 0;
      var selAlpha1 = 0;
      var caretPos1 = 6;
      var showCaret1 = true;
      var typing1 = false;
      var holdStart1 = 3.00;
      var pillText1 = "";
      var pillAlpha1 = 0;

      if (t >= 3.62 && t < 3.92) {
        // Sweep cobalt selection across "Un" [0, 2]
        var sweep1 = easeOutCubic(norm(t, 3.62, 3.78));
        selStart1 = 0;
        selEnd1 = 2 * sweep1;
        selAlpha1 = alpha1;
        showCaret1 = false;
      } else if (t >= 3.92 && t < 4.02) {
        text1 = "D \u0153uf";
        caretPos1 = 1;
        typing1 = true;
      } else if (t >= 4.02 && t < 4.12) {
        text1 = "De \u0153uf";
        caretPos1 = 2;
        typing1 = true;
      } else if (t >= 4.12 && t < 4.30) {
        text1 = "Des \u0153uf";
        caretPos1 = 3;
        typing1 = true;
      } else if (t >= 4.30 && t < 4.56) {
        // Caret hops cleanly to end (pos 7) for a brief 0.26s anticipation pause
        text1 = "Des \u0153uf";
        caretPos1 = 7;
        typing1 = true;
      } else if (t >= 4.56) {
        // Final 's' lands: BOTH 'f' and 's' vanish, while 's' in 'Des' stays solid!
        text1 = "Des \u0153ufs";
        caretPos1 = 8;
        typing1 = false;
        holdStart1 = 4.56;
        pillText1 = "\u2192  2+ eggs: drop \u201cf\u201d & \u201cs\u201d";
        pillAlpha1 = easeOutCubic(norm(t, 4.56, 4.78));
      }

      return {
        mutIndex: 0,
        captionMain: "1 egg: say the \u201cf\u201d",
        captionPill: pillText1,
        captionPillAlpha: pillAlpha1,
        text: text1,
        opacity: alpha1,
        offsetY: y1,
        selStart: selStart1,
        selEnd: selEnd1,
        selOpacity: selAlpha1,
        caretPos: caretPos1,
        caretAlpha: showCaret1 ? alpha1 * caretOpacity(t, typing1, holdStart1) : 0
      };
    }

    // Mutation 2 (5.70s – 8.40s): Six croissants -> Six escargots
    if (t < 8.40) {
      var enter2 = easeOutCubic(norm(t, 5.70, 5.90));
      var exit2 = easeInCubic(norm(t, 8.18, 8.40));
      var alpha2 = enter2 * (1 - exit2);
      var y2 = (1 - enter2) * 14 - exit2 * 10;

      var text2 = "Six croissants";
      var selStart2 = 0;
      var selEnd2 = 0;
      var selAlpha2 = 0;
      var caretPos2 = 14;
      var showCaret2 = true;
      var typing2 = false;
      var holdStart2 = 5.70;

      var targetWord = "escargots";
      var typeStart2 = 6.70;
      var charStep2 = 0.08;

      if (t >= 6.32 && t < typeStart2) {
        // Sweep cobalt selection across "croissants" [4, 14]
        var sweep2 = easeOutCubic(norm(t, 6.32, 6.54));
        selStart2 = 4;
        selEnd2 = 4 + 10 * sweep2;
        selAlpha2 = alpha2;
        showCaret2 = false;
      } else if (t >= typeStart2) {
        var typedCount = Math.min(
          targetWord.length,
          Math.floor((t - typeStart2) / charStep2) + 1
        );
        text2 = "Six " + targetWord.slice(0, typedCount);
        caretPos2 = 4 + typedCount;
        var finishTime2 = typeStart2 + (targetWord.length - 1) * charStep2;
        typing2 = t < finishTime2 + 0.06;
        holdStart2 = finishTime2;
      }

      return {
        mutIndex: 1,
        captionMain: "Consonant \u2192 vowel liaison wakes up the \u201cx\u201d",
        captionPill: "",
        captionPillAlpha: 0,
        text: text2,
        opacity: alpha2,
        offsetY: y2,
        selStart: selStart2,
        selEnd: selEnd2,
        selOpacity: selAlpha2,
        caretPos: caretPos2,
        caretAlpha: showCaret2 ? alpha2 * caretOpacity(t, typing2, holdStart2) : 0
      };
    }

    // Mutation 3 (8.40s – 11.10s): Le président -> Ils président
    var enter3 = easeOutCubic(norm(t, 8.40, 8.60));
    var exit3 = easeInCubic(norm(t, 10.86, 11.10));
    var alpha3 = enter3 * (1 - exit3);
    var y3 = (1 - enter3) * 14 - exit3 * 10;

    var text3 = "Le pr\u00e9sident";
    var selStart3 = 0;
    var selEnd3 = 0;
    var selAlpha3 = 0;
    var caretPos3 = 2;
    var showCaret3 = true;
    var typing3 = false;
    var holdStart3 = 8.40;

    if (t >= 9.04 && t < 9.42) {
      // Sweep cobalt selection across "Le" [0, 2]
      var sweep3 = easeOutCubic(norm(t, 9.04, 9.22));
      selStart3 = 0;
      selEnd3 = 2 * sweep3;
      selAlpha3 = alpha3;
      showCaret3 = false;
    } else if (t >= 9.42 && t < 9.54) {
      text3 = "I pr\u00e9sident";
      caretPos3 = 1;
      typing3 = true;
    } else if (t >= 9.54 && t < 9.78) {
      // Deliberate 0.24s suspense pause on "Il président" before 's' triggers -ent fade
      text3 = "Il pr\u00e9sident";
      caretPos3 = 2;
      typing3 = true;
    } else if (t >= 9.78) {
      text3 = "Ils pr\u00e9sident";
      caretPos3 = 3;
      typing3 = false;
      holdStart3 = 9.78;
    }

    return {
      mutIndex: 2,
      captionMain: "Singular noun \u2192 3rd-person plural verb",
      captionPill: "",
      captionPillAlpha: 0,
      text: text3,
      opacity: alpha3,
      offsetY: y3,
      selStart: selStart3,
      selEnd: selEnd3,
      selOpacity: selAlpha3,
      caretPos: caretPos3,
      caretAlpha: showCaret3 ? alpha3 * caretOpacity(t, typing3, holdStart3) : 0
    };
  }

  // --------------------------------------------------------------------------
  // Master Deterministic Frame Renderer: window.__recordFrame(t)
  // --------------------------------------------------------------------------
  function recordFrame(rawTime) {
    updateStageScale();
    var t = typeof rawTime === "number" && isFinite(rawTime)
      ? clamp(rawTime, 0, DEMO_DURATION)
      : 0;

    // 1. Timeline progress bar
    var progress = DEMO_DURATION > 0 ? t / DEMO_DURATION : 0;
    timelineFillEl.style.transform = "scaleX(" + progress.toFixed(6) + ")";

    // 2. Theme state (Act 3b 12.40s–13.70s flips to Parisian L'Ardoise chalkboard)
    var isDark = t >= 12.40 && t < 13.70;
    root.dataset.theme = isDark ? "dark" : "light";

    // 3. Active act & Parisian top editorial header
    var activeAct = 1;
    if (t < 3.00) {
      activeAct = 1;
      actPillEl.textContent = "ACT I \u00b7 BOULANGERIE";
      folioTagEl.style.opacity = "1";
    } else if (t < 11.10) {
      activeAct = 2;
      actPillEl.textContent = "ACT II \u00b7 EN DIRECT";
      folioTagEl.style.opacity = "1";
    } else if (t < 13.70) {
      activeAct = 3;
      actPillEl.textContent = "ACT III \u00b7 L\u2019ARDOISE";
      folioTagEl.style.opacity = "1";
    } else {
      activeAct = 4;
      actPillEl.textContent = "ACT IV \u00b7 VOIL\u00c0 !";
      folioTagEl.style.opacity = (1 - easeOutCubic(norm(t, 13.70, 14.05))).toFixed(3);
    }

    // Reset overlays before rendering active act
    hideSelection();
    hideCaret();

    // --- ACT 1 (0.00s – 3.00s): Boulangerie Exhale ---
    if (activeAct === 1) {
      setSingleText(act1TextEl, ACT1_TEXT);

      // Crisp gentle spring entrance on opening beats, always legible at t = 0
      var enter1 = easeOutCubic(norm(t, 0.00, 0.42));
      var exhale1 = easeInOutCubic(norm(t, 0.65, 1.60));
      var exit1 = easeInCubic(norm(t, 2.72, 3.00));

      act1TextEl.style.fontPalette = paletteName("light", exhale1);

      var stampP1 = norm(t, 1.35, 1.85);
      applyStampPop(act1StampEl, stampP1, -5);

      var capP1 = easeOutCubic(norm(t, 1.45, 1.90));
      act1MarginaliaEl.style.opacity = capP1.toFixed(4);
      act1MarginaliaEl.style.transform =
        "translate3d(0, " + ((1 - capP1) * 10).toFixed(2) + "px, 0)";

      var layerAlpha1 = (0.92 + 0.08 * enter1) * (1 - exit1);
      var layerY1 = (1 - enter1) * 10 - exit1 * 12;

      setActLayer(act1El, layerAlpha1, layerY1);
      setActLayer(act2El, 0, 0);
      setActLayer(act3El, 0, 0);
      setActLayer(act4El, 0, 0);
      return;
    }

    // --- ACT 2 (3.00s – 11.10s): En Direct Live Mutations ---
    if (activeAct === 2) {
      var st = computeAct2State(t);
      act2AnchorEl.dataset.mut = String(st.mutIndex);
      setSingleText(act2TextEl, st.text);
      act2TextEl.style.fontPalette = "--ink-12";
      act2CaptionMainEl.textContent = st.captionMain;

      if (st.captionPill && st.captionPillAlpha > 0.001) {
        act2CaptionPillEl.textContent = st.captionPill;
        act2CaptionPillEl.style.display = "inline-flex";
        act2CaptionPillEl.style.opacity = st.captionPillAlpha.toFixed(4);
        act2CaptionPillEl.style.transform =
          "translate3d(0, " + ((1 - st.captionPillAlpha) * 6).toFixed(2) + "px, 0)";
      } else {
        act2CaptionPillEl.style.display = "none";
        act2CaptionPillEl.style.opacity = "0";
        act2CaptionPillEl.style.transform = "translate3d(0, 0, 0)";
      }

      for (var d = 0; d < mutDotEls.length; d++) {
        mutDotEls[d].dataset.active = d === st.mutIndex ? "true" : "false";
      }

      setActLayer(act1El, 0, 0);
      setActLayer(act2El, st.opacity, st.offsetY);
      setActLayer(act3El, 0, 0);
      setActLayer(act4El, 0, 0);

      // Measure Range strictly after act2El is visible and text/transform are committed
      if (st.selOpacity > 0.001 && st.selEnd > st.selStart) {
        renderSelectionRange(act2TextEl, st.selStart, st.selEnd, st.selOpacity);
      }
      if (st.caretAlpha > 0.001) {
        renderCaretAtOffset(act2TextEl, st.caretPos, st.caretAlpha);
      }
      return;
    }

    // --- ACT 3 (11.10s – 13.70s): Plain Selectable Text & L'Ardoise ---
    if (activeAct === 3) {
      setSingleText(act3TextEl, ACT3_TEXT);
      act3TextEl.style.fontPalette = isDark ? "--dark-muet" : "--ink-12";

      var enter3 = easeOutCubic(norm(t, 11.10, 11.32));
      var exit3 = easeInCubic(norm(t, 13.48, 13.70));
      var alpha3 = enter3 * (1 - exit3);
      var y3 = (1 - enter3) * 10 - exit3 * 10;

      if (isDark) {
        act3CaptionEl.textContent = "L\u2019Ardoise \u00b7 Native dark CPAL palette";
        var darkCapIn = easeOutCubic(norm(t, 12.40, 12.60));
        act3MarginaliaEl.style.opacity = darkCapIn.toFixed(3);
      } else {
        act3CaptionEl.textContent = "Plain selectable text \u00b7 Zero JavaScript spans";
        var lightCapIn = easeOutCubic(norm(t, 11.20, 11.42));
        act3MarginaliaEl.style.opacity = lightCapIn.toFixed(3);
      }

      setActLayer(act1El, 0, 0);
      setActLayer(act2El, 0, 0);
      setActLayer(act3El, alpha3, y3);
      setActLayer(act4El, 0, 0);

      // 11.40s–12.38s: smooth cobalt selection highlight sweep across full unbroken text node
      if (!isDark && t >= 11.40 && t < 12.40) {
        var sweepP = easeInOutCubic(norm(t, 11.40, 12.15));
        var releaseFade = 1 - easeInCubic(norm(t, 12.26, 12.38));
        var selEnd = sweepP * ACT3_TEXT.length;
        renderSelectionRange(act3TextEl, 0, selEnd, alpha3 * releaseFade);
      }
      return;
    }

    // --- ACT 4 (13.70s – 16.00s): Voilà! Colophon ---
    setSingleText(act4WordmarkEl, ACT4_WORDMARK);
    var enter4 = easeOutCubic(norm(t, 13.70, 13.98));
    var exhale4 = easeInOutCubic(norm(t, 14.15, 14.80));
    var stampP4 = norm(t, 14.40, 14.80);
    var metaIn4 = easeOutCubic(norm(t, 14.20, 14.68));

    act4WordmarkEl.style.fontPalette = paletteName("light", exhale4);
    applyStampPop(act4StampEl, stampP4, -4.5);

    act4MetaEl.style.opacity = metaIn4.toFixed(4);
    act4MetaEl.style.transform =
      "translate3d(0, " + ((1 - metaIn4) * 10).toFixed(2) + "px, 0)";

    setActLayer(act1El, 0, 0);
    setActLayer(act2El, 0, 0);
    setActLayer(act3El, 0, 0);
    setActLayer(act4El, enter4, (1 - enter4) * 10);
  }

  // --------------------------------------------------------------------------
  // Interactive Preview Loop (only active when ?record=1 is NOT set)
  // --------------------------------------------------------------------------
  var previewPlaying = true;
  var previewTime = 0;
  var lastPerfNow = null;

  function syncHud(t) {
    if (hudScrubberEl) {
      hudScrubberEl.value = t.toFixed(2);
    }
    if (hudTimeEl) {
      hudTimeEl.textContent = (t < 10 ? "0" : "") + t.toFixed(2) + "s";
    }
    if (hudPlayEl) {
      hudPlayEl.textContent = previewPlaying ? "Pause" : "Play";
      hudPlayEl.setAttribute(
        "aria-label",
        previewPlaying ? "Pause playback" : "Play playback"
      );
    }
    if (hudAspectEl) {
      hudAspectEl.textContent = currentAspect === "16x9" ? "9:16" : "16:9";
    }
  }

  function previewTick(now) {
    if (previewPlaying) {
      if (lastPerfNow !== null) {
        var dt = Math.min(0.1, Math.max(0, (now - lastPerfNow) / 1000));
        previewTime = (previewTime + dt) % DEMO_DURATION;
      }
      lastPerfNow = now;
      recordFrame(previewTime);
      syncHud(previewTime);
    } else {
      lastPerfNow = null;
    }
    window.requestAnimationFrame(previewTick);
  }

  function bindPreviewControls() {
    if (isRecordMode) {
      return;
    }
    var initialParamT = params.get("t");
    if (initialParamT !== null && isFinite(Number(initialParamT))) {
      previewTime = clamp(Number(initialParamT), 0, DEMO_DURATION);
      previewPlaying = false;
    }

    if (hudPlayEl) {
      hudPlayEl.addEventListener("click", function () {
        previewPlaying = !previewPlaying;
        lastPerfNow = null;
        syncHud(previewTime);
      });
    }

    if (hudScrubberEl) {
      hudScrubberEl.max = String(DEMO_DURATION);
      hudScrubberEl.addEventListener("input", function () {
        previewPlaying = false;
        previewTime = clamp(Number(hudScrubberEl.value), 0, DEMO_DURATION);
        recordFrame(previewTime);
        syncHud(previewTime);
      });
    }

    if (hudAspectEl) {
      hudAspectEl.addEventListener("click", function () {
        currentAspect = currentAspect === "16x9" ? "9x16" : "16x9";
        root.dataset.aspect = currentAspect;
        updateStageScale();
        recordFrame(previewTime);
        syncHud(previewTime);
      });
    }

    window.addEventListener("keydown", function (event) {
      if (event.code === "Space") {
        event.preventDefault();
        previewPlaying = !previewPlaying;
        lastPerfNow = null;
        syncHud(previewTime);
      }
    });

    syncHud(previewTime);
  }

  window.addEventListener("resize", function () {
    updateStageScale();
    if (!isRecordMode) {
      recordFrame(previewTime);
    }
  });

  // --------------------------------------------------------------------------
  // Expose Capture Contract on window
  // --------------------------------------------------------------------------
  window.__DEMO_DURATION = DEMO_DURATION;
  window.__DEMO_BEATS = DEMO_BEATS;
  window.__ready = false;
  window.__recordFrame = recordFrame;

  // --------------------------------------------------------------------------
  // Initialization: wait for Muet Sans font load, paint frame 0, set __ready
  // --------------------------------------------------------------------------
  function init() {
    updateStageScale();
    bindPreviewControls();
    recordFrame(isRecordMode ? 0 : previewTime);

    var preloadSample =
      ACT1_TEXT +
      "Un \u0153uf Des \u0153ufs Six escargots Ils pr\u00e9sident" +
      ACT3_TEXT +
      ACT4_WORDMARK +
      "OH L\u00c0 L\u00c0 ! VOIL\u00c0 !";

    var fontReadyPromise;
    if (document.fonts && typeof document.fonts.load === "function") {
      fontReadyPromise = Promise.all([
        document.fonts.load('400 72px "Muet Sans"', preloadSample),
        document.fonts.ready
      ]).catch(function () {
        return null;
      });
    } else if (document.fonts && document.fonts.ready) {
      fontReadyPromise = document.fonts.ready.catch(function () {
        return null;
      });
    } else {
      fontReadyPromise = Promise.resolve();
    }

    fontReadyPromise.then(function () {
      updateStageScale();
      recordFrame(isRecordMode ? 0 : previewTime);
      // Force layout commit so Range metrics and loaded glyphs are fully settled
      void stageEl.offsetHeight;
      window.__ready = true;
      if (!isRecordMode) {
        syncHud(previewTime);
        window.requestAnimationFrame(previewTick);
      }
    });
  }

  init();
})();
