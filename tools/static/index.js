// 전체화면 버튼(#fullscreen_bt)은 pibo-ui.js 가 맡는다(260930) — 탭을 바꿔 풀린 전체화면을 한 번 눌러 되살린다

const motor_default = [0, 0, -80, 0, 0, 0, 0, 0, 80, 0];

// --- Get references to popup elements (using provided IDs) ---
const alertPopup = document.getElementById('alertPopup');
const confirmPopup = document.getElementById('confirmPopup');
const promptPopup = document.getElementById('promptPopup');

// --- Get references to internal elements (using NEW specific IDs) ---
// Alert elements
const alertMessageElement = document.getElementById('alertMessageElement');
const alertOkBtn = document.getElementById('alertOkBtn');

// Confirm elements
const confirmMessageElement = document.getElementById('confirmMessageElement');
const confirmOkBtn = document.getElementById('confirmOkBtn');
const confirmCancelBtn = document.getElementById('confirmCancelBtn');

// Prompt elements
const promptMessageElement = document.getElementById('promptMessageElement');
const promptInputElement = document.getElementById('promptInputElement');
const promptOkBtn = document.getElementById('promptOkBtn');
const promptCancelBtn = document.getElementById('promptCancelBtn');

// --- Helper to hide all popups ---
function hidePopups() {
  if (alertPopup) alertPopup.style.display = 'none';
  if (confirmPopup) confirmPopup.style.display = 'none';
  if (promptPopup) promptPopup.style.display = 'none';
}

