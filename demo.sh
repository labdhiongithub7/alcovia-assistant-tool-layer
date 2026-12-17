#!/usr/bin/env bash
# A scripted session against the real service, printed as it goes.
#   ./demo.sh            (port 8765, override with PORT=...)
set -u

PORT="${PORT:-8765}"
BASE="http://127.0.0.1:${PORT}"

python3 server.py --port "$PORT" >/tmp/alcovia-demo.log 2>&1 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null' EXIT

for _ in $(seq 1 40); do
  curl -sf "$BASE/health" >/dev/null 2>&1 && break
  sleep 0.1
done

call() {  # call <label> <tool> <json body>
  printf '\n\033[1m%s\033[0m\n  POST /tools/%s  %s\n' "$1" "$2" "$3"
  curl -s -X POST "$BASE/tools/$2" -H 'Content-Type: application/json' -d "$3" \
    | python3 -m json.tool --indent 2
}

curl -s -X POST "$BASE/reset" >/dev/null

call "A parent asks which students she can see" list_students \
  '{"caller_id":"P004","role":"parent","args":{}}'

call "Her son's next session" list_sessions \
  '{"caller_id":"P004","role":"parent","args":{"student_id":"ST005","status":"upcoming"}}'

call "She moves it a day later" reschedule_session \
  '{"caller_id":"P004","role":"parent","args":{"session_id":"S032","new_datetime":"2026-12-26T18:00:00+05:30"}}'

call "Moving it on top of the other session is refused, and it asks instead of guessing" reschedule_session \
  '{"caller_id":"P004","role":"parent","args":{"session_id":"S032","new_datetime":"2026-12-26T16:15:00+05:30"}}'

call "Moving it to tonight is refused: less than 12 hours' notice" reschedule_session \
  '{"caller_id":"P004","role":"parent","args":{"session_id":"S032","new_datetime":"2026-12-21T20:00:00+05:30"}}'

call "She asks for another family's child" get_roadmap \
  '{"caller_id":"P004","role":"parent","args":{"student_id":"ST001"}}'

call "The current rescheduling policy, not the old one" search_faqs \
  '{"caller_id":"P004","role":"parent","args":{"query":"how do I reschedule a session"}}'

call "The staff answer on coach discounts is absent for a parent" search_faqs \
  '{"caller_id":"P004","role":"parent","args":{"query":"retention discount"}}'

call "The timetable clash becomes a task for the coach" escalate_to_coach \
  '{"caller_id":"P004","role":"parent","args":{"student_id":"ST005","reason":"timetable","summary":"Football practice moved to Thursday evenings, which clashes with the 18:00 slot."}}'

printf '\n\033[1mAction log\033[0m\n'
cat actions_log.jsonl
