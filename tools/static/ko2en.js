const blang = (navigator.language || navigator.userLanguage).includes('ko')?'ko':'en';
let lang = localStorage.getItem("language")?localStorage.getItem("language"):blang;

// 도구 화면 문구. 261028: 말투·용어 정리(해요체, 동작·저장·지우기 …), 쓰지 않던 옛 키(시퀀스·OLED·눈 색 등) 정리.
// 새 키는 파일 끝에 붙인다(1·2행이 영문판 델타라 그 근처는 피한다)
const translations = {
  nav_tools_title: { ko: "도구",     en: "Tools" },
  nav_fullscreen:  { ko: "전체화면", en: "Full screen" },
  nav_motion:      { ko: "동작",     en: "Motion" },
  nav_vision:      { ko: "카메라",   en: "Camera" },
  nav_speech:      { ko: "음성",     en: "Speech" },
  sec:       { ko: "초", en: " s" },
  recording: { ko: "녹음 중…", en: "Recording…" },
  confirm:   { ko: "확인", en: "OK" },
  cancel:    { ko: "취소", en: "Cancel" },
  volume:    { ko: "음량", en: "Volume" },
  second:    { ko: "초",   en: "s" },
  record:    { ko: "녹음", en: "Record" },
  replay:    { ko: "다시 듣기", en: "Play again" },
  stop:      { ko: "정지", en: "Stop" },
  init_motors: { ko: "처음 자세", en: "Home pose" },
  time:        { ko: "시간", en: "Time" },
  add:         { ko: "추가", en: "Add" },
  play_cycle:  { ko: "반복", en: "Repeat" },
  execute:     { ko: "실행", en: "Run" },
  motion_name: { ko: "동작 이름", en: "Motion name" },
  register:    { ko: "저장", en: "Save" },
  load:        { ko: "불러오기", en: "Load" },
  remove:      { ko: "지우기", en: "Delete" },
  example:     { ko: "예제", en: "Examples" },
  camera:      { ko: "카메라", en: "Camera" },
  vision_use:       { ko: "비전 기능", en: "Vision features" },
  function_setting: { ko: "기능 고르기", en: "Choose a feature" },
  v_grayscale:            { ko: "흑백",         en: "Grayscale" },
  v_canny:                { ko: "윤곽선",       en: "Edges" },
  v_edgePreservingFilter: { ko: "흐리게",       en: "Soften" },
  v_cartoon:              { ko: "만화",         en: "Cartoon" },
  v_sketch_rgb:           { ko: "스케치 (컬러)", en: "Sketch (color)" },
  v_detail:               { ko: "선명하게",     en: "Sharpen" },
  v_qr:                   { ko: "QR 코드",      en: "QR code" },
  v_face:                 { ko: "얼굴 분석",    en: "Face analysis" },
  v_face_landmark:        { ko: "얼굴 방향·거리", en: "Face direction / distance" },   // 261203: 실제로 보여 주는 것(cm·방향)과 블록 이름에 맞춤
  v_object:               { ko: "사물 인식",    en: "Object detection" },
  v_hand:                 { ko: "손동작 인식",  en: "Hand gesture" },
  v_pose:                 { ko: "포즈 인식",    en: "Pose detection" },
  v_marker:               { ko: "마커 인식",    en: "Marker detection" },
  v_marker_length:        { ko: "마커 길이",    en: "Marker length" },
  save_image:      { ko: "사진 저장", en: "Save photo" },
  camera_position: { ko: "카메라 위치", en: "Camera position" },
  result:          { ko: "결과", en: "Result" },
  speak:           { ko: "말하기", en: "Speak" },
  voice_type:      { ko: "목소리", en: "Voice" },
  espeak:          { ko: "기계 목소리 (espeak)", en: "Robot voice (espeak)" },   // PiBrain 도구·IDE 블록과 같은 안내(261124)
  file_ok:    { ko: "파일을 올렸어요.", en: "File uploaded." },
  file_error: { ko: "파일을 올리지 못했어요.", en: "Could not upload the file." },
  range_warn: {
    ko: (min, max) => `${min}~${max} 사이의 값을 적어 주세요.`,
    en: (min, max) => `Enter a value between ${min} and ${max}.`
  },
  motion_empty:      { ko: "표가 비어 있어요. 먼저 자세를 표에 추가해 주세요.", en: "The table is empty. Add a pose to the table first." },
  motion_name_empty: { ko: "먼저 동작 이름을 적어 주세요.", en: "Enter a motion name first." },
  text_empty:        { ko: "말할 글자를 적어 주세요.", en: "Enter the text to speak." },
  text_size_limit: {
    ko: (max_limit) => `글자는 ${max_limit}자까지 쓸 수 있어요.`,
    en: (max_limit) => `You can enter up to ${max_limit} characters.`
  },
  audio_input_error: { ko: "녹음 시간은 1~30초로 적어 주세요.", en: "Enter a recording time from 1 to 30 s." },
  confirm_motion_delete: {
    ko: (name) => `"${name}" 동작을 지울까요?`,
    en: (name) => `Delete the motion "${name}"?`
  },
  confirm_motion_delete_all: { ko: "저장된 동작을 모두 지울까요?\n되돌릴 수 없어요.", en: "Delete all saved motions?\nThis cannot be undone." },
  confirm_motion_register: {
    ko: (name) => `"${name}" 이름으로 동작을 저장할까요?`,
    en: (name) => `Save the motion as "${name}"?`
  },
  confirm_motion_load: {
    ko: (name) => `"${name}" 동작을 불러올까요?`,
    en: (name) => `Load the motion "${name}"?`
  },
  text:   { ko: "말할 글자", en: "Text to speak" },
  import: { ko: "가져오기", en: "Import" },
  export: { ko: "내보내기", en: "Export" },
  // [동작] 화면 정리(260928)
  motor_m0: { ko: "M0 오른발",     en: "M0 Right foot" },
  motor_m1: { ko: "M1 오른다리",   en: "M1 Right leg" },
  motor_m2: { ko: "M2 오른팔",     en: "M2 Right arm" },
  motor_m3: { ko: "M3 오른손",     en: "M3 Right hand" },
  motor_m4: { ko: "M4 고개 좌우",  en: "M4 Head left/right" },
  motor_m5: { ko: "M5 고개 위아래", en: "M5 Head up/down" },
  motor_m6: { ko: "M6 왼발",       en: "M6 Left foot" },
  motor_m7: { ko: "M7 왼다리",     en: "M7 Left leg" },
  motor_m8: { ko: "M8 왼팔",       en: "M8 Left arm" },
  motor_m9: { ko: "M9 왼손",       en: "M9 Left hand" },
  clear_frames:       { ko: "표 비우기",        en: "Clear table" },
  remove_all_motions: { ko: "동작 모두 지우기", en: "Delete all motions" },
  saved_motions: { ko: "저장된 동작", en: "Saved motions" },
  robot_ready:   { ko: "로봇 연결됨",  en: "Robot connected" },
  robot_waiting: { ko: "로봇 준비 중…", en: "Loading robot…" },
  // [카메라]·[음성] 정리(260928)
  v_camera:       { ko: "카메라", en: "Camera" },
  camera_waiting: { ko: "카메라 화면을 기다리는 중…", en: "Waiting for the camera…" },
  // [음성] 목소리 10가지 — PiBrain 도구와 같다(SpeechOnDevice m1~m5 / f1~f5)
  voice_m1: { ko: "남성 1", en: "Male 1" },  voice_m2: { ko: "남성 2", en: "Male 2" },
  voice_m3: { ko: "남성 3", en: "Male 3" },  voice_m4: { ko: "남성 4", en: "Male 4" },
  voice_m5: { ko: "남성 5", en: "Male 5" },
  voice_f1: { ko: "여성 1", en: "Female 1" }, voice_f2: { ko: "여성 2", en: "Female 2" },
  voice_f3: { ko: "여성 3", en: "Female 3" }, voice_f4: { ko: "여성 4", en: "Female 4" },
  voice_f5: { ko: "여성 5", en: "Female 5" },
  tts_speaking: { ko: "말하는 중…", en: "Speaking…" },
  tts_done:     { ko: "다 말했어요", en: "Done" },
  tts_stopped:  { ko: "멈췄어요",   en: "Stopped" },
  tts_error:    { ko: (e) => `말하지 못했어요. ${e}`, en: (e) => `Could not speak. ${e}` },
  samples_toggle: { ko: (n) => `예제 동작 ${n}개`, en: (n) => `Sample motions (${n})` },
  // [동작] 표에 추가(260928)
  scene_delete: { ko: "이 줄 지우기", en: "Delete row" },
  add_or_edit:  { ko: "추가·수정", en: "Add or update" },
  add_or_edit_tip: { ko: "지금 자세를 이 시간에 넣어요. 표에 같은 시간이 있으면 그 줄을 고쳐요.", en: "Puts this pose at this time. If the table already has this time, that row is updated." },
  scene_keys:   { ko: "점 숫자에 바로 입력 · Enter 다음 모터 · ↑ ↓ 1° (Shift 5°)", en: "Type on the dots · Enter next motor · ↑ ↓ 1° (Shift 5°)" },
  frames_empty_v2: {
    ko: "표가 비어 있어요. 왼쪽에서 자세를 잡고 [추가·수정]을 누르세요.",
    en: "The table is empty. Pose the robot on the left and press [Add or update]."
  },
  confirm_frame_delete: { ko: (s) => `${s}초 줄을 지울까요?`, en: (s) => `Delete the row at ${s} s?` },
  // 준비 단계(260929): [로봇 연결됨] 뒤에 카메라 쪽을 이어서 올린다
  vs_camera:    { ko: "카메라 켜는 중…",        en: "Starting the camera…" },
  vs_detect:    { ko: "사물·손 인식 준비 중…",   en: "Loading object and hand recognition…" },
  vs_face:      { ko: "얼굴 인식 준비 중…",      en: "Loading face recognition…" },
  vs_ready:     { ko: "카메라 준비됐어요",      en: "Camera ready" },
  vs_error:     { ko: (e) => `카메라를 준비하지 못했어요. ${e}`, en: (e) => `Could not start the camera. ${e}` },
  vs_tile_wait: { ko: "준비 중", en: "Loading" },
  voice_loading:{ ko: "목소리 준비 중… (처음 한 번만 몇 초 걸려요)", en: "Loading voices… (a few seconds, first time only)" },
  voice_ready:  { ko: "목소리 준비됐어요", en: "Voices ready" },
  voice_error:  { ko: "목소리를 준비하지 못했어요.", en: "Could not load the voices." },
  saved_empty:  { ko: "아직 저장한 동작이 없어요.", en: "No saved motions yet." },
  // 동작 파일 가져오기(261027): 서버가 400 과 함께 이 키를 보낸다
  motion_file_invalid: { ko: "동작 파일이 아니거나 내용이 잘못됐어요.", en: "This is not a motion file, or its content is invalid." },
  not_ready:    { ko: "로봇이 아직 준비되지 않았어요.", en: "The robot is not ready yet." },
  // 261028 — 말투 정리 때 더한 키
  confirm_clear_frames: { ko: "표를 비울까요?", en: "Clear the table?" },
  tts_err_voice:      { ko: "쓸 수 없는 목소리예요.", en: "This voice is not available." },
  motion_export_none: { ko: "저장된 동작이 없어요.", en: "There are no saved motions." },
  motion_not_found:   { ko: "고른 동작이 없어요. 이름을 확인해 주세요.", en: "That motion does not exist. Check the name." },
  camera_not_ready:   { ko: "카메라가 아직 준비되지 않았어요.", en: "The camera is not ready yet." },
  download_failed:    { ko: "내려받지 못했어요.", en: "Could not download." },
  language:           { ko: "언어", en: "Language" },
  // 261027 — 음성 인식(도구 [음성] 듣기 카드)
  listen_title:   { ko: "듣기", en: "Listen" },
  stt_listen:     { ko: "말해 보기", en: "Try speaking" },
  stt_loading:    { ko: "음성 인식 준비 중… (처음 한 번 몇 초 걸려요)", en: "Loading speech recognition… (a few seconds the first time)" },
  stt_listening:  { ko: "듣는 중… 말해 보세요.", en: "Listening… say something." },
  stt_done:       { ko: "다 들었어요.", en: "Done." },
  stt_none:       { ko: "들은 말이 없어요. 조금 더 크게 말해 보세요.", en: "I didn't hear anything. Try speaking a little louder." },
  stt_error:      { ko: "음성 인식을 하지 못했어요.", en: "Could not recognize speech." },
  stt_result_ph:  { ko: "[말해 보기]를 누르고 말하면 여기에 글자로 나와요.", en: "Press [Try speaking] and talk. Your words show up here." },
  stt_to_tts:     { ko: "말할 글자로 넣기", en: "Use as text to speak" },
  stt_title:      { ko: "받아쓰기", en: "Speech to text" },
  // 261113 — 도구 [카메라] 얼굴 구분 타일
  v_face_id:          { ko: "얼굴 구분", en: "Face ID" },
  face_name_ph:       { ko: "이름 (최대 20자)", en: "Name (up to 20 characters)" },
  face_train:         { ko: "등록", en: "Register" },
  face_list:          { ko: "등록한 얼굴", en: "Registered faces" },
  face_export:        { ko: "내보내기", en: "Export" },
  face_import:        { ko: "가져오기", en: "Import" },
  face_clear:         { ko: "모두 지우기", en: "Delete all" },
  face_empty:         { ko: "아직 등록한 얼굴이 없어요.", en: "No faces registered yet." },
  face_count:         { ko: (n) => `${n}장`, en: (n) => (n === 1 ? "1 photo" : `${n} photos`) },
  face_delete:        { ko: (n) => `${n} 지우기`, en: (n) => `Delete ${n}` },
  face_note:          { ko: "카메라에 얼굴을 한 명씩 보이고 [등록]을 누르세요. 한 사람을 각도를 바꿔 3~5장 등록하면 더 잘 알아봐요. 숫자(오차도)는 낮을수록 닮았고, [기준]보다 낮으면 같은 사람으로 봐요(처음 0.4). 기준을 낮추면 엄격해져서 같은 사람도 '?'가 되기 쉽고, 올리면 느슨해져서 다른 사람을 잘못 알아보기 쉬워요. 얼굴 정보는 로봇의 code/facedb에 저장돼서 [코딩]의 블록 [얼굴 사전 불러오기](code · facedb)로 바로 쓸 수 있어요.",
                        en: "Show one face to the camera and press [Register]. Register 3–5 photos of each person from different angles for better results. The number (distance) is lower when faces look alike; below the [Threshold] (0.4 at first) counts as the same person. A lower threshold is stricter, so even the same person may show as '?'; a higher one is looser, so other people may be mistaken. Faces are saved to code/facedb on the robot, so the [Load face training data from file] block in Coding (code · facedb) can use them right away." },
  face_trained:       { ko: (n, name) => `${name} 얼굴을 등록했어요. (${n}장)`, en: (n, name) => `Registered ${name}. (${n === 1 ? "1 photo" : n + " photos"})` },
  face_imported:      { ko: "얼굴 정보를 가져왔어요.", en: "Face data imported." },
  face_confirm_delete:{ ko: (n) => `${n} 얼굴을 지울까요?`, en: (n) => `Delete ${n}?` },
  face_confirm_clear: { ko: "등록한 얼굴을 모두 지울까요?", en: "Delete all registered faces?" },
  face_confirm_import:{ ko: "지금 목록이 가져온 파일로 바뀌어요. 계속할까요?", en: "The current list will be replaced by the file. Continue?" },
  face_err_name:      { ko: "이름을 넣어 주세요.", en: "Enter a name." },
  face_err_noface:    { ko: "얼굴이 보이지 않아요. 카메라 앞에 얼굴을 보여 주세요.", en: "No face found. Show a face to the camera." },
  face_err_loading:   { ko: "얼굴 인식 준비 중이에요. 잠시 뒤에 다시 해 주세요.", en: "Face recognition is still loading. Try again in a moment." },
  face_err_file:      { ko: "얼굴 정보 파일이 아니거나 내용이 잘못됐어요.", en: "This is not a face data file, or its content is invalid." },
  face_err_db:        { ko: (e) => `저장된 얼굴 정보를 열지 못해 비운 채로 시작했어요. (${e})`, en: (e) => `Could not open the saved face data, so the list starts empty. (${e})` },
  face_th_label:      { ko: "기준", en: "Threshold" },
  face_th_strict:     { ko: "엄격", en: "Strict" },
  face_th_loose:      { ko: "느슨", en: "Loose" },
  face_err_threshold: { ko: "기준 값이 잘못됐어요.", en: "Invalid threshold." },
  face_people:        { ko: (n) => `${n}명`, en: (n) => (n === 1 ? "1 person" : `${n} people`) },
  face_help:          { ko: "도움말", en: "Help" },
  face_more:          { ko: "더보기", en: "More" },
  face_err_net:       { ko: "로봇에 연결하지 못했어요.", en: "Could not reach the robot." },
  // [카메라] 고르기(261120) — 보드 카메라 + 꽂혀 있는 USB 카메라
  cam_pick:           { ko: "카메라 고르기", en: "Choose camera" },
  cam_board:          { ko: "파이보 카메라", en: "piBo camera" },
  cam_usb:            { ko: (n, name) => `cam${n} · ${name || "USB 카메라"}`, en: (n, name) => `cam${n} · ${name || "USB camera"}` },   // 블록 [USB 카메라 (cam1) 로 사진 찍기] 와 같은 이름(cam1·cam2)
  cam_missing:        { ko: (n) => `cam${n} · (빠짐)`, en: (n) => `cam${n} · (unplugged)` },
  cam_switching:      { ko: "카메라를 바꾸는 중…", en: "Switching the camera…" },
  cam_sel_fail:       { ko: (e) => { const m = String(e).match(/^(.*[가-힣].*?) \/ ([^가-힣]+)$/); return `카메라를 바꾸지 못했어요. (${m ? m[1] : e})`; },
                        en: (e) => { const m = String(e).match(/^(.*[가-힣].*?) \/ ([^가-힣]+)$/); return `Could not switch the camera. (${m ? m[2] : e})`; } },
  // [음성] 말할 글자 칸 안내(261124 — PiBrain 도구와 같게)
  tts_ph:             { ko: "말할 글자를 적어 보세요", en: "Type what to say" },
  // 로봇 준비 실패(261126)
  robot_init_fail:     { ko: "로봇을 준비하지 못했어요.", en: "Could not get the robot ready." },
  robot_init_fail_tip: { ko: "[다시 켜기]를 눌러 보고, 계속 안 되면 로봇을 다시 켜 주세요.", en: "Press [Restart]. If it keeps failing, restart the robot." },
  v_result_ph: { ko: "기능을 고르면 결과가 여기에 나와요.", en: "Pick a feature and the result shows up here." },   // 261130
  // [동작] 3D 화면(261202, motion3d.js)
  m3_head:       { ko: "고개", en: "Head" },
  m3_right:      { ko: "로봇 오른쪽", en: "Robot's right" },
  m3_left:       { ko: "로봇 왼쪽", en: "Robot's left" },
  m3_front:      { ko: "앞에서 보기", en: "Front view" },
  m3_side:       { ko: "옆에서 보기", en: "Side view" },
  m3_reset:      { ko: "처음 보기", en: "Reset view" },
  m3_front_s:    { ko: "앞", en: "Front" },          // 3D 아래 보기 단추 글자(261215 — 태블릿은 title 을 못 본다)
  m3_side_s:     { ko: "옆", en: "Side" },
  m3_reset_s:    { ko: "처음", en: "Reset" },
  m3_play:       { ko: "화면에서 재생", en: "Play on screen" },
  m3_play_stop:  { ko: "재생 멈추기", en: "Stop playing" },
  m3_play_empty: { ko: "표가 비어 있어요. 자세를 [추가·수정]으로 넣은 뒤 재생해 보세요.", en: "The table is empty. Add poses with [Add or update], then play." },
  m3_loading:    { ko: "3D 준비 중…", en: "Loading 3D…" },
  m3_fail:       { ko: "3D 화면을 불러오지 못했어요. 칸에 숫자를 넣으면 로봇은 그대로 움직여요.", en: "Could not load the 3D view. Typing numbers in the boxes still moves the robot." },
  // 도구 [카메라] 기능 두 묶음(261203) — 코딩 툴박스의 [시각]·[인식] 분류와 같은 이름
  v_group_vision:        { ko: "시각", en: "Vision" },
  v_group_vision_d:      { ko: "사진을 정해진 규칙대로 바꿔요", en: "Change the picture by fixed rules" },
  v_group_recognition:   { ko: "인식", en: "Recognition" },
  v_group_recognition_d: { ko: "AI가 사진 속에서 무엇인지 알아내요", en: "AI finds what is in the picture" },
};

// 키 → 현재 언어 문자열. 모르는 키(일반 문자열)는 그대로 반환.
const t = (key, ...args) => {
  const v = (translations[key] || {})[lang];
  if (v === undefined) return key;
  return typeof v === 'function' ? v(...args) : v;
};

/* 언어는 쿠키 pibo_lang 로 모든 앱이 같이 쓴다(261215, 사용자) — 포트마다 localStorage 가 따로라 대문에서 바꿔도 다른 앱이 몰랐다.
   쿠키가 있으면 그 값. 바꿀 때는 키트(pibo-ui.js)가 쿠키에 적는다. 1·2행(영문판 델타)을 건드리지 않으려고 끝에 둔다 */
(function () {
  try {
    var m = document.cookie.match(/(?:^|;\s*)pibo_lang=(ko|en)(?:;|$)/);
    if (m) { lang = m[1]; localStorage.setItem("language", m[1]); }
  } catch (e) { /* 사생활 모드 */ }
})();