// 내려받기(261028): 실패하면 서버가 보낸 문구 키를 알림으로 보인다.
// 전엔 <a download> 로 바로 받아서, 실패하면 오류 JSON(한국어 문장)이 파일로 저장됐다
async function downloadOrAlert(url, filename) {
  let r = null;
  try { r = await fetch(url, { cache: "no-store" }); } catch (e) { /* 연결 끊김 */ }
  if (!r || !r.ok) {
    let key = "download_failed";
    try { key = (await r.json()).result || key; } catch (e) { /* JSON 아님 */ }
    await alert_popup(t(key));
    return;
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob());
  a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// --- alert_popup Function (변경 없음) ---
async function alert_popup(message) {
  hidePopups();
  if (!alertPopup || !alertMessageElement || !alertOkBtn) {
    console.error("Alert popup elements not found!");
    return;
  }
  alertMessageElement.textContent = message;
  alertPopup.style.display = 'flex';
  alertOkBtn.focus();

  // --- Use addEventListener with { once: true } for robust cleanup ---
  const handler = function () {
    hidePopups();
  };
  // Remove previous listener just in case, before adding a new one
  alertOkBtn.removeEventListener('click', handler);
  alertOkBtn.addEventListener('click', handler, { once: true }); // Automatically removes after firing
}

// --- confirm_popup Function (수정됨) ---
async function confirm_popup(message, opts) {
  if (window.PiboUI && PiboUI.confirm) return PiboUI.confirm(message, opts);   // 확인창 한 벌(키트, 261215). 아래는 키트가 없을 때만
  return new Promise((resolve) => {
    hidePopups(); // 다른 팝업 숨기기

    // 요소 확인 (중요!)
    const popupElement = document.getElementById('confirmPopup');
    const msgElement = document.getElementById('confirmMessageElement');
    const okButton = document.getElementById('confirmOkBtn');
    const cancelButton = document.getElementById('confirmCancelBtn');

    if (!popupElement || !msgElement || !okButton || !cancelButton) {
      console.error("confirm_popup: 필수 요소를 찾을 수 없습니다!", { popupElement, msgElement, okButton, cancelButton });
      resolve(false); // 요소를 찾을 수 없으면 즉시 false 반환 (오류 상황)
      return;
    }

    msgElement.textContent = message;
    popupElement.style.display = 'flex'; // 팝업 표시
    okButton.focus();

    // --- 이벤트 핸들러 정의 ---
    const okHandler = function () {
      cleanup();
      resolve(true); // Promise를 true로 완료
    };

    const cancelHandler = function () {
      cleanup();
      resolve(false); // Promise를 false로 완료
    };

    // --- 리스너 정리 함수 ---
    // 이 함수는 버튼이 클릭될 때 호출되어 리스너를 제거하고 팝업을 숨김
    const cleanup = function () {
      okButton.removeEventListener('click', okHandler);
      cancelButton.removeEventListener('click', cancelHandler);
      hidePopups();
    };

    // --- 중요: 기존 리스너 제거 후 새 리스너 추가 ---
    // 이전에 추가된 리스너가 남아있을 수 있으므로, 항상 새로 추가하기 전에 제거
    okButton.removeEventListener('click', okHandler);
    cancelButton.removeEventListener('click', cancelHandler);

    // 새 리스너 추가
    okButton.addEventListener('click', okHandler);
    cancelButton.addEventListener('click', cancelHandler);

    // 이 시점에서는 resolve()가 호출되지 않음! 핸들러 내부에서만 호출됨.
  });
}

// --- prompt_popup Function (리스너 관리 강화) ---
async function prompt_popup(message, defaultValue = '') {
  return new Promise((resolve) => {
    hidePopups();

    const popupElement = document.getElementById('promptPopup');
    const msgElement = document.getElementById('promptMessageElement');
    const inputElement = document.getElementById('promptInputElement');
    const okButton = document.getElementById('promptOkBtn');
    const cancelButton = document.getElementById('promptCancelBtn');

    if (!popupElement || !msgElement || !inputElement || !okButton || !cancelButton) {
      console.error("prompt_popup: 필수 요소를 찾을 수 없습니다!", { popupElement, msgElement, inputElement, okButton, cancelButton });
      resolve(null); // 오류 시 null 반환
      return;
    }

    msgElement.textContent = message;
    inputElement.value = defaultValue;
    popupElement.style.display = 'flex';
    inputElement.focus(); // 입력 필드에 포커스

    const okHandler = function () {
      cleanup();
      resolve(inputElement.value); // 입력된 값으로 완료
    };

    const cancelHandler = function () {
      cleanup();
      resolve(null); // 취소 시 null로 완료
    };

    const enterKeyHandler = (event) => {
      if (event.key === 'Enter') {
        okHandler(); // 확인 버튼 클릭과 동일하게 처리
      }
    };

    const cleanup = function () {
      okButton.removeEventListener('click', okHandler);
      cancelButton.removeEventListener('click', cancelHandler);
      inputElement.removeEventListener('keydown', enterKeyHandler);
      hidePopups();
    };

    // 기존 리스너 제거
    okButton.removeEventListener('click', okHandler);
    cancelButton.removeEventListener('click', cancelHandler);
    inputElement.removeEventListener('keydown', enterKeyHandler);

    // 새 리스너 추가
    okButton.addEventListener('click', okHandler);
    cancelButton.addEventListener('click', cancelHandler);
    inputElement.addEventListener('keydown', enterKeyHandler);
  });
}

const socket = io(`http://${location.host}`, { path: "/socket.io" });

const onoffVal = document.getElementById('onoff_val');
const onoffCount = document.getElementById('onoff_count'); 
onoffVal.innerHTML = `<i class="fas fa-toggle-off fa-sm fa-fade" style="--fa-animation-duration: 2s; --fa-fade-opacity: 0.6">&nbsp;off</i>`;
// v2 화면은 'off 1' 대신 상태 칩을 그린다(pibo-ui.css). 글자는 여기서 번역해 data-label 로 넘긴다
// 기다리는 동안은 몇 초째인지 같이 보인다(무작정 기다리지 않게)
let onoff_count = 0;
const setRobotState = (on) => {
  onoffVal.dataset.state = on ? 'on' : 'off';
  onoffVal.dataset.label = on ? t('robot_ready') : `${t('robot_waiting')} · ${onoff_count}${t('sec')}`;
};
setRobotState(false);

let onoff_intv = setInterval(() => {
  onoffCount.innerHTML = `<i style="opacity:0.6">${++onoff_count}</i>`;
  if (onoffVal.dataset.state !== 'on') setRobotState(false);
}, 1000);

// 준비될 때까지만 5초마다 묻는다. 서버는 접속하는 순간에도 알려 준다(run_tools.py 의 send_state)
let robotOn = false;
setInterval(() => {
  if (!robotOn) socket.emit("onoff");
}, 5000);
socket.on("disconnect", () => { robotOn = false; setRobotState(false); });
// 로봇 준비(모터·소리)에 실패하면 서버가 이유를 알린다(261126) — 전엔 '로봇 준비 중 · N초' 가 끝없이 올라갔다
let initFailShown = false;
socket.on("init_error", (msg) => {
  clearInterval(onoff_intv);
  onoffCount.innerHTML = "";
  onoffVal.dataset.state = 'error';
  onoffVal.dataset.label = t('robot_init_fail');
  if (initFailShown) return;
  initFailShown = true;
  PiboUI.banner('init', {
    text: t('robot_init_fail') + ' ' + t('robot_init_fail_tip') + (msg ? ` (${msg})` : ''), kind: 'error',
    actions: [
      { label: PiboUI.text("restart"), primary: true, onClick: () => PiboUI.restartSelf("tools") },
      { label: PiboUI.text("home"), onClick: () => PiboUI.goHome() },
    ],
  });
});

socket.on("onoff", function (data) {
  const was = robotOn;
  robotOn = !!data;
  setRobotState(!!data);
  onoffVal.innerHTML = data?
    `<i class="fas fa-toggle-on">&nbsp;on</i>`
    : `<i class="fas fa-toggle-off fa-sm fa-fade" style="--fa-animation-duration: 2s; --fa-fade-opacity: 0.6">&nbsp;off</i>`

  if (data == true && !was) {   // 준비 안 됨 → 됨 으로 바뀔 때 한 번만(원래자세로 모터를 보낸다)
    // 준비 전에 [카메라] 탭을 열었으면 그때 보낸 켜기 요청은 버려졌다(서버가 아직 없었다) → 지금 탭 기준으로 다시 알린다
    const menu = $("nav button.menu-selected").attr("name") || "";
    socket.emit("vision_sleep", menu.split("_ds")[0] === "vision" && !document.hidden ? "off" : "on");
    socket.emit("disp_motion");
    clearInterval(onoff_intv);
    onoffCount.innerHTML = "";
    for (let i = 0; i < 10; i++) {
      $("#m" + i + "_value").val(motor_default[i]);
      $("#m" + i + "_range").val(motor_default[i]);
    }
    socket.emit("set_motors", { pos_lst: motor_default });
  }
});

const getVisions = (socket) => {

  // v2 화면: 비전 기능을 select 대신 타일로 고른다(select 는 그대로 두고 값만 맞춘다 — v1 은 select 그대로).
  // 마커 길이 칸은 마커일 때만 보이게 article 에 지금 기능을 적어 둔다(data-func)
  const V_ICON = {
    camera: "camera", grayscale: "circle-half-stroke", canny: "draw-polygon", cartoon: "palette", sketch_rgb: "pencil",
    detail: "magnifying-glass-plus", edgePreservingFilter: "water", qr: "qrcode", face: "face-smile",
    face_landmark: "location-crosshairs", object: "box", hand: "hand", pose: "person-walking",
    marker: "chess-board", face_id: "id-badge"
  };
  const vTiles = document.getElementById("v_tiles");
  // 인식 결과(261222): 기능 이름을 제목으로, 알아본 것을 크게(키트 seeResult). [시각]은 결과가 없어 칸을 숨긴다
  const V_GROUP = { camera: "vision", grayscale: "vision", canny: "vision", edgePreservingFilter: "vision", cartoon: "vision", sketch_rgb: "vision", detail: "vision" };
  const V_ROWS = ["object", "hand"];   // '이름(점수)' 로 오는 기능
  let vText = "";
  function showVisionResult(text) {
    const v = $("#v_func_type").val(), box = document.getElementById("v_result"), op = document.querySelector(`#v_func_type option[value="${v}"]`);
    vText = text || "";
    box.hidden = !!V_GROUP[v] && !vText;
    PiboUI.seeResult(box, { title: t("v_result_of", op ? op.textContent.trim() : ""), text: vText, rows: V_ROWS.includes(v),
      look: v === "face_landmark" ? (k) => t("look_" + k) : null, far: (n) => t("look_far", n),
      empty: t("v_result_none"), hint: t(v === "object" ? "v_result_hint_obj" : v === "qr" || v === "marker" ? "v_result_hint_code" : "v_result_hint_me") });
  }
  window.refreshVisionResult = () => showVisionResult(vText);
  const showVisionFunc = (v) => {
    document.getElementById("article_vision").dataset.func = v;
    showVisionResult("");
    vTiles.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === v ? "true" : "false"));
  };
  // 두 묶음(261203): [시각] 사진을 정해진 규칙대로 바꾸기 / [인식] AI가 사진 속에서 무엇인지 알아내기 — 코딩 툴박스의 분류와 같다.
  // 순서는 select 의 option 순서(앞 7개가 시각). 새 기능을 넣으면 V_GROUP 에도 넣을 것
  let vLastGroup = "";
  $("#v_func_type option").each(function () {
    const g = V_GROUP[this.value] || "recognition";
    if (g !== vLastGroup) {
      const h = document.createElement("div"); h.className = `v-group v-group--${g}`;
      h.innerHTML = `<i></i><span data-key="v_group_${g}"></span><small data-key="v_group_${g}_d"></small>`;
      vTiles.appendChild(h); vLastGroup = g;
    }
    const b = document.createElement("button");
    b.type = "button"; b.className = "v-tile"; b.dataset.v = this.value;
    b.innerHTML = `<i class="fa-solid fa-${V_ICON[this.value] || "eye"}"></i><span data-key="${this.dataset.key}"></span>`;
    b.addEventListener("click", () => { $("#v_func_type").val(b.dataset.v).trigger("change"); });
    vTiles.appendChild(b);
  });
  showVisionFunc($("#v_func_type").val());

  /* 준비 상태(260929): 서버가 [로봇 연결됨] 뒤에 카메라 → 사물·손 인식 → 얼굴 인식 순으로 올리며
     vision_state 를 보낸다. 카메라 칸 위에 단계·막대·경과 초를 보이고, 아직 안 올라온 기능 타일에는 '준비 중' 을 단다
     (눌러 둘 수는 있다 — 올라오면 그때부터 결과가 나온다) */
  const NEEDS = { face: "face", face_landmark: "face", face_id: "face", qr: "detect", object: "detect", hand: "detect", pose: "detect", marker: "detect" };
  const vBoot = document.createElement("div"); vBoot.className = "v-boot"; vBoot.hidden = true;
  vBoot.innerHTML = `<div class="v-boot__row"><i class="fa-solid fa-spinner fa-spin"></i><span class="v-boot__txt"></span><span class="v-boot__n"></span></div><div class="v-boot__bar"><i></i></div>`;
  document.querySelector("#article_vision .v-stage").before(vBoot);
  let vState = null, vSec = 0;
  const paintVision = () => {
    const s = vState;
    if (!s) return;
    const done = s.key === "vs_ready" && !s.error;
    vBoot.hidden = done;
    vBoot.dataset.kind = s.error ? "err" : "";
    vBoot.querySelector(".v-boot__txt").textContent = s.error ? t("vs_error", s.error) : t(s.key);
    vBoot.querySelector(".v-boot__n").textContent = s.error ? "" : `${s.step}/${s.total} · ${vSec}${t("sec")}`;
    vBoot.querySelector(".v-boot__bar > i").style.width = `${Math.max(6, Math.round((s.step - 1) / s.total * 100))}%`;
    vTiles.querySelectorAll("button").forEach((b) => {
      const need = NEEDS[b.dataset.v], wait = !!(need && !s[need]);
      b.toggleAttribute("data-wait", wait);
      b.dataset.waitLabel = wait ? t("vs_tile_wait") : "";
    });
  };
  socket.on("vision_state", (s) => { vState = s; paintVision(); });
  setInterval(() => { if (vState && vState.key !== "vs_ready" && !vState.error) { vSec++; paintVision(); } }, 1000);
  window.refreshVisionState = paintVision;

  socket.on("disp_vision", function (data) {
    $("#v_func_type").val(data);
    showVisionFunc(data);
  });

  /* [카메라] 고르기(261120): 보드 카메라 + 꽂혀 있는 USB 카메라(이름은 카메라가 알려 준 값).
     목록은 [카메라] 탭을 열 때·고르는 칸을 누를 때 서버에 새로 묻는다(실행 중에 꽂은 카메라도 잡히게).
     고르면 서버가 새 카메라를 먼저 열어 보고 되면 바꾼다 — 안 되면 원래 카메라 그대로 + 안내 */
  const camSel = document.getElementById("v_cam_sel");
  let camList = [{ cam: 0, name: "" }], camCur = 0, camShown = "";
  const camLabel = (c) => (c.cam === 0 ? t("cam_board") : t("cam_usb", c.cam, c.name));
  const paintCams = (force) => {
    const list = camList.slice();
    if (!list.some((c) => c.cam === camCur)) list.push({ cam: camCur, missing: true });
    const key = JSON.stringify([list, camCur, lang]);
    if (!force && key === camShown) return;   // 바뀐 게 없으면 그대로 둔다(열려 있는 목록이 닫히지 않게)
    camShown = key;
    camSel.innerHTML = "";
    list.forEach((c) => {
      const o = document.createElement("option");
      o.value = String(c.cam);
      o.textContent = c.missing ? t("cam_missing", c.cam) : camLabel(c);
      camSel.appendChild(o);
    });
    camSel.value = String(camCur);
    camSel.title = t("cam_pick");
    camSel.setAttribute("aria-label", t("cam_pick"));
  };
  window.paintCams = () => paintCams(true);
  socket.on("cam_list", (d) => { camList = ((d && d.list) || camList).filter((c) => c.cam <= 2);   // USB 카메라는 cam1·cam2 두 개까지(블록과 같다)
    camCur = d && typeof d.cur === "number" ? d.cur : camCur; paintCams(); });
  socket.on("cam_select", async (r) => {
    camSel.disabled = false;
    if (r && typeof r.cam === "number") camCur = r.cam;
    paintCams(true);
    if (r && !r.ok) await alert_popup(t("cam_sel_fail", r.error || ""));
  });
  camSel.addEventListener("pointerdown", () => socket.emit("cam_list"));
  camSel.addEventListener("focus", () => socket.emit("cam_list"));
  camSel.addEventListener("change", () => {
    camSel.disabled = true;
    camSel.title = t("cam_switching");
    socket.emit("cam_select", { cam: parseInt(camSel.value, 10) || 0 });
  });
  paintCams(true);

  // 카메라 한 장은 JPEG 바이트로 온다(260929, 예전 서버는 base64 문자열 — 둘 다 받는다). 이전 주소는 풀어 준다
  let streamUrl = "";
  socket.on("stream", function (data) {
    const img = data["img"];
    if (typeof img === "string") {
      $("#v_img").prop("src", `data:image/jpeg;charset=utf-8;base64,${img}`);
    } else {
      const url = URL.createObjectURL(new Blob([img], { type: "image/jpeg" }));
      $("#v_img").prop("src", url);
      if (streamUrl) URL.revokeObjectURL(streamUrl);
      streamUrl = url;
    }
    $(".v-stage").attr("data-has", "");   // 첫 그림이 오면 '기다리는 중' 안내를 걷는다
    showVisionResult(data["data"]);
  });
  
  $("#v_func_type").change(function () {
    socket.emit("detect", $(this).val());
    showVisionFunc($(this).val());
  });

  socket.emit("marker_length",  Number($('#marker_length').val()));
  $('#marker_length').on("focusout keydown", function (evt) {
    if (
      evt.type == "focusout" ||
      (evt.type == "keydown" && evt.keyCode == 13)
    ) {
      socket.emit("marker_length",  Number($('#marker_length').val()));
    }
  });

  $('#marker_length').on("click", function (evt) {
    socket.emit("marker_length",  Number($('#marker_length').val()));
  });

  $("#v_capture").on("click", () => downloadOrAlert("/download_img", "capture.jpg"));

  /* 얼굴 구분(261113): [얼굴 구분] 타일을 고르면 아래 패널이 보인다. 등록·지우기·내보내기·가져오기는 REST(/face/*),
     인식 결과는 다른 타일처럼 stream 으로 온다. 얼굴 정보는 로봇의 /home/pi/code/facedb 라 IDE 블록이 그대로 불러 쓴다 */
  const face = { names: [], ready: false, busy: false };

  // 목록 접기(261113): 평소엔 '등록한 얼굴 · N명' 한 줄. 펼침 상태는 브라우저에 기억한다.
  // 내보내기·가져오기·모두 지우기는 '⋯' 메뉴, 긴 안내는 '?' 를 눌러 펼친다(태블릿엔 마우스 올리기가 없다)
  const fFold = document.getElementById("face_fold"), fList = document.getElementById("face_list");
  const fNote = document.getElementById("face_note"), fHelp = document.getElementById("face_help_bt");
  const fMenuBt = document.getElementById("face_menu_bt"), fMenu = document.getElementById("face_menu");
  const setFold = (v) => {
    fList.hidden = !v; fFold.setAttribute("aria-expanded", v ? "true" : "false");
    try { localStorage.setItem("pibo_face_list", v ? "1" : "0"); } catch (e) {}
  };
  let foldInit = false;
  try { foldInit = localStorage.getItem("pibo_face_list") === "1"; } catch (e) {}
  setFold(foldInit);
  fFold.addEventListener("click", () => setFold(fList.hidden));
  fHelp.addEventListener("click", () => { fNote.hidden = !fNote.hidden; fHelp.setAttribute("aria-expanded", fNote.hidden ? "false" : "true"); });
  const closeMenu = () => { fMenu.hidden = true; fMenuBt.setAttribute("aria-expanded", "false"); };
  fMenuBt.addEventListener("click", (e) => { e.stopPropagation(); fMenu.hidden = !fMenu.hidden; fMenuBt.setAttribute("aria-expanded", fMenu.hidden ? "false" : "true"); });
  fMenu.addEventListener("click", () => closeMenu());
  document.addEventListener("click", (e) => { if (!fMenu.hidden && !fMenu.contains(e.target)) closeMenu(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !fMenu.hidden) closeMenu(); });
  const faceMsg = (key, kind, ...args) => {
    const el = document.getElementById("face_msg");
    el.textContent = key ? t(key, ...args) : "";
    el.dataset.kind = kind || "";
  };
  const paintFace = () => {
    const ul = document.getElementById("face_list");
    ul.textContent = "";
    if (!face.names.length) {
      const li = document.createElement("li"); li.className = "v-faceid__empty"; li.textContent = t("face_empty");
      ul.appendChild(li);
    }
    face.names.forEach(({ name, count }) => {
      const li = document.createElement("li");
      const nm = document.createElement("span"); nm.className = "v-faceid__name"; nm.textContent = name;
      const ct = document.createElement("span"); ct.className = "v-faceid__count"; ct.textContent = t("face_count", count);
      const del = document.createElement("button"); del.type = "button"; del.className = "v-faceid__del";
      del.title = t("face_delete", name); del.setAttribute("aria-label", del.title);
      del.innerHTML = '<i class="fa-solid fa-xmark"></i>';
      del.addEventListener("click", async () => {
        if (await confirm_popup(t("face_confirm_delete", name), { danger: true })) faceCall("/face/delete", { name });
      });
      nm.addEventListener("click", () => { document.getElementById("face_name").value = name; });
      li.append(nm, ct, del);
      ul.appendChild(li);
    });
    document.getElementById("face_clear_bt").disabled = !face.names.length;
    document.getElementById("face_export_bt").classList.toggle("is-disabled", !face.names.length);
    document.getElementById("face_train_bt").disabled = face.busy;
    const ph = document.getElementById("face_name");
    ph.placeholder = t("face_name_ph"); ph.setAttribute("aria-label", t("face_name_ph"));
    document.getElementById("face_n").textContent = t("face_people", face.names.length);
    fHelp.title = t("face_help"); fHelp.setAttribute("aria-label", fHelp.title);
    fMenuBt.title = t("face_more"); fMenuBt.setAttribute("aria-label", fMenuBt.title);
  };

  // 기준(261113): 낮출수록 엄격(같은 사람도 '?' 가 되기 쉽다), 올릴수록 느슨(다른 사람을 잘못 알아보기 쉽다). 놓을 때 보낸다
  const thIn = document.getElementById("face_th"), thVal = document.getElementById("face_th_val");
  let thDrag = false;
  const showTh = (v) => { thVal.textContent = Number(v).toFixed(2); };
  thIn.addEventListener("input", () => { thDrag = true; showTh(thIn.value); });
  thIn.addEventListener("change", () => { thDrag = false; faceCall("/face/threshold", { value: Number(thIn.value) }); });
  const faceTake = (r) => {
    face.names = r.names || []; face.ready = !!r.ready;
    if (typeof r.threshold === "number" && !thDrag) { thIn.value = r.threshold; showTh(r.threshold); }
    if (r.error) faceMsg("face_err_db", "err", r.error);
    paintFace();
    return r;
  };
  const faceCall = async (url, body, raw) => {
    face.busy = true; paintFace();
    try {
      const res = await fetch(url, body === undefined ? {} : {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: raw ? body : JSON.stringify(body),
      });
      const r = faceTake(await res.json());
      if (r.msg) faceMsg(r.msg, r.ok ? "ok" : "err", r.count, r.name);
      else if (r.ok) faceMsg("");
      return r;
    } catch (e) {
      faceMsg("face_err_net", "err");
      return {};
    } finally {
      face.busy = false; paintFace();
    }
  };
  const faceLoad = () => faceCall("/face/list");
  const train = async () => {
    const inp = document.getElementById("face_name");
    const name = inp.value.trim();
    if (!name) { faceMsg("face_err_name", "err"); inp.focus(); return; }
    await faceCall("/face/train", { name });
  };
  document.getElementById("face_train_bt").addEventListener("click", train);
  document.getElementById("face_name").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); train(); }
  });
  document.getElementById("face_clear_bt").addEventListener("click", async () => {
    if (await confirm_popup(t("face_confirm_clear"), { danger: true })) faceCall("/face/delete", { name: "*" });
  });
  document.getElementById("face_export_bt").addEventListener("click", (e) => {
    if (!face.names.length) { e.preventDefault(); faceMsg("face_empty", "err"); }
  });
  document.getElementById("face_import_bt").addEventListener("click", () => document.getElementById("face_import_file").click());
  document.getElementById("face_import_file").addEventListener("change", async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    if (face.names.length && !(await confirm_popup(t("face_confirm_import")))) return;
    faceCall("/face/import", await f.text(), true);
  });
  // 타일을 고를 때마다 목록을 다시 받는다(다른 화면·IDE 에서 바꿨을 수 있다)
  $("#v_func_type").on("change", function () { if ($(this).val() === "face_id") faceLoad(); });
  socket.on("disp_vision", (v) => { if (v === "face_id") faceLoad(); });
  window.refreshFace = paintFace;
  paintFace();

  $("#v_tilt_range").on("change", function (evt) {
    $("#m5_range").val(Number($("#v_tilt_range").val()));
    $("#m5_value").val(Number($("#v_tilt_range").val()));
    $("#v_location").text(`${$("#m4_range").val()}, ${$("#m5_range").val()}`);
    socket.emit("set_motor", { idx: 5, pos: Number($("#v_tilt_range").val()) });
  });
  $("#v_pan_range").on("change", function (evt) {
    $("#m4_range").val(Number($("#v_pan_range").val()));
    $("#m4_value").val(Number($("#v_pan_range").val()));
    $("#v_location").text(`${$("#m4_range").val()}, ${$("#m5_range").val()}`);
    socket.emit("set_motor", { idx: 4, pos: Number($("#v_pan_range").val()) });
  });

  $("#v_tilt_reset").on("click", function (evt) {
    $("#v_tilt_range").val(0);
    $("#m5_range").val(Number($("#v_tilt_range").val()));
    $("#m5_value").val(Number($("#v_tilt_range").val()));
    $("#v_location").text(`${$("#m4_range").val()}, ${$("#m5_range").val()}`);
    socket.emit("set_motor", { idx: 5, pos: Number($("#v_tilt_range").val()) });
  });
  $("#v_pan_reset").on("click", () => {
    $("#v_pan_range").val(0);
    $("#m4_range").val(Number($("#v_pan_range").val()));
    $("#m4_value").val(Number($("#v_pan_range").val()));
    $("#v_location").text(`${$("#m4_range").val()}, ${$("#m5_range").val()}`);
    socket.emit("set_motor", { idx: 4, pos: Number($("#v_pan_range").val()) });
  });
};

