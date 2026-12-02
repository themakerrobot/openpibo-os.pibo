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
  var HILITE = 0x2f72d6;

  function supported() {
    if (!T) return false;
    try {
      var c = document.createElement("canvas");
      return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl") || c.getContext("experimental-webgl")));
    } catch (e) { return false; }
  }

  function vec(s) { return String(s || "0 0 0").trim().split(/\s+/).map(Number); }

  /* stage: 그림이 들어갈 칸(position:relative). h: { value(m), select(m), drag(m, v), dragEnd(m), status(키 또는 "") } */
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

    var joints = [], byMotor = {}, meshes = [], ready = false, sel = -1, playing = null;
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

    function paintSel() {
      joints.forEach(function (j) {
        var on = j.motor === sel;
        j.own.forEach(function (m) { m.material.emissive.setHex(on ? HILITE : 0x000000); m.material.emissiveIntensity = on ? 0.35 : 0; });
      });
      render();
    }

    function pose(vals) {          // vals: 모터 번호 → 각도(도). 없는 모터는 그대로
      joints.forEach(function (j) {
        var v = vals[j.motor];
        if (v === undefined || v === null || isNaN(v)) return;
        j.pivot.quaternion.setFromAxisAngle(j.axis, T.MathUtils.degToRad(Number(v) + (ZERO[j.motor] || 0)));
      });
      render();
    }
    function poseFromValues() {
      if (playing) return;
      var v = {}; for (var m = 0; m < 10; m++) v[m] = h.value(m);
      pose(v);
    }

    /* 끌기: 팔·다리를 누르면 그 모터를 고르고, 끌면 각도가 바뀐다. 빈 곳을 끌면 돌려 보기(OrbitControls).
       부모 칸에서 capture 로 먼저 받아, 관절을 잡았으면 돌려 보기에 넘기지 않는다 */
    var ray = new T.Raycaster(), ndc = new T.Vector2(), drag = null;
    function pick(e) {
      var r = canvas.getBoundingClientRect();
      ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, camera);
      var hit = ray.intersectObjects(meshes, false)[0];
      if (hit) lastHit = hit.point.clone();
      return hit ? hit.object.userData.motor : undefined;
    }
    var lastHit = null;
    function toScreen(v) {
      var r = canvas.getBoundingClientRect(), q = v.clone().project(camera);
      return { x: (q.x + 1) / 2 * r.width, y: (1 - q.y) / 2 * r.height };
    }
    /* 끄는 방향: 잡은 점을 그 관절 축으로 +1° 돌렸을 때 화면에서 움직이는 쪽(px/°). 잡은 점이 손을 따라오게 —
       보는 방향·관절마다 위아래·좌우가 달라도 맞는다. 축이 화면을 향해 거의 안 움직이면(위에서 내려다볼 때 등) 위로 끌기 = + */
    function dragDir(m, p) {
      var j = byMotor[m];
      if (!j || !p) return { x: 0, y: -2 };
      var o = new T.Vector3().setFromMatrixPosition(j.pivot.matrixWorld);
      var ax = j.axis.clone().transformDirection(j.pivot.parent.matrixWorld);
      var p2 = p.clone().sub(o).applyAxisAngle(ax, T.MathUtils.degToRad(1)).add(o);
      var a = toScreen(p), b = toScreen(p2), d = { x: b.x - a.x, y: b.y - a.y };
      var n = Math.sqrt(d.x * d.x + d.y * d.y);
      if (n < 0.5) return { x: 0, y: -2 };
      if (n < 1) { d.x /= n; d.y /= n; }      // 1px/° 보다 느리면 1px 에 1° 로(작은 움직임에 크게 튀지 않게)
      return d;
    }
    stage.addEventListener("pointerdown", function (e) {
      if (!ready || playing || e.target !== canvas || (e.button !== undefined && e.button !== 0)) return;
      var m = pick(e);
      if (m === undefined) return;
      e.stopImmediatePropagation(); e.preventDefault();
      try { canvas.setPointerCapture(e.pointerId); } catch (er) { /* 무시 */ }
      drag = { m: m, x: e.clientX, y: e.clientY, v0: Number(h.value(m)) || 0, id: e.pointerId, dir: dragDir(m, lastHit) };
      h.select(m);
    }, true);
    canvas.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.id) { if (!drag && ready && !playing && e.pointerType === "mouse") canvas.style.cursor = pick(e) === undefined ? "" : "grab"; return; }
      var k = drag.dir, dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      h.drag(drag.m, Math.round(drag.v0 + (dx * k.x + dy * k.y) / (k.x * k.x + k.y * k.y)));
    });
    function end(e) {
      if (!drag || (e && e.pointerId !== drag.id)) return;
      var m = drag.m; drag = null;
      h.dragEnd(m);
    }
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    canvas.style.touchAction = "none";

    /* [화면에서 재생]: 표의 줄을 시간대로 따라간다. 로봇과 같이 '지금 자세 → 첫 줄(그 시간까지) → …' 로 곧게 잇는다 */
    function play(frames, cycles, done) {
      stop(true);
      if (!ready || !frames || !frames.length) { if (done) done(); return; }
      var from = {}; for (var m = 0; m < 10; m++) from[m] = Number(h.value(m)) || 0;
      var keys = [{ t: 0, d: from }];
      var span = frames[frames.length - 1].seq;
      for (var c = 0; c < Math.max(1, cycles || 1); c++) {
        frames.forEach(function (f) { keys.push({ t: c * span + Number(f.seq), d: f.d }); });
        if (span <= 0) break;
      }
      var total = keys[keys.length - 1].t, t0 = performance.now();
      playing = { done: done, raf: 0, hold: 0 };
      function step(now) {
        var t = now - t0, i = 1;
        while (i < keys.length - 1 && keys[i].t < t) i++;
        var a = keys[i - 1], b = keys[i], k = b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 1, v = {};
        for (var mm = 0; mm < 10; mm++) v[mm] = Number(a.d[mm]) + (Number(b.d[mm]) - Number(a.d[mm])) * k;
        pose(v);
        if (t < total) playing.raf = requestAnimationFrame(step);
        else playing.hold = setTimeout(function () { stop(); }, 800);   // 끝 자세를 잠깐 보여 준 뒤 지금 자세로
      }
      playing.raf = requestAnimationFrame(step);
    }
    function stop(quiet) {
      if (!playing) return;
      var p = playing; playing = null;
      cancelAnimationFrame(p.raf); clearTimeout(p.hold);
      poseFromValues();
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
            g.add(mesh); g.userData.own.push(mesh); meshes.push(mesh);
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
        joints.push(jj); byMotor[motor] = jj;
      });
      var base = xml.querySelector("robot > link");
      root.add(links[base.getAttribute("name")]);
      return Promise.all(loads).then(function () {
        // 메시마다 어느 모터 몫인지(끌기용) — 그 링크에서 가장 가까운 위 관절
        joints.forEach(function (j) { j.own.forEach(function (m) { m.userData.motor = j.motor; m.material = m.material.clone(); }); });
        root.updateMatrixWorld(true);
        var box = new T.Box3().setFromObject(root), c = box.getCenter(new T.Vector3());
        root.position.y -= box.min.y;
        fit.h = box.max.y - box.min.y; fit.c.copy(c);
        fit.dist = fit.h / 2 / Math.tan(T.MathUtils.degToRad(14)) * 1.25;
        home.pos.set(c.x + fit.dist * 0.2, fit.h * 0.6, c.z + fit.dist);
        controls.minDistance = fit.dist * 0.4; controls.maxDistance = fit.dist * 2.5;
        ready = true;
        size(); view("home"); poseFromValues(); paintSel();
        h.status("");
      });
    }).catch(function (e) {
      if (window.console) console.warn("motion3d", e);
      h.status("m3_fail");
    });

    return {
      ready: function () { return ready; },
      pose: poseFromValues,
      select: function (m) { sel = m; if (ready) paintSel(); },
      view: view,
      play: play,
      stop: function () { stop(); },
      playing: function () { return !!playing; },
      resize: size
    };
  }

  window.PiboMotion3D = { supported: supported, mount: mount };
})();
