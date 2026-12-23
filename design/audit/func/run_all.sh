#!/usr/bin/env bash
# 기능 전수 조사(F 항목) — 두 제품의 모든 앱 기능을 가짜 로봇으로 실제로 돌린다(261216, 사용자: '전수 조사 = 모든 기능 실행').
#   PY=<파이썬> bash design/audit/func/run_all.sh ../openpibo-os.pibrain [묶음 …]
# 묶음: blocks ide ui boot cards play tools chat classifier launch hwtest system lib edge logic examples (없으면 전부). 차례로 돌린다 —
# ide·ui·boot·logic·examples 는 가짜 /home/pi 를 만들므로 다른 것과 같이 돌리지 말 것. 끝 코드: FAIL 이 하나라도 있으면 1
set -u
cd "$(dirname "$0")/../../.."
PIBRAIN="${1:-}"; shift || true
PY="${PY:-python3}"
OUT="design/audit/out/func"; mkdir -p "$OUT"
ALL="blocks ide ui boot cards play tools chat classifier launch hwtest system lib edge logic examples"
SEL="${*:-$ALL}"
fail=0
for k in $SEL; do
  case "$k" in
    blocks)     s=blocks_check.py ;;
    ide)        s=ide_check.py ;;
    ui)         s=ui_check.py ;;
    boot)       s=boot_check.py ;;
    cards)      s=cards_check.py ;;
    play)       s=play_check.py ;;
    tools)      s=tools_check.py ;;
    chat)       s=chat_check.py ;;
    classifier) s=classifier_check.py ;;
    launch)     s=launch_check.py ;;
    logic)      s=logic_check.py ;;
    hwtest)     s=hwtest_check.py ;;
    system)     s=system_check.py ;;
    lib)        s=lib_check.py ;;
    edge)       s=edge_check.py ;;
    examples)   s=examples_check.py ;;
    *) echo "모르는 묶음: $k"; exit 2 ;;
  esac
  echo "== F: $k ($s)"
  t0=$(date +%s)
  PY="$PY" "$PY" "design/audit/func/$s" $PIBRAIN > "$OUT/$k.log" 2>&1
  r=$?
  n_ok=$(grep -cE '^F-[^ ]+ OK' "$OUT/$k.log"); n_fail=$(grep -cE '^F-[^ ]+ FAIL' "$OUT/$k.log")   # 항목 줄만(요약 줄의 'FAIL 0' 은 안 센다)
  echo "   OK $n_ok · FAIL $n_fail · 끝 코드 $r · $(( $(date +%s) - t0 ))초 → $OUT/$k.log"
  grep -E '^F-[^ ]+ FAIL' "$OUT/$k.log" | head -20 | sed 's/^/   /'
  [ "$r" != 0 ] || [ "$n_fail" != 0 ] && fail=1
done
echo "== 기능 전수 조사: $([ $fail = 0 ] && echo 'FAIL 0' || echo 'FAIL 있음')"
exit $fail