const getMotions = (socket) => {
  for (let i = 0; i < 10; i++) {
    let tval = "#m" + i + "_value";
    let trange = "#m" + i + "_range";

    $(trange).on("input", function (evt) {
      $(tval).val($(trange).val());
    });

    $(trange).on("click touchend", function (evt) {
      socket.emit("set_motor", { idx: i, pos: Number($(trange).val()) });
    });

    $(tval).on("focusout keydown", async function (evt) {
      if (
        evt.type == "focusout" ||
        (evt.type == "keydown" && evt.keyCode == 13)
      ) {
        let pos = Number($(this).val());
        let min = Number($(this).attr("min"));
        let max = Number($(this).attr("max"));

        if (isNaN(pos) || pos < min || pos > max) {
          $(this).val($(trange).val());
          await alert_popup(translations["range_warn"][lang](min, max));
        } else {
	        $(trange).val(pos);
          socket.emit("set_motor", { idx: i, pos: pos });
        }
      }
    });

    $(tval).on("click", function (evt) {
      let pos = $(tval).val();
      $(trange).val(pos);
      socket.emit("set_motor", { idx: i, pos: Number(pos) });
    });
  }

  /* v2 [동작]: 로봇 사진 위 번호 점 안의 숫자가 곧 입력칸이다(261116 — 모션 만들 때 모터 10개를 빨리 넣게).
     점 숫자를 누르고 바로 쳐서 Enter → 보내고 다음 모터로. 마지막 모터에서 Enter 면 [추가·수정] 으로 간다.
     레인지는 고른 점 바로 옆에 같은 높이로 붙는 한 줄 상자로(261116, 사용자 — 점마다 따로 있는 것처럼). 점 10개에 다 붙이면 그림을 가린다.
     위아래로 펴면 작은 화면(1024·태블릿 세로)에서 아래 점 입력칸을 덮어서 옆으로 편다.
     시간·[추가·수정] 은 [처음 자세] 줄 오른쪽(261116, 사용자). 옆 패널은 없앴다(예전 큰 숫자칸·±1·±5·패널 레인지) — 그만큼 그림이 커진다.
     예전 모터 칸 10개(#mN_value/#mN_range)는 v2 에서 숨기고 값 저장소로 그대로 쓴다 — 표 클릭·원래자세 등
     기존 코드가 그 값을 바꾸면 아래 sync 가 읽어 온다. 로봇에 보내는 건 기존과 같은 set_motor 한 가지.
     점 위치는 pibo_body.min.png(840×1145) 기준 %. 로봇 기준 오른쪽(M0~M3)이 화면 왼쪽이다 */
  if (document.body.classList.contains("pb-v2")) {
    const MDOT = [[5, 50, 12], [4, 50, 34.5], [2, 16.7, 49], [8, 83.3, 49], [3, 9.5, 63], [9, 91.7, 63],
                  [1, 37.5, 77], [7, 62.5, 77], [0, 35, 92.5], [6, 66.7, 92.5]];
    const sec = document.querySelector("#article_motion > .pibo-section");
    const img = sec.querySelector(":scope > img");
    const body = document.createElement("div"); body.className = "mbody";
    const stage = document.createElement("div"); stage.className = "mstage";
    img.parentNode.insertBefore(body, img);
    const dots = {};
    const ins = {};
    /* 3D 화면(261202 — motion3d.js): WebGL 이 되면 사진 대신 3D 를 깔고, 그 위 양옆에 모터 칸을 반투명으로 띄운다.
       고개(5·4)는 위 한 줄, 팔·다리는 로봇 오른쪽(2·3·1·0)이 화면 왼쪽, 로봇 왼쪽(8·9·7·6)이 오른쪽 — 좌우 짝이 같은 줄.
       칸의 숫자칸이 예전 점 숫자칸과 같은 일을 한다(ins[m]) — Enter·↑↓·Esc·끝값 맞춤이 그대로. 레인지는 고른 칸 안으로 옮긴다.
       WebGL 이 없거나 묶음 파일을 못 읽으면 예전 사진 + 번호 점 그대로 */
    const use3d = !!(window.PiboMotion3D && window.PiboMotion3D.supported());
    let view3d = null, st3 = null;
    if (use3d) {
      img.hidden = true;
      body.classList.add("m3");
      body.appendChild(img);                       // 사진은 숨긴 채로 둔다(다른 코드가 찾을 수 있게)
      const head = document.createElement("div"); head.className = "m3head";
      head.innerHTML = `<h4><i class="fa-solid fa-face-smile"></i><span data-key="m3_head"></span></h4>`;
      body.appendChild(head);
      [["m3_right", 1], ["m3_left", 3]].forEach(([k, col]) => {
        const s = document.createElement("div"); s.className = "m3side"; s.dataset.key = k; s.style.gridColumn = String(col); body.appendChild(s);
      });
      st3 = document.createElement("div"); st3.className = "m3stage";
      st3.innerHTML = `<div class="m3stage__msg" hidden></div>
        <div class="m3views"><button type="button" data-view="front" data-tkey="m3_front"><i class="fa-solid fa-user"></i><span data-key="m3_front_s"></span></button><button type="button" data-view="side" data-tkey="m3_side"><i class="fa-solid fa-person-walking"></i><span data-key="m3_side_s"></span></button><button type="button" data-view="home" data-tkey="m3_reset"><i class="fa-solid fa-rotate-left"></i><span data-key="m3_reset_s"></span></button></div>`;
      body.appendChild(st3);
    } else {
      body.appendChild(stage); stage.appendChild(img);
      if (img.dataset.src && !img.getAttribute("src")) img.src = img.dataset.src;   // 예전 사진은 이때만 받는다
    }
    const SLOT3 = { 5: [0, 0], 4: [0, 1], 2: [1, 1], 3: [2, 1], 1: [3, 1], 0: [4, 1], 8: [1, 3], 9: [2, 3], 7: [3, 3], 6: [4, 3] };
    MDOT.forEach(([m, x, y]) => {
      if (use3d) {
        const c = document.createElement("div");
        c.className = "m3card"; c.dataset.m = m;
        c.innerHTML = `<div class="m3card__top"><b>${m}</b><span class="m3card__name"></span>`
          + `<label class="m3card__val"><input class="mdot__in" type="number" step="1" autocomplete="off" /><i>°</i></label></div>`
          + `<div class="m3card__ex"><div class="m3card__ticks"><span></span><span>0</span><span></span></div></div>`;
        const inp = c.querySelector("input");
        inp.setAttribute("aria-label", `M${m}`);
        c.addEventListener("mousedown", (e) => { if (e.target !== inp && e.target.type !== "range") { e.preventDefault(); inp.focus(); } });
        const [row, col] = SLOT3[m];
        if (row === 0) body.querySelector(".m3head").appendChild(c);
        else { c.style.gridRow = String(row + 2); c.style.gridColumn = String(col); body.appendChild(c); }
        dots[m] = c; ins[m] = inp;
        return;
      }
      const d = document.createElement("div");
      d.className = "mdot"; d.dataset.m = m;
      d.style.left = `${x}%`; d.style.top = `${y}%`;
      // type=number: 태블릿에서 '-' 가 있는 숫자 자판이 뜬다(inputmode=numeric 은 '-' 가 없는 기기가 있다)
      d.innerHTML = `<b>${m}</b><input class="mdot__in" type="number" step="1" autocomplete="off" />`;
      const inp = d.querySelector("input");
      inp.setAttribute("aria-label", `M${m}`);
      d.addEventListener("mousedown", (e) => { if (e.target !== inp) { e.preventDefault(); inp.focus(); } });
      stage.appendChild(d); dots[m] = d; ins[m] = inp;
    });
    const slide = document.createElement("div"); slide.className = "mslide";
    slide.innerHTML = `<input type="range" id="mp_range" step="1" />`;   // 이름·범위는 title 로(한 줄 상자라 자리가 없다 — 작은 화면에서 옆 점과 겹쳤다)
    if (!use3d) stage.appendChild(slide);
    const DOTXY = {}; MDOT.forEach(([m, x, y]) => { DOTXY[m] = [x, y]; });
    // 펴는 쪽: 바깥 팔(2·3 / 8·9)은 몸 안쪽으로, 다리(1·0 / 7·6)·머리(5·4)는 옆 점과 반대쪽으로 — 다른 점과 안 겹친다
    const TOLEFT = { 8: 1, 9: 1, 1: 1, 0: 1 };
    const placeSlide = () => {
      if (use3d) {                                 // 고른 칸 안, 눈금 줄 위로
        const ex = dots[sel].querySelector(".m3card__ex");
        if (slide.parentNode !== ex) ex.insertBefore(slide, ex.firstChild);
        const [lo, hi] = lim(sel), tk = ex.querySelectorAll(".m3card__ticks > span");
        tk[0].textContent = lo; tk[2].textContent = hi;
        return;
      }
      const d = dots[sel]; if (!stage.clientWidth || !d.offsetWidth) return;
      const sr = stage.getBoundingClientRect(), dr = d.getBoundingClientRect();
      const left = TOLEFT[sel] ? dr.left - sr.left - 4 - slide.offsetWidth : dr.right - sr.left + 4;
      slide.style.left = `${Math.round(left)}px`;
      slide.style.top = `${Math.round(dr.top - sr.top + (dr.height - slide.offsetHeight) / 2)}px`;
      slide.dataset.side = TOLEFT[sel] ? "left" : "right";
    };
    const mpRange = slide.querySelector("#mp_range");
    const lim = (m) => [Number($(`#m${m}_range`).attr("min")), Number($(`#m${m}_range`).attr("max"))];
    const cur = (m) => Number($(`#m${m}_value`).val()) || 0;
    let sel = 2, dragging = false, sendTimer = 0;

    // 번호 점의 각도 링(pibo-ui.css '움직임' 3): 한쪽 끝까지 가면 한 바퀴, + 는 시계 방향·− 는 반대
    const gauge = (m) => {
      const v = cur(m), [lo, hi] = lim(m);
      const f = v >= 0 ? (hi > 0 ? v / hi : 0) : (lo < 0 ? v / lo : 0);
      const a = Math.round(Math.min(1, Math.abs(f)) * 360);
      const b = dots[m].querySelector("b");
      b.style.setProperty("--g-a", `${a}deg`);
      b.style.setProperty("--g-s", `${v < 0 ? -a : 0}deg`);
    };
    const paint = () => {
      MDOT.forEach(([m]) => {
        if (document.activeElement !== ins[m]) ins[m].value = $(`#m${m}_value`).val() === "" ? "" : cur(m);
        gauge(m);
        dots[m].setAttribute("aria-current", m === sel ? "true" : "false");   // 점은 단추가 아니라 고른 표시(aria-pressed 는 버튼에만, 261124)
      });
      const [lo, hi] = lim(sel);
      slide.title = `${t(`motor_m${sel}`)} · ${lo} ~ ${hi}`;
      mpRange.setAttribute("aria-label", slide.title);   // 접근성 이름(261124)
      mpRange.min = lo; mpRange.max = hi;
      if (!dragging) mpRange.value = cur(sel);
      placeSlide();
      if (view3d) { view3d.select(sel); view3d.pose(); }
    };
    const select = (m) => { sel = m; paint(); };
    const store = (m, v) => {                     // 저장소(숨긴 칸)와 점을 같이 바꾼다
      $(`#m${m}_value`).val(v); $(`#m${m}_range`).val(v);
      if (document.activeElement !== ins[m]) ins[m].value = v;
      gauge(m);
      if (view3d) { view3d.release(); view3d.pose(); }
    };
    const setVal = (v) => { store(sel, v); mpRange.value = v; ins[sel].value = v; };
    const send = (now) => {                       // [±] 를 빠르게 눌러도 서보 명령은 모아서 한 번
      clearTimeout(sendTimer);
      const m = sel;
      const go = () => socket.emit("set_motor", { idx: m, pos: cur(m) });
      if (now) go(); else sendTimer = setTimeout(go, 150);
    };
    const nudge = (d) => { const [lo, hi] = lim(sel); setVal(Math.max(lo, Math.min(hi, cur(sel) + d))); send(false); };
    mpRange.addEventListener("input", () => { dragging = true; setVal(Number(mpRange.value)); });
    mpRange.addEventListener("change", () => { dragging = false; send(true); });
    // 점 숫자칸: 들어가면 그 모터를 고르고 글자를 전부 골라 둔다(바로 치면 바뀐다).
    // 나갈 때·Enter 때 보낸다. 범위 밖이면 경고창 없이 끝값으로 맞추고 잠깐 빨갛게(빨리 넣는 중에 창이 뜨면 흐름이 끊긴다)
    const ORDER = MDOT.map(([m]) => m);
    const commit = (m) => {
      const inp = ins[m], [lo, hi] = lim(m), raw = inp.value.trim();
      if (raw === "" || isNaN(Number(raw))) { inp.value = cur(m); return; }
      let v = Math.round(Number(raw));
      if (v < lo || v > hi) {
        v = Math.max(lo, Math.min(hi, v));
        dots[m].classList.remove("is-clamped"); void dots[m].offsetWidth; dots[m].classList.add("is-clamped");
      }
      inp.value = v;
      if (v !== cur(m) || $(`#m${m}_value`).val() === "") {
        store(m, v); if (m === sel) mpRange.value = v;
        socket.emit("set_motor", { idx: m, pos: v });
      }
    };
    const focusDot = (m) => { const i = ins[m]; i.focus(); i.select(); };
    if (use3d) {
      view3d = window.PiboMotion3D.mount(st3, {
        value: (m) => cur(m),
        status: (k) => { const e = st3.querySelector(".m3stage__msg"); if (k) e.dataset.key = k; else delete e.dataset.key; e.textContent = k ? t(k) : ""; e.hidden = !k; },
      });
      if (!view3d) st3.querySelector(".m3stage__msg").hidden = false;
      st3.querySelectorAll(".m3views > button").forEach((b) => b.addEventListener("click", () => view3d && view3d.view(b.dataset.view)));
    }
    MDOT.forEach(([m]) => {
      const inp = ins[m];
      // 눌러서 들어올 때 마우스를 떼는 순간 커서가 찍혀 '전부 고름' 이 풀리므로, 들어온 직후 한 번은 mouseup 을 막는다
      let justFocused = false;
      inp.addEventListener("focus", () => { select(m); inp.select(); justFocused = true; setTimeout(() => { justFocused = false; }, 400); });
      inp.addEventListener("mouseup", (e) => { if (justFocused) { e.preventDefault(); justFocused = false; } });
      inp.addEventListener("blur", () => commit(m));
      inp.addEventListener("keydown", (e) => {
        if (e.isComposing) return;
        const i = ORDER.indexOf(m);
        if (e.key === "Enter") {
          e.preventDefault(); commit(m);
          if (e.shiftKey) focusDot(ORDER[(i + ORDER.length - 1) % ORDER.length]);
          else if (i === ORDER.length - 1) addBt.focus();      // 마지막 모터 다음은 [추가·수정] — Enter 한 번 더 누르면 표에 넣는다
          else focusDot(ORDER[i + 1]);
        } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
          e.preventDefault(); commit(m);
          nudge((e.key === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 5 : 1));
          inp.value = cur(m); inp.select();
        } else if (e.key === "Escape") {
          e.preventDefault(); inp.value = cur(m); inp.blur();
        }
      });
      inp.addEventListener("wheel", (e) => { if (document.activeElement === inp) e.preventDefault(); }, { passive: false });   // 휠로 값이 몰래 바뀌지 않게
    });
    // 표 클릭·원래자세·불러오기 등이 숨긴 칸 값을 바꾸면 따라간다(이벤트 없이 .val() 로 바꾸는 코드가 많다)
    let last = "";
    setInterval(() => {
      if (document.getElementById("article_motion").offsetParent === null) return;
      const now = MDOT.map(([m]) => $(`#m${m}_value`).val()).join(",");
      if (now !== last) { last = now; paint(); }
      markChip();
    }, 300);

    /* ── 표에 추가(260928) ─────────────────────────────────────────────
       '모션 하나 만드는 데 오래 걸린다'는 의견으로 시간을 매번 적지 않게 했다: 표가 바뀔 때마다 시간 칸이
       '마지막 줄 + 0.5초' 로 채워진다. 나머지는 원래 도구 규칙 그대로(줄을 누르면 그 자세·시간을 불러오고,
       같은 시간이면 그 줄을 바꾼다 → 버튼 이름 [추가·수정]).
       자리: 시간·[추가·수정] 은 조작 패널 맨 아래(각도를 맞추고 바로 아래에서 누른다),
       [이 줄 지우기] 는 표 쪽 버튼 줄(표를 다루는 버튼이라 [표 비우기] 옆).
       ※ 따로 상자(왼쪽 아랫줄 140px)로 두었더니 내용은 한 줄인데 상자만 커서 뺐다(260928).
         간격 고르기·[끝에 붙이기]·이름이 바뀌는 버튼·[팔·손 좌우 같이] 도 '더 헷갈린다'는 의견으로 뺐다 */
    const STEP_MS = 500;
    /* 배치(v2, 901px 이상, pibo-ui.css 의 '줄 맞춤'): 두 카드 같은 폭·같은 높이.
         왼쪽   [원래자세 · 키 안내] / 사진 + 조작 패널(아래에 시간·추가·수정)
         오른쪽 [반복 · 실행 · 정지 · (이 줄 지우기) · 표 비우기] / 표 / 저장 칸 */
    const addBox = document.createElement("div"); addBox.className = "mpanel__add";
    addBox.innerHTML = `<div class="mpanel__time"><span data-key="time"></span><span id="ms_time_slot"></span></div>
      <span id="ms_add_slot"></span>`;
    const delBt = document.createElement("button");
    delBt.type = "button"; delBt.id = "ms_delete"; delBt.hidden = true;
    delBt.innerHTML = `<i class="fa-solid fa-delete-left"></i><span data-key="scene_delete"></span>`;   // [표 비우기](휴지통)와 다른 아이콘
    const clearBt = document.getElementById("init_frame_bt");
    clearBt.parentNode.insertBefore(delBt, clearBt);
    // [화면에서 재생](3D 만): 표를 로봇 없이 3D 로만 돌려 본다. [반복] 횟수를 따른다. 다시 누르면 멈춤
    if (use3d) {
      const p3 = document.createElement("button");
      p3.type = "button"; p3.id = "m3_play_bt"; p3.className = "btn-teal"; p3.dataset.tkey = "m3_play";   // 좁은 폭엔 아이콘만 — title
      p3.innerHTML = `<i class="fa-solid fa-cube"></i> <span data-key="m3_play"></span>`;   // 띄어쓰기 — [실행]·[정지] 와 같은 간격
      document.getElementById("stop_frame_bt").after(p3);
      const mark = (on) => {
        p3.querySelector("i").className = on ? "fa-solid fa-stop" : "fa-solid fa-cube";
        p3.querySelector("span").dataset.key = on ? "m3_play_stop" : "m3_play";
        p3.querySelector("span").textContent = t(p3.querySelector("span").dataset.key);
        p3.setAttribute("aria-pressed", on ? "true" : "false");
        p3.dataset.tkey = p3.querySelector("span").dataset.key; p3.title = t(p3.dataset.tkey); p3.setAttribute("aria-label", p3.title);
        if (window.piboFitBar) window.piboFitBar();   // '재생 멈추기' 가 더 길다
      };
      const cycles = () => Math.max(1, Math.min(20, Number(document.getElementById("play_cycle_val").value) || 1));
      p3.addEventListener("click", () => {
        if (!view3d || !view3d.ready()) return;
        if (view3d.playing() === "screen") { view3d.stop(); return; }
        if (!frameData.length) { alert_popup(t("m3_play_empty")); return; }
        mark(true);
        view3d.play(frameData, cycles(), () => mark(false), "screen");
      });
      /* [실행]: 로봇에 보내면서 3D 도 같은 시간표로 움직인다(261204, 사용자 — 전엔 [화면에서 재생]으로만 움직였다).
         로봇이 연결돼 있을 때만(아니면 로봇은 안 움직인다). [정지]면 지금 가고 있는 줄까지 그리고 멈춘다 */
      document.getElementById("play_frame_bt").addEventListener("click", () => {
        if (!view3d || !view3d.ready() || !robotOn || !frameData.length) return;
        mark(false);
        view3d.play(frameData, cycles(), null, "robot");
      });
      document.getElementById("stop_frame_bt").addEventListener("click", () => { if (view3d) view3d.stopRobot(); });
      // 로봇 자세를 바꾸는 단추를 누르면 [실행] 끝 자세 붙잡기를 놓는다
      document.getElementById("init_bt").addEventListener("click", () => { if (view3d) view3d.release(); });
      document.querySelector("#motor_table > tbody").addEventListener("click", () => { if (view3d) view3d.release(); });
    }
    const mhead = document.createElement("div"); mhead.className = "mhead";
    mhead.prepend(document.getElementById("init_bt"));
    mhead.appendChild(addBox);                         // [처음 자세] ······ 시간 [  ]초 [+ 추가·수정]
    sec.insertBefore(mhead, body);
    if (!use3d) {                                     // 키 안내는 그림 아래 한 줄(노트북만). 3D 화면엔 넣지 않는다(사용자 — 자리만 차지)
      const keys = document.createElement("div"); keys.className = "mhead__keys"; keys.dataset.key = "scene_keys";
      body.appendChild(keys);
    }
    const topRow = sec.querySelector(":scope > div:first-child");   // 예전 윗줄(시간·추가하기). 요소만 옮기고 숨긴다
    const timeIn = document.getElementById("m_time_val");
    addBox.querySelector("#ms_time_slot").append(timeIn, topRow.querySelector(".motion-unit"));
    const addBt = document.getElementById("add_frame_bt");
    addBox.querySelector("#ms_add_slot").replaceWith(addBt);
    topRow.style.display = "none";

    // 사진 크기: 가운데 줄 높이·폭에 맞춘다(그림 비율 840×1145). 점은 % 자리라 따라온다
    const fitStage = () => {
      if (use3d) return;
      if (window.innerWidth <= 900 || !body.clientHeight) { stage.style.width = ""; return; }
      const w = Math.min((body.clientHeight - 24) / 1.363, body.clientWidth - 60, 560);   // 아래 24px 는 키 안내 줄. 점·레인지 상자가 그림 밖으로 조금 나간다
      stage.style.width = `${Math.max(180, Math.floor(w))}px`;
      placeSlide();
    };
    if (window.ResizeObserver) new ResizeObserver(fitStage).observe(body);
    window.addEventListener("resize", fitStage);
    window.addEventListener("resize", () => requestAnimationFrame(placeSlide));   // 900px 이하에선 fitStage 가 일찍 끝난다
    addBt.querySelector("span").dataset.key = "add_or_edit";   // 같은 시간이면 그 줄을 바꾸므로 [추가·수정] (v1 은 [추가하기] 그대로)
    document.querySelector("#article_motion .motion-empty").dataset.key = "frames_empty_v2";
    const tr8 = () => {
      document.querySelectorAll("#article_motion [data-key]").forEach((e) => {
        const v = translations[e.dataset.key] && translations[e.dataset.key][lang];
        if (typeof v === "string") e.textContent = v;
      });
      document.querySelectorAll("#article_motion [data-tkey]").forEach((e) => { e.title = t(e.dataset.tkey); e.setAttribute("aria-label", e.title); });
      if (use3d) MDOT.forEach(([m]) => { dots[m].querySelector(".m3card__name").textContent = t(`motor_m${m}`).replace(/^M\d\s*/, ""); });
    };

    // 표 버튼 줄이 칸보다 넓으면 덜 쓰는 버튼부터 아이콘만(이름은 title) — 1단계 [이 줄 지우기]·[표 비우기], 2단계 [화면에서 재생], 3단계 [실행]·[정지], 4단계 '반복' 글자.
    // 영문·줄을 고른 때 최대 133px 넘쳤다(261215). 폭으로 정하지 않고 실제로 재서 언어·폭에 상관없이 맞춘다
    const bar = clearBt.parentNode;
    const fitBar = () => {
      const steps = ["is-tight1", "is-tight2", "is-tight3", "is-tight4"];
      bar.classList.remove(...steps);
      // 글자를 숨긴 버튼도 이름이 남게(title·aria-label) — [실행]·[정지] 는 3단계에서만 아이콘이 된다
      ["play_frame_bt", "stop_frame_bt"].forEach((id) => { const b = document.getElementById(id), sp = b && b.querySelector("span"); if (sp) { b.title = sp.textContent; b.setAttribute("aria-label", sp.textContent); } });
      if (window.innerWidth <= 900) return;
      for (const c of steps) { if (bar.scrollWidth <= bar.clientWidth + 1) break; bar.classList.add(c); }
    };
    if (window.ResizeObserver) new ResizeObserver(() => requestAnimationFrame(fitBar)).observe(bar);
    window.addEventListener("resize", () => requestAnimationFrame(fitBar));
    // 언어를 바꾸면 버튼 글자만 바뀌고 줄 폭은 그대로라 ResizeObserver 가 안 불린다 — 글자 바뀜과 글꼴 받기 끝도 본다
    new MutationObserver(() => requestAnimationFrame(fitBar)).observe(bar, { childList: true, characterData: true, subtree: true });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => requestAnimationFrame(fitBar));
    window.piboFitBar = fitBar;
    let frames = [];                                   // 표에 있는 줄의 시간(ms), 서버가 정렬해서 준다
    const timeMs = () => Math.round(Number(timeIn.value) * 1000);
    // 시간 칸이 표에 있는 줄과 같으면 그 줄을 표시하고 [이 줄 지우기] 를 보인다(줄을 누르면 그렇게 된다)
    const updateScene = () => {
      const ms = timeMs(), picked = frames.includes(ms);
      delBt.title = t("scene_delete");                // 좁은 폭에선 아이콘만 보인다
      clearBt.title = t("clear_frames");
      addBt.title = t("add_or_edit_tip");
      delBt.hidden = !picked;
      fitBar();
      document.querySelectorAll("#motor_table > tbody > tr").forEach((tr, i) => tr.toggleAttribute("data-sel", picked && frames[i] === ms));
    };
    let frameData = [], tableWas = null;
    window.afterMotionTable = (data) => {
      frameData = data.map((f) => ({ seq: Math.round(Number(f.seq)), d: f.d.slice() }));
      frames = data.map((f) => Math.round(Number(f.seq)));
      window.motionFrameCount = frames.length;   // 떠나기 전에 묻기(아래 motionUnsaved)
      // 다른 칸에 갔다 온 것뿐이면(표가 그대로) 적어 둔 시간을 지우지 않는다(261222)
      const same = window.motionBack && JSON.stringify(data) === tableWas;
      window.motionBack = false; tableWas = JSON.stringify(data);
      if (same) { updateScene(); return; }
      timeIn.value = frames.length ? (frames[frames.length - 1] + STEP_MS) / 1000 : 0;
      timeIn.classList.remove("is-bumped"); void timeIn.offsetWidth; timeIn.classList.add("is-bumped");
      updateScene();
    };
    timeIn.addEventListener("input", updateScene);
    timeIn.addEventListener("change", updateScene);
    document.querySelector("#motor_table > tbody").addEventListener("click", updateScene);   // 줄 클릭(jQuery)이 시간을 먼저 바꾼다
    delBt.addEventListener("click", async () => {
      const ms = timeMs();
      if (!frames.includes(ms)) return;
      if (await confirm_popup(t("confirm_frame_delete", ms / 1000), { danger: true })) socket.emit("delete_frame", ms), window.motionDirty = true;
    });

    // 키보드(노트북, 점 숫자칸 밖): ← → 모터 고르기(그 점 숫자칸으로 들어감), ↑ ↓ 1°(Shift 5°), Enter [추가·수정].
    // 점 숫자칸 안의 키는 위 commit 쪽이 맡는다. 다른 입력칸·팝업에 있을 때는 건드리지 않는다
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
      if (document.getElementById("article_motion").offsetParent === null) return;
      if (["alertPopup", "confirmPopup", "promptPopup"].some((id) => { const p = document.getElementById(id); return p && p.style.display !== "none"; })) return;
      const tg = e.target, tag = tg.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tg.isContentEditable) return;
      if (tag === "BUTTON" && !tg.closest(".mstage, .mhead, .m3")) return;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        const i = ORDER.indexOf(sel);
        focusDot(ORDER[(i + (e.key === "ArrowRight" ? 1 : ORDER.length - 1)) % ORDER.length]);
      } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        nudge((e.key === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 5 : 1));
      } else if (e.key === "Enter") {
        addBt.click();
      } else return;
      e.preventDefault();
    });

    /* ── 저장 칸(내 동작): 표 아래 한 덩어리로 모은다. 저장된 이름은 칩 — 누르면 이름 칸에 들어가고
       [불러오기]·[삭제하기] 가 그 이름에 쓰인다. 두 번 누르면 바로 [불러오기] */
    const rec = document.querySelector("#article_motion .motion-record");
    const nameWrap = rec.querySelector(".motion-name-wrap"), pathBox = rec.querySelector(".motion-path");
    const nameIn = document.getElementById("motion_name_val");
    const lib = document.createElement("div"); lib.className = "mlib";
    const head = document.createElement("div"); head.className = "mlib__head";
    const libTools = document.createElement("div"); libTools.className = "mlib__tools";
    libTools.append(document.getElementById("export_motion_bt"), nameWrap.querySelector('label[for="v_import_motion"]'),
                    nameWrap.querySelector(".filebox"), document.getElementById("reset_motion_bt"));
    const libTitle = pathBox.querySelector(".motion-saved-title");
    libTitle.title = document.getElementById("motion-path-disabled").value;    // ~/mymotion.json
    libTools.prepend(pathBox.querySelector(".motion-samples"));               // [예제 동작 ▾] — 표 위로 뜨는 목록
    head.append(libTitle, libTools);
    const chips = document.createElement("div"); chips.className = "mlib__chips"; chips.id = "mlib_chips";
    lib.append(head, nameWrap, chips);
    rec.parentNode.appendChild(lib);
    Array.from(nameWrap.childNodes).forEach((n) => { if (n.nodeType === 3) n.remove(); });   // ':' 글자
    nameWrap.querySelectorAll(".pb-sep").forEach((n) => n.remove());
    const markChip = () => {
      const v = nameIn.value.trim();
      chips.querySelectorAll(".mchip").forEach((c) => c.setAttribute("aria-pressed", c.dataset.name === v ? "true" : "false"));
    };
    window.afterMotionRecord = (names) => {
      chips.replaceChildren();
      if (!names.length) {
        const e = document.createElement("span"); e.className = "mlib__empty"; e.dataset.key = "saved_empty"; e.textContent = t("saved_empty");
        chips.appendChild(e); return;
      }
      names.forEach((n) => {
        const c = document.createElement("button");
        c.type = "button"; c.className = "mchip"; c.dataset.name = n; c.textContent = n;
        c.addEventListener("click", () => { nameIn.value = n; markChip(); });
        c.addEventListener("dblclick", () => { nameIn.value = n; markChip(); document.getElementById("load_motion_bt").click(); });
        chips.appendChild(c);
      });
      markChip();
    };
    nameIn.addEventListener("input", markChip);
    window.afterMotionRecord([]);

    const nameHint = () => {
      nameIn.placeholder = t("motion_name"); nameIn.setAttribute("aria-label", t("motion_name"));
      libTools.querySelectorAll("[data-key]").forEach((e) => e.parentNode.title = t(e.dataset.key));   // 좁은 폭엔 아이콘만 보인다
    };
    nameHint();
    window.refreshMotorPanel = () => { paint(); tr8(); updateScene(); nameHint(); };
    tr8(); updateScene();
    paint();
  }

  $("#m_time_val").on("focusout keydown", async function (evt) {
    if (
      evt.type == "focusout" ||
      (evt.type == "keydown" && evt.keyCode == 13)
    ) {
      let pos = Number($(this).val());
      let min = Number($(this).attr("min"));
      let max = Number($(this).attr("max"));

      if (isNaN(pos) || pos < min || pos > max) {
        $(this).val(0);
        await alert_popup(translations["range_warn"][lang](min, max));
      }
    }
  });

  $("#init_bt").on("click", function () {
    for (let i = 0; i < 10; i++) {
      $("#m" + i + "_value").val(motor_default[i]);
      $("#m" + i + "_range").val(motor_default[i]);
    }
    socket.emit("set_motors", { pos_lst: motor_default });
  });

  // 저장 버튼
  $("#add_frame_bt").on("click", function () {
    socket.emit("add_frame", Math.round($("#m_time_val").val() * 1000)); window.motionDirty = true;
  });

  socket.on("disp_motion", function (datas) {
    if (datas.error) { alert_popup(t(datas.error)); window.motionDirty = true; }   // 저장하지 못함(261222)
    // 모터 값 로드
    if ("pos" in datas) {
      let data = datas["pos"];
      for (let i = 0; i < 10; i++) {
        let tval = "#m" + i + "_value";
        let trange = "#m" + i + "_range";
        $(tval).val(data[i]);
        $(trange).val(data[i]);
      }
    }

    // json 로드
    if ("record" in datas) {
      let res = [];
      for(name in datas["record"]) {
        res.push(name);
      }
      $('#motor_record').text(res.join(', '));
      if (window.afterMotionRecord) window.afterMotionRecord(res);
    }

    // 테이블 로드
    if ("table" in datas) {
      let data = datas["table"];

      for (let i = 0; i < data.length; i++) {
        if (i != 0)
          for (let j = 0; j < 10; j++) {
            data[i].d[j] =
              data[i].d[j] == 999 ? data[i - 1].d[j] : data[i].d[j];
          }
      }

      $("#motor_table > tbody").empty();
      for (let i = 0; i < data.length; i++) {
        $("#motor_table > tbody").append(
          $("<tr>").attr("data-seq", data[i].seq)   // 줄 시간(ms) — 지우기는 이 값을 쓴다(261216: 글자를 띄어쓰기로 잘라 한국어 '2초' 에서 NaN 이 갔다)
            .append(
              $("<td>").append(data[i].seq / 1000 + t("sec")),
              $("<td>").append(data[i].d[0]),
              $("<td>").append(data[i].d[1]),
              $("<td>").append(data[i].d[2]),
              $("<td>").append(data[i].d[3]),
              $("<td>").append(data[i].d[4]),
              $("<td>").append(data[i].d[5]),
              $("<td>").append(data[i].d[6]),
              $("<td>").append(data[i].d[7]),
              $("<td>").append(data[i].d[8]),
              $("<td>").append(data[i].d[9])
            )
            .hover(
              function () {
                $(this).animate({ opacity: "0.5" }, 100);
              },
              function () {
                $(this).animate({ opacity: "1" }, 100);
              }
            )
            .click(function () {
              let pos_lst = [];
              let lst = $(this).children();
              lst.each((idx) => {
                if (idx == 0) {
                  $("#m_time_val").val(
                    parseFloat(lst.eq(idx).text())
                  );
                  return;
                } else {
                  let val = Number(lst.eq(idx).text());
                  $("#m" + (idx - 1) + "_value").val(val);
                  $("#m" + (idx - 1) + "_range").val(val);
                  pos_lst[idx - 1] = val;
                }
              });

              socket.emit("set_motors", { pos_lst: pos_lst });
            })
            .dblclick(async function () {
              let seq = Number($(this).attr("data-seq")), tv = seq / 1000;
              if (await confirm_popup(t("confirm_frame_delete", tv), { danger: true })) {
                socket.emit("delete_frame", seq); window.motionDirty = true;
                $(this).remove();
              }
            })
        );
      }
      if (window.afterMotionTable) window.afterMotionTable(data);
    }
  });

  $("#export_motion_bt").on("click", function() {
    const name = $("#motion_name_val").val();
    downloadOrAlert(`/export_motion/${name == "" ? "all" : encodeURIComponent(name)}`, `${name == "" ? "all" : name}.json`);
  });

  $("#v_import_motion").on("change", (e) => {
    let formData = new FormData();
    formData.append("data", $("#v_import_motion")[0].files[0]);
    $("#v_import_motion").val("");
    $.ajax({
      url: `/import_motion`,
      type: "post",
      data: formData,
      contentType: false,
      processData: false,
    }).always( async (xhr, status) => {
      if (status == "success") {
        await alert_popup(translations["file_ok"][lang]);
      } else {
        // 서버는 문구 키(motion_file_invalid 등)를 보낸다(261027)
        const r = (xhr.responseJSON || {}).result;
        await alert_popup(r ? `${t("file_error")}\n${t(r)}` : t("file_error"));
        $("#v_import_motion").val("");
      }
    });
  });

  // 테이블 초기화
  $("#init_frame_bt").on("click", async function () {
    if (await confirm_popup(t("confirm_clear_frames"), { danger: "clear" })) {
      socket.emit("init_frame");
      $("#motor_table > tbody").empty();
    }
  });

  // 동작 재생
  /* 도는 동안(261222): [정지] 가 빨강·[실행] 은 흐리게(코딩과 같게), 지금 가는 줄을 표에 표시한다. 서버는 끝을 알려 주지 않으므로
     라이브러리(Motion.set_motion_raw)와 같은 시간표로 센다 — 1초 준비 + 표 마지막 시간 × 반복. 로봇이 연결돼 있을 때만 */
  let runT = 0;
  function motionRun(cycles) {
    clearInterval(runT); runT = 0;
    const bar = document.getElementById("play_frame_bt").parentNode, play = document.getElementById("play_frame_bt");
    const rows = () => document.querySelectorAll("#motor_table > tbody > tr");
    const mark = (i) => rows().forEach((r, k) => r.classList.toggle("is-now", k === i));
    const seqs = [...rows()].map((r) => Number(r.dataset.seq));
    const on = cycles > 0 && robotOn && seqs.length > 0;
    bar.classList.toggle("is-running", on); play.disabled = on; mark(-1);
    if (!on) return;
    const span = seqs[seqs.length - 1], total = 1000 + span * cycles, t0 = performance.now(), hasZero = seqs[0] === 0;
    const tick = () => {
      const ms = performance.now() - t0;
      if (ms >= total) { motionRun(0); return; }
      if (ms < 1000 || span <= 0) { mark(hasZero ? 0 : -1); return; }
      const m = (ms - 1000) % span;
      mark(seqs.findIndex((q) => q > m));
    };
    tick(); runT = setInterval(tick, 100);
  }
  $("#play_frame_bt").on("click", async function () {
    if ($("#motor_table > tbody").text()) {
      let cycle = $("#play_cycle_val").val();
      socket.emit("play_frame", cycle);
      motionRun(Number(cycle));
    } else {
      await alert_popup(translations["motion_empty"][lang]);
    }
  });

  $("#play_cycle_val").on("focusout keydown", async function (evt) {
    if (
      evt.type == "focusout" ||
      (evt.type == "keydown" && evt.keyCode == 13)
    ) {
      let val = Number($(this).val());
      let min = Number($(this).attr("min"));
      let max = Number($(this).attr("max"));

      if (!Number.isInteger(val) || val < min || val > max) {
        await alert_popup(translations["range_warn"][lang](min, max));
        $(this).val(1);
      }
    }
  });

  // 동작 정지
  $("#stop_frame_bt").on("click", function () {
    socket.emit("stop_frame");
    motionRun(0);
  });

  // 모션 추가
  $("#add_motion_bt").on("click", async function () {
    let motionName = $("#motion_name_val").val().trim();

    if (motionName == "") {
      await alert_popup(translations["motion_name_empty"][lang]);
      return;
    }  
    if (await confirm_popup(translations["confirm_motion_register"][lang](motionName))) {
      socket.emit("add_motion", motionName); window.motionDirty = false;
      $("#motion_name_val").val("");
    }
  });

  // 모션 불러오기
  $("#load_motion_bt").on("click", async function () {
    let motionName = $("#motion_name_val").val().trim();

    if (motionName == "") {
      await alert_popup(translations["motion_name_empty"][lang]);
      return;
    }

    if (await confirm_popup(translations["confirm_motion_load"][lang](motionName))) {
      socket.emit("load_motion", motionName); window.motionDirty = false;
      $("#motion_name_val").val("");
    }
  });

  const sample_motions = [
   'left', 'left_half', 'right', 'right_half', 'forward1', 'backward1', 'step1', 'cheer1', 'cheer2', 'wave1', 'think1', 'wake_up3', 'yes_h', 'no_h', 'head_h', 'spin_h', 'clapping1', 'handshaking', 'greeting', 'hand1', 'foot1', 'speak1', 'speak2', 'welcome', 'dance1', 'dance2', 'dance3', 'dance4', 'dance5'
  ];

  // 예제 이름은 지금 언어로(261130). 누르면 보내는 값은 동작 이름(data-motion) 그대로
  const SAMPLE_NAMES = {
    left: ['왼쪽으로 돌기', 'Turn left'], left_half: ['왼쪽으로 조금', 'Turn left a bit'],
    right: ['오른쪽으로 돌기', 'Turn right'], right_half: ['오른쪽으로 조금', 'Turn right a bit'],
    forward1: ['앞으로', 'Forward'], backward1: ['뒤로', 'Back'], step1: ['제자리 걸음', 'Step in place'],
    cheer1: ['만세 1', 'Hooray 1'], cheer2: ['만세 2', 'Hooray 2'], wave1: ['물결', 'Wave'],
    think1: ['음…', 'Think'], wake_up3: ['기지개', 'Wake up'], yes_h: ['끄덕', 'Nod'], no_h: ['도리도리', 'Shake head'],
    head_h: ['고개 돌리기', 'Turn head'], spin_h: ['빙글', 'Spin'], clapping1: ['박수', 'Clap'],
    handshaking: ['악수', 'Handshake'], greeting: ['인사', 'Hello'], hand1: ['손 동작', 'Hands'], foot1: ['발 동작', 'Feet'],
    speak1: ['말하기 1', 'Talk 1'], speak2: ['말하기 2', 'Talk 2'], welcome: ['환영', 'Welcome'],
    dance1: ['춤 1', 'Dance 1'], dance2: ['춤 2', 'Dance 2'], dance3: ['춤 3', 'Dance 3'], dance4: ['춤 4', 'Dance 4'], dance5: ['춤 5', 'Dance 5']
  };
  const sampleName = (e) => { const n = SAMPLE_NAMES[e]; return n ? n[lang === 'en' ? 1 : 0] : e; };
  const drawSamples = () => {
    $('#motion_samples').html(sample_motions.map((e) =>
      `<a id="motion_${e}_bt" data-motion="${e}" title="${e}" style="color:#df7e3d;cursor:pointer">${sampleName(e)}</a>`).join(', '));
  };
  drawSamples();

  // v2: 예제 알약은 [예제 동작 N개 ▾] 를 누르면 저장 칸 위로 뜬다. 바깥을 누르거나 하나 고르면 닫힌다
  const samplesBox = document.querySelector(".motion-samples");
  const samplesToggle = document.getElementById("motion_samples_toggle");
  const setSamplesOpen = (open) => {
    if (open) samplesBox.setAttribute("data-open", ""); else samplesBox.removeAttribute("data-open");
    samplesToggle.setAttribute("aria-expanded", open ? "true" : "false");
  };
  window.updateSamplesToggle = () => { $("#motion_samples_toggle_txt").text(t("samples_toggle", sample_motions.length)); drawSamples(); };
  setSamplesOpen(false);
  window.updateSamplesToggle();
  samplesToggle.addEventListener("click", () => setSamplesOpen(!samplesBox.hasAttribute("data-open")));
  document.addEventListener("click", (e) => { if (!samplesBox.contains(e.target)) setSamplesOpen(false); });
  $("#motion_samples").on("click", "a", () => setSamplesOpen(false));

  $("#motion_samples").on("click", "a[data-motion]", function () { socket.emit("load_motion", this.dataset.motion); window.motionDirty = false; });

  // 모션 삭제
  $("#delete_motion_bt").on("click", async function () {
    let motionName = $("#motion_name_val").val().trim();

    if (motionName == "") {
      await alert_popup(translations["motion_name_empty"][lang]);
      return;
    }
    if (await confirm_popup(translations["confirm_motion_delete"][lang](motionName), { danger: true })) {
      socket.emit("delete_motion", motionName);
      $("#motion_name_val").val("");
    }
  });

  // 모션 삭제
  $("#reset_motion_bt").on("click", async function () {
    if (await confirm_popup(translations["confirm_motion_delete_all"][lang], { danger: true })) socket.emit("reset_motion");
  });
};

