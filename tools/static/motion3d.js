/* 도구(파이보) [동작] 3D 화면(261202, 사용자 — 시안 승인 뒤).
   pibo.urdf + 가벼운 STL(m3d/)을 three.js r160(vendor/three-pibo.min.js, WebGL1 도 되는 마지막 판 — iPadOS 14)로 그린다.
   화면은 '로봇에 보내는 각도' 를 보여 줄 뿐이다 — 파이보 서보는 지금 각도를 돌려주지 않는다(피드백 없음).
   index.js 의 [동작] 블록이 PiboMotion3D.mount(칸, 손잡이) 로 부른다. WebGL 이 없으면 supported() 가 false → 예전 사진 화면.
   ※ 관절 방향(+/−)·0 자리가 실제 로봇과 같은지는 확인 필요 */
(function () {
  "use strict";
  var T = window.PIBO3;
  var BASE = "../static/m3d/";
  // URDF 관절 이름 → 모터 번호(pibo.urdf 의 주석과 같다)
  var JOINT = { head_pan_joint: 4, head_tilt_joint: 5, shoulder_l_joint: 8, elbow_l_joint: 9, shoulder_r_joint: 2, elbow_r_joint: 3,
                hip_l_joint: 7, ankle_l_joint: 6, hip_r_joint: 1, ankle_r_joint: 0 };
  // 0 자리 보정(도): STL 은 팔을 내린 모양인데 실제 로봇 어깨 0° 는 '앞으로 나란히'다(261202 사용자 확인).
  // 방향(+/−)은 URDF 축 그대로 맞다(사용자). 그래서 처음 자세(M2 −80 · M8 80)가 팔을 내린 모양이 된다
  var ZERO = { 2: 90, 8: -90 };

  function supported() {
    if (!T) return false;
    try {
      var c = document.createElement("canvas");
      return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl") || c.getContext("experimental-webgl")));
    } catch (e) { return false; }
  }

  function vec(s) { return String(s || "0 0 0").trim().split(/\s+/).map(Number); }

  /* stage: 그림이 들어갈 칸(position:relative). h: { value(m), status(키 또는 "") } */
  function mount(stage, h) {
    var renderer;
    try { renderer = new T.WebGLRenderer({ antialias: true, alpha: true }); } catch (e) { return null; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));   // 3·4배 화면은 2배로 — 오래된 태블릿이 버거워한다
    var canvas = renderer.domElement;
    canvas.className = "m3-canvas";
    stage.insertBefore(canvas, stage.firstChild);

    var scene = new T.Scene();
    var camera = new T.PerspectiveCamera(28, 1, 0.01, 10);
    scene.add(new T.HemisphereLight(0xffffff, 0x9aa3b2, 1.1));
    var sun = new T.DirectionalLight(0xffffff, 1.5); sun.position.set(0.5, 1.2, 1.0); scene.add(sun);
    var grid = null;
    function floor() {             // 바닥 눈금 — 어둡게면 어두운 선(밝은 선은 눈부시다)
      var dark = document.documentElement.getAttribute("data-theme") === "dark";
      if (grid) { scene.remove(grid); grid.geometry.dispose(); grid.material.dispose(); }
      grid = dark ? new T.GridHelper(0.6, 12, 0x4a4f5c, 0x343844) : new T.GridHelper(0.6, 12, 0xc8ccd4, 0xe1e4ea);
      scene.add(grid);
    }
    floor();
    if (window.MutationObserver) new MutationObserver(function () { floor(); render(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    var root = new T.Group(); root.rotation.x = -Math.PI / 2; scene.add(root);   // URDF 는 z 가 위

    var controls = new T.OrbitControls(camera, canvas);
    controls.enablePan = false; controls.enableDamping = false;
    controls.minPolarAngle = 0.15; controls.maxPolarAngle = Math.PI / 2 + 0.25;

    var joints = [], ready = false, playing = null;
    var home = { pos: new T.Vector3(), target: new T.Vector3() }, fit = { dist: 1, h: 0.3, c: new T.Vector3() };
    var queued = false;
    function render() {
      if (queued) return; queued = true;
      requestAnimationFrame(function () { queued = false; renderer.render(scene, camera); });
    }
    controls.addEventListener("change", render);

    function size() {
      var w = stage.clientWidth, hh = stage.clientHeight;
      if (!w || !hh) return;
      renderer.setSize(w, hh, false);
      camera.aspect = w / hh; camera.updateProjectionMatrix();
      render();
    }
    if (window.ResizeObserver) new ResizeObserver(size).observe(stage);
    window.addEventListener("resize", size);

    function view(kind) {
      var c = fit.c, d = fit.dist, ty = fit.h * 0.48;
      if (kind === "side") camera.position.set(c.x + d, fit.h * 0.55, c.z);
      else if (kind === "front") camera.position.set(c.x, fit.h * 0.55, c.z + d);
      else camera.position.copy(home.pos);
      controls.target.set(c.x, ty, c.z);
      camera.lookAt(controls.target);
      controls.update(); render();
    }

    // 고른 모터의 부품을 파랗게 칠하던 것은 뺐다(261202, 사용자) — 고른 것은 둘레 칸에만 보인다

    function pose(vals) {          // vals: 모터 번호 → 각도(도). 없는 모터는 그대로
      joints.forEach(function (j) {
        var v = vals[j.motor];
        if (v === undefined || v === null || isNaN(v)) return;
        j.pivot.quaternion.setFromAxisAngle(j.axis, T.MathUtils.degToRad(Number(v) + (ZERO[j.motor] || 0)));
      });
      render();
    }
    function curValues() { var v = {}; for (var m = 0; m < 10; m++) v[m] = h.value(m); return v; }
    function poseFromValues() {
      if (playing) return;
      var v = curValues();
      if (held) {                  // [실행]이 끝난 자세를 그대로 보여 주는 중 — 모터 칸 값이 바뀌거나 release() 면 놓는다
        var same = true;
        for (var m = 0; m < 10; m++) if (String(v[m]) !== String(held[m])) same = false;
        if (same) return;
        held = null;
      }
      pose(v);
    }
    var held = null;

    /* 3D 를 끌면 돌려 보기만 한다(OrbitControls). 팔·다리를 끌어 각도를 바꾸는 것은 넣었다가 뺐다(261202, 사용자 — 헷갈린다).
       각도는 둘레 모터 칸에서만 바꾼다 */
    canvas.style.touchAction = "none";

    /* 표를 시간대로 따라 그린다. mode:
         'screen' — [화면에서 재생]: 지금 자세 → 첫 줄(그 시간까지) → … 로 곧게 잇고, 끝나면 0.8초 뒤 지금 자세로
         'robot'  — [실행]: 로봇(openpibo Motion.set_motion_raw)과 같은 시간표. 0초 줄이 있으면 1초 동안 그 자세로, 없으면 1초 그대로,
                    그 뒤 줄마다 1초 + 그 시간. [반복]은 마지막 줄 시간만큼씩(0초 줄은 처음 한 번만). 끝나면 끝 자세를 그대로 둔다
                    (로봇도 거기 서 있다 — 모터 칸을 바꾸거나 [처음 자세]·표 줄을 누르면 놓는다) */
    function play(frames, cycles, done, mode) {
      stop(true); held = null;
      mode = mode || "screen";
      if (!ready || !frames || !frames.length) { if (done) done(); return; }
      var from = {}; for (var m = 0; m < 10; m++) from[m] = Number(h.value(m)) || 0;
      var keys = [{ t: 0, d: from }], pos = frames, base = 0;
      if (mode === "robot") {
        if (Number(frames[0].seq) === 0) { keys.push({ t: 1000, d: frames[0].d }); pos = frames.slice(1); }
        else keys.push({ t: 1000, d: from });
        base = 1000;
      }
      var span = pos.length ? Number(pos[pos.length - 1].seq) : 0;
      for (var c = 0; c < Math.max(1, cycles || 1); c++) {
        pos.forEach(function (f) { keys.push({ t: base + c * span + Number(f.seq), d: f.d }); });
        if (span <= 0) break;
      }
      var total = keys[keys.length - 1].t, t0 = performance.now();
      playing = { done: done, raf: 0, hold: 0, mode: mode, until: total, last: keys[keys.length - 1].d };
      function step(now) {
        var t = Math.min(now - t0, playing.until), i = 1;
        while (i < keys.length - 1 && keys[i].t < t) i++;
        var a = keys[i - 1], b = keys[i], k = b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 1, v = {};
        for (var mm = 0; mm < 10; mm++) v[mm] = Number(a.d[mm]) + (Number(b.d[mm]) - Number(a.d[mm])) * k;
        pose(v);
        if (t < playing.until) { playing.raf = requestAnimationFrame(step); return; }
        playing.last = v;
        if (mode === "robot") stop(false, true);
        else playing.hold = setTimeout(function () { stop(); }, 800);   // 끝 자세를 잠깐 보여 준 뒤 지금 자세로
      }
      playing.keys = keys; playing.t0 = t0;
      playing.raf = requestAnimationFrame(step);
    }
    /* [정지]: 로봇은 지금 가고 있는 줄까지는 마저 간다(set_motors 에 시간을 준 명령이 이미 나갔고, 멈춤은 다음 줄부터 본다).
       그래서 'robot' 이면 그 줄 시간까지 그린 뒤 멈춘다 */
    function stopRobot() {
      if (!playing || playing.mode !== "robot") return;
      var t = performance.now() - playing.t0, ks = playing.keys, i = 1;
      while (i < ks.length - 1 && ks[i].t < t) i++;
      playing.until = Math.min(playing.until, ks[i].t);
    }
    function stop(quiet, keep) {
      if (!playing) return;
      var p = playing; playing = null;
      cancelAnimationFrame(p.raf); clearTimeout(p.hold);
      if (keep) { held = curValues(); pose(p.last); }   // 끝 자세 그대로(모터 칸 값이 바뀌면 놓는다)
      else poseFromValues();
      if (p.done && !quiet) p.done();
    }

    // 모델 불러오기
    h.status("m3_loading");
    fetch(BASE + "pibo.urdf?ver=261202v1").then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (txt) {
      var xml = new DOMParser().parseFromString(txt, "text/xml");
      var cols = {};
      Array.prototype.forEach.call(xml.querySelectorAll("robot > material"), function (m) {
        var c = vec(m.querySelector("color").getAttribute("rgba"));
        cols[m.getAttribute("name")] = new T.Color(c[0], c[1], c[2]);
      });
      var links = {}, loads = [], loader = new T.STLLoader(), geos = {};
      Array.prototype.forEach.call(xml.querySelectorAll("robot > link"), function (l) {
        var g = new T.Group(); g.userData.own = []; links[l.getAttribute("name")] = g;
        Array.prototype.forEach.call(l.querySelectorAll("visual"), function (v) {
          var o = v.querySelector("origin"), me = v.querySelector("mesh"), ma = v.querySelector("material");
          var file = me.getAttribute("filename"), xyz = vec(o && o.getAttribute("xyz")), sc = vec(me.getAttribute("scale"));
          if (!geos[file]) geos[file] = loader.loadAsync(BASE + file + "?ver=261202v1").then(function (geo) {
            // 매끈하게: 30° 보다 완만한 모서리는 법선을 이어 준다(둥근 머리·몸), 각진 곳(단자·버튼)은 그대로
            return T.toCreasedNormals(geo, Math.PI / 6);
          });
          loads.push(geos[file].then(function (geo) {
            var mesh = new T.Mesh(geo, new T.MeshStandardMaterial({ color: cols[ma && ma.getAttribute("name")] || 0xffffff, roughness: 0.55 }));
            mesh.scale.set(sc[0], sc[1], sc[2]); mesh.position.set(xyz[0], xyz[1], xyz[2]);
            g.add(mesh); g.userData.own.push(mesh);
          }));
        });
      });
      Array.prototype.forEach.call(xml.querySelectorAll("robot > joint"), function (j) {
        var pivot = new T.Group(), xyz = vec(j.querySelector("origin").getAttribute("xyz"));
        pivot.position.set(xyz[0], xyz[1], xyz[2]);
        links[j.querySelector("parent").getAttribute("link")].add(pivot);
        var child = links[j.querySelector("child").getAttribute("link")];
        pivot.add(child);
        var motor = JOINT[j.getAttribute("name")];
        if (motor === undefined) return;
        var jj = { pivot: pivot, child: child, motor: motor, axis: new T.Vector3().fromArray(vec(j.querySelector("axis").getAttribute("xyz"))).normalize(), own: child.userData.own };
        joints.push(jj);
      });
      var base = xml.querySelector("robot > link");
      root.add(links[base.getAttribute("name")]);
      return Promise.all(loads).then(function () {
        root.updateMatrixWorld(true);
        var box = new T.Box3().setFromObject(root), c = box.getCenter(new T.Vector3());
        root.position.y -= box.min.y;
        fit.h = box.max.y - box.min.y; fit.c.copy(c);
        fit.dist = fit.h / 2 / Math.tan(T.MathUtils.degToRad(14)) * 1.25;
        home.pos.set(c.x + fit.dist * 0.2, fit.h * 0.6, c.z + fit.dist);
        controls.minDistance = fit.dist * 0.4; controls.maxDistance = fit.dist * 2.5;
        ready = true;
        size(); view("home"); poseFromValues();
        h.status("");
      });
    }).catch(function (e) {
      if (window.console) console.warn("motion3d", e);
      h.status("m3_fail");
    });

    return {
      ready: function () { return ready; },
      pose: poseFromValues,
      select: function () { /* 칠하기는 뺐다 — index.js 가 부르므로 남겨 둔다 */ },
      view: view,
      play: play,
      stop: function () { stop(); },
      stopRobot: stopRobot,
      release: function () { if (held) { held = null; poseFromValues(); } },
      playing: function () { return playing ? playing.mode : ""; },
      resize: size
    };
  }

  window.PiboMotion3D = { supported: supported, mount: mount };
})();