const getSpeech = (socket) => {
  // 예전 서버 TTS 시절 30자였다. 지금 합성(mtts.py)은 긴 글을 한국어 120자·영어 300자 단위로 나눠 만든다(260929).
  // 길수록 합성이 오래 걸린다 — 파이보에서 200자에 몇 초인지는 확인 필요
  const max_tts_length = 200;

  // 목소리: v2 화면은 select 대신 타일(select 값은 그대로 맞춘다 — v1 은 select). PiBrain 도구와 같은 10가지 + espeak
  const voiceSel = document.querySelector("select[name=s_voice_type]");
  if (window.PiboArt) document.getElementById("s_robot_art").innerHTML = PiboArt.svg("hello");   // 들은 말을 말풍선으로(261222)
  const voiceTiles = document.getElementById("s_voice_tiles");
  voiceSel.parentNode.appendChild(voiceTiles);   // [음성종류] 이름표 옆으로(select 자리)
  const showVoice = () => voiceTiles.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === voiceSel.value ? "true" : "false"));
  Array.from(voiceSel.options).forEach((o) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "s-voice"; b.dataset.v = o.value;
    const icon = o.value === "espeak" ? "robot" : (o.value[0] === "f" ? "person-dress" : "person");
    if (o.value !== "espeak") {
      b.dataset.n = o.value[1];
      if (o.value[1] === "1") { const h = document.createElement("span"); h.className = "s-voice__h"; h.dataset.key = o.value[0] === "m" ? "voice_male" : "voice_female"; voiceTiles.appendChild(h); }   // 줄 이름
    }
    b.innerHTML = `<i class="fa-solid fa-${icon}"></i><span data-key="${o.dataset.key}"></span>`;
    b.addEventListener("click", () => { voiceSel.value = o.value; showVoice(); });
    voiceTiles.appendChild(b);
  });
  // 처음 고른 목소리는 기본 목소리(대문 [설정], 261215). 여기서 바꾸면 이 화면에서는 바꾼 목소리
  if (window.PiboUI && PiboUI.defaultVoice) PiboUI.defaultVoice().then((v) => { voiceSel.value = v; showVoice(); });
  voiceSel.addEventListener("change", showVoice);
  showVoice();

  const ttsStatus = document.getElementById("s_tts_status");
  // kind 'speak' 이면 앞에 이퀄라이저 막대(pibo-ui.css '움직임' 10)를 붙인다 — 말하는 중 표시일 뿐 실제 소리 크기가 아니다
  const setTtsStatus = (text, kind) => {
    ttsStatus.textContent = text;
    if (kind === "speak") ttsStatus.insertAdjacentHTML("afterbegin", '<span class="pb-eq" aria-hidden="true"><i></i><i></i><i></i><i></i></span>');
    ttsStatus.dataset.kind = kind === "speak" ? "" : (kind || "");
  };
  socket.on("tts_status", (d) => {
    if (d && d.stopped) setTtsStatus(t("tts_stopped"));
    else if (d && d.ok) setTtsStatus(t("tts_done"), "ok");
    else setTtsStatus(t("tts_error", t((d && d.error) || "")), "err");   // 서버는 문구 키(tts_err_voice) 또는 오류 글을 보낸다
  });
  $("#s_tts_stop_bt").on("click", () => socket.emit("tts_stop"));
  // 목소리 모델은 음성 탭을 열 때 서버가 미리 올린다(handleMenu → voice_warm). 처음 한 번 몇 초 걸린다
  let voicePrev = "", ttsPending = false;
  socket.on("tts_status", () => { ttsPending = false; });
  socket.on("voice_state", (st) => {
    if (st === "loading") setTtsStatus(t("voice_loading"), "load");
    else if (st === "ready" && voicePrev === "loading") setTtsStatus(ttsPending ? t("tts_speaking") : t("voice_ready"), ttsPending ? "speak" : "ok");
    else if (st === "error" && voicePrev === "loading") setTtsStatus(t("voice_error"), "err");
    voicePrev = st;
  });
  async function speak() {
    let string = $("#s_tts_val").val().replace(/\s+/g, " ").trim();   // 여러 줄 칸이라 줄바꿈은 띄어쓰기로
    if (string == "") {
      await alert_popup(translations["text_empty"][lang]);
      return;
    }
    if (string.length > max_tts_length) {
      await alert_popup(translations["text_size_limit"][lang](max_tts_length));
      return;
    }
    setTtsStatus(t("tts_speaking"), "speak"); ttsPending = true;
    socket.emit("tts", {
      text: string,
      voice_type: $("select[name=s_voice_type]").val(),
    });   // 소리 크기는 서버가 대문 [설정] 기본 소리 크기로(261204 — 도구 안 막대는 뺐다)
  }
  $("#s_tts_bt").on("click", speak);
  // Enter 로 말하기(Shift+Enter 는 줄바꿈). 한글 입력기 조합 중의 Enter 는 넘긴다
  $("#s_tts_val").on("keydown", function (evt) {
    if (evt.key === "Enter" && !evt.shiftKey && !evt.originalEvent.isComposing) {
      evt.preventDefault();
      speak();
    }
  });
  // 남은 글자 수 (200자 제한)
  const ttsCount = () => $("#s_tts_count").text(`${$("#s_tts_val").val().length} / ${max_tts_length}`)
    .toggleClass("s-count--full", $("#s_tts_val").val().length >= max_tts_length);
  $("#s_tts_val").on("input", ttsCount);
  ttsCount();


  // 개발자 스타일(261222, 사용자 승인 시안): 값 입력 칸처럼 · 파형 · 같은 일을 하는 코드(키트 devSpeech). 목소리는 목록에서 고른다
  if (window.PiboUI && PiboUI.isDev()) {
    const art = document.getElementById("article_speech");
    art.classList.add("is-dev");
    const vol = document.createElement("div");
    vol.className = "speech-input-group s-vol-row"; vol.innerHTML = '<span class="sd-l">volume</span><output></output>';
    document.querySelector("#article_speech .s-btn-row").before(vol);
    const dv = PiboUI.devSpeech({ root: art, text: () => $("#s_tts_val").val(), voice: () => voiceSel.value, mic: () => true,
      volume: (v) => { vol.lastChild.textContent = `${v} (${t("vol_default")})`; } });
    const names = () => { voiceSel.setAttribute("aria-label", t("voice_type")); Array.from(voiceSel.options).forEach((o) => { if (o.value !== "espeak") o.textContent = `${o.value} · ${t(o.dataset.key)}`; }); };   // piBrain 도구와 같게 'f1 · 여성 1'
    names();
    $("#s_tts_val").on("input", dv.code);
    voiceSel.addEventListener("change", dv.code);
    if (PiboUI.defaultVoice) PiboUI.defaultVoice().then(() => setTimeout(dv.code, 0));
    socket.on("wave", dv.wave);
    document.getElementById("language").addEventListener("change", () => setTimeout(() => { names(); dv.draw(); }, 0));
    const st = { tts: "", stt: "" };
    const bar = () => ["tts", "stt"].forEach((k) => PiboUI.devBar(k, st[k] ? `${k} ${t("dev_st_" + st[k])}` : ""));
    socket.on("voice_state", (s) => { st.tts = s; bar(); });
    socket.on("stt_state", (s) => { st.stt = s; bar(); });
    socket.on("stt_result", (d) => { st.stt = d && d.ok ? "ready" : "error"; bar(); });
  }

  let micTimer = null;

  socket.on("mic", function (d) {
    $("#mic_status").text(d);
    micIndicatorStop();
    $("#stt_bt").prop("disabled", false);   // 녹음이 끝나면 [말해 보기] 를 다시 쓸 수 있다(같은 마이크)
  });

  /* 녹음 중 표시.
     막대는 "녹음이 돌고 있다"는 신호일 뿐 실제 마이크 레벨이 아니다. 녹음은
     로봇에서 Audio.record() 가 파일로 받아서 브라우저로 오는 오디오 스트림이
     없다. 마이크가 죽었는지는 이걸로 판단하면 안 되고, 녹음 후 재생으로 봐야
     한다. 아래 진행 막대는 실제 남은 시간을 그린다. */
  function micIndicator(seconds) {
    const wave = document.getElementById("mic_wave");
    const bars = wave.querySelectorAll("span");
    const prog = document.getElementById("mic_progress");
    const fill = prog.firstElementChild;

    micIndicatorStop();
    wave.hidden = false;
    prog.hidden = false;
    fill.style.width = "0%";

    const started = Date.now();
    const total = seconds * 1000;

    micTimer = setInterval(() => {
      const passed = Date.now() - started;
      fill.style.width = Math.min(100, (passed / total) * 100) + "%";
      bars.forEach((b, i) => {
        // 가운데가 높은 완만한 형태에 흔들림을 얹는다. 가만히 있는 것보다
        // 녹음 중임이 분명해진다.
        const center = 1 - Math.abs(i - (bars.length - 1) / 2) / bars.length;
        b.style.height = Math.round((12 + center * 55 * (0.35 + Math.random())) ) + "%";
      });
      if (passed >= total) micIndicatorStop();
    }, 100);
  }

  function micIndicatorStop() {
    if (micTimer) {
      clearInterval(micTimer);
      micTimer = null;
    }
    const wave = document.getElementById("mic_wave");
    const prog = document.getElementById("mic_progress");
    if (wave) wave.hidden = true;
    if (prog) prog.hidden = true;
  }

  $("#mic_bt").on("click", async function () {
    let tmictime = "#mic_time_val";
    let val = Number($(tmictime).val());
    let min = Number($(tmictime).attr("min"));
    let max = Number($(tmictime).attr("max"));

    if (isNaN(val) || val < min || val > max) {
      await alert_popup(translations["audio_input_error"][lang]);
      return;
    }

    $("#mic_status").html(`<i class='fa-solid fa-fade'>${t("recording")}</i>`);
    $("#stt_bt").prop("disabled", true);
    micIndicator(val);
    socket.emit("mic", { time: val });
  });

  $("#mic_replay_bt").on("click", function () {
    socket.emit("mic_replay", {});
  });

  // 음성 인식(261027) — [말해 보기] → 서버가 모델을 처음 한 번 올리고(stt_state loading) 듣는다(listening).
  // 말이 끝나면 stt_result. 녹음과 같은 마이크라 듣는 동안 [녹음] 도 잠근다
  const sttBt = document.getElementById("stt_bt");
  const sttToTts = document.getElementById("stt_to_tts_bt");
  const sttResult = document.getElementById("stt_result");
  const sttStatus = document.getElementById("stt_status");
  const setSttStatus = (text, kind) => {
    sttStatus.textContent = text;
    if (kind === "listen") sttStatus.insertAdjacentHTML("afterbegin", '<span class="pb-eq" aria-hidden="true"><i></i><i></i><i></i><i></i></span>');
    sttStatus.dataset.kind = kind === "listen" ? "load" : (kind || "");
  };
  const sttBusy = (on) => { sttBt.disabled = on; document.getElementById("mic_bt").disabled = on; };
  let sttText = "";
  sttBt.addEventListener("click", () => {
    sttBusy(true);
    setSttStatus(t("stt_listening"), "listen");
    socket.emit("stt", { time: 10 });
  });
  socket.on("stt_state", (st) => {
    if (st === "loading") setSttStatus(t("stt_loading"), "load");
    else if (st === "listening") setSttStatus(t("stt_listening"), "listen");
  });
  socket.on("stt_result", (d) => {
    sttBusy(false);
    if (!d || !d.ok) { setSttStatus(t((d && d.error) || "stt_error"), "err"); return; }
    sttText = d.text || "";
    if (!sttText) { setSttStatus(t("stt_none"), "err"); return; }
    sttResult.textContent = sttText;           // 안내 문구(span)를 들은 글자로 바꾼다
    sttResult.removeAttribute("data-empty");
    sttToTts.disabled = false;
    setSttStatus(t("stt_done"), "ok");
  });
  // 들은 말을 왼쪽 [말하기] 칸에 넣는다(200자까지) — 인식 → 합성을 바로 해 볼 수 있게
  sttToTts.addEventListener("click", () => {
    if (!sttText) return;
    $("#s_tts_val").val(sttText.slice(0, max_tts_length)).trigger("input").focus();
  });



};

/* [동작] v2 는 두 카드를 화면 높이(--motion-h)에 맞춘 세 줄 격자로 놓는다(pibo-ui.css '줄 맞춤').
   사진 크기는 index.js getMotions 의 fitStage 가 가운데 줄에 맞춘다. 900px 이하(태블릿 세로)는 위아래로 쌓는다 */
const fitRobot = () => {
  const sec = document.querySelector("#article_motion > .pibo-section");
  const pane = document.querySelector("main > div.content");
  if (!sec || !pane || !document.body.classList.contains("pb-v2")) return;
  const cs = getComputedStyle(pane);
  const avail = pane.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 8;
  document.getElementById("article_motion").style.setProperty("--motion-h", `${Math.floor(avail)}px`);
};
window.addEventListener("resize", fitRobot);
window.addEventListener("load", fitRobot);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitRobot);   // 글꼴이 바뀌면 높이도 바뀐다

// 탭이 가려지면(다른 탭·앱으로 전환, 태블릿 화면 꺼짐) 카메라 보내기를 멈추고, 돌아오면 지금 탭 기준으로 되살린다(260929).
// 서비스는 끄지 않는다(beforeunload 만 끈다 — CLAUDE.md '도구 서비스 수명'). 방치된 탭이 공유기 대역을 계속 쓰던 것
document.addEventListener("visibilitychange", () => {
  const menu = ($("nav button.menu-selected").attr("name") || "").split("_ds")[0];
  socket.emit("vision_sleep", !document.hidden && menu === "vision" ? "off" : "on");
});

const handleMenu = (name) => {
  if (name === "vision") {
    $("#v_tilt_range").val($("#m5_range").val());
    $("#v_pan_range").val($("#m4_range").val());
    $("#v_location").text(`${$("#m4_range").val()}, ${$("#m5_range").val()}`);
    socket.emit("disp_vision");
    socket.emit("cam_list");
  } else if (name === "motion") {
    window.motionBack = true;
    socket.emit("disp_motion");
  } else if (name === "speech") {
    socket.emit("voice_warm");   // 목소리 모델을 미리 올린다(이미 올라와 있으면 서버가 무시)
  }

  socket.emit("vision_sleep", name=="vision"?"off":"on");
  if (name != "motion") {
    socket.emit("set_motor", { idx: 0, pos: 0});
    socket.emit("set_motor", { idx: 6, pos: 0});
  }

  if (window.PiboDev) PiboDev.enter(name);   // [기기] 칸에 있는 동안만 센서를 읽는다(devpanel.js, 261216)
  $("h4#content_header").text(name.toUpperCase());
  $("nav").find("button").removeClass("menu-selected");
  $(`button[name=${name}]`).addClass("menu-selected");
  $("article").not(`#article_${name}`).hide("slide");
  $(`main>div.content`).removeClass("modal");
  $(`#article_${name}`).show("slide", () => { if (name === "motion") fitRobot(); });
  if (name === "motion") setTimeout(fitRobot, 0);
};

getVisions(socket);
getMotions(socket);
getSpeech(socket);

handleMenu("motion");
const menus = $("nav").find("button");
menus.each((idx) => {
  const element = menus.get(idx);
  const name = element.getAttribute("name");
  element.addEventListener("click", () => handleMenu(name));
});

// keepalive 가 없으면 언로드 중 브라우저가 요청을 취소한다. 이 한 옵션이 전부다.
// [동작] 표를 저장하지 않고 나가면 표가 사라진다(서버 메모리) — 떠나기 전에 묻는다(261215, 다른 앱과 같게).
// 물을 때는 실제로 떠날 때(pagehide) 끈다 — 확인창에서 [취소]하면 계속 쓰게
window.motionDirty = false;
const motionUnsaved = () => !!window.motionDirty && (window.motionFrameCount || 0) > 0;
if (window.PiboUI && PiboUI.setLeaveGuard) PiboUI.setLeaveGuard(motionUnsaved);
const stopTools = () => fetch(`http://${location.hostname}/tools?enable=off`, { method: 'GET', keepalive: true }).catch(() => {});
let askedLeave = false;
window.addEventListener('beforeunload', (e) => {
  askedLeave = !(window.PiboUI && PiboUI.leaveOk && PiboUI.leaveOk()) && motionUnsaved();
  if (!askedLeave) { stopTools(); return; }
  e.preventDefault(); e.returnValue = ''; return '';
});
window.addEventListener('pagehide', (e) => { if (askedLeave && !e.persisted) stopTools(); });

const setLanguage = (lang) => {
  const elements = document.querySelectorAll('[data-key]');
  elements.forEach(element => {
      const key = element.getAttribute('data-key');
      if (translations[key] && translations[key][lang]) {
          element.textContent = translations[key][lang];
      }
  });
  // 툴팁·접근성 이름도 번역한다(261028): data-title-key → title(+aria-label), data-aria-key → aria-label
  document.querySelectorAll('[data-title-key]').forEach(el => {
    const v = translations[el.getAttribute('data-title-key')];
    if (v && typeof v[lang] === 'string') { el.title = v[lang]; el.setAttribute('aria-label', v[lang]); }
  });
  document.querySelectorAll('[data-alt-key]').forEach(el => { const v = translations[el.getAttribute('data-alt-key')]; if (v) el.alt = v[lang]; });
  document.querySelectorAll('[data-aria-key]').forEach(el => {
    const v = translations[el.getAttribute('data-aria-key')];
    if (v && typeof v[lang] === 'string') el.setAttribute('aria-label', v[lang]);
  });
  document.querySelectorAll('[data-ph-key]').forEach(el => {   // 자리표시(261124)
    const v = translations[el.getAttribute('data-ph-key')];
    if (v && typeof v[lang] === 'string') el.placeholder = v[lang];
  });
  if (window.paintCams) window.paintCams();   // 카메라 고르기 목록(보드 카메라 이름이 언어를 따른다)
}

const language = document.getElementById("language");
language.value = lang;
setLanguage(lang);

localStorage.setItem("language", lang);
language.addEventListener("change", () => {
  lang = language.value;
  setLanguage(lang);
  setRobotState(onoffVal.dataset.state === 'on');
  if (window.refreshVisionResult) window.refreshVisionResult();
  if (window.updateSamplesToggle) window.updateSamplesToggle();
  if (window.refreshMotorPanel) window.refreshMotorPanel();
  if (window.refreshVisionState) window.refreshVisionState();
  if (window.refreshFace) window.refreshFace();
  localStorage.setItem("language", lang);
});


/* ==========================================================================
   연결 끊김 — 이 탭은 서비스가 꺼지면 소켓이 끊긴다. IDE 에서 다른 도구를 켜거나
   코드를 실행하면 서버가 이 서비스를 끄기 때문이다. 그때 배너로 알린다.
   ========================================================================== */
PiboUI.watchSocket(socket, {
  banner: () => ({
    text: PiboUI.text("svc_stopped"),
    kind: "warn",
    actions: [
      { label: PiboUI.text("restart"), primary: true, onClick: () => PiboUI.restartSelf("tools") },
      { label: PiboUI.text("home"), onClick: () => PiboUI.goHome() }
    ]
  })
});

