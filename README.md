# Alcovia take-home: the tool layer behind the assistant

Eight tools over HTTP. Python 3, standard library only, no UI.

```
python3 server.py                              # http://localhost:8000
python3 -m unittest discover -s tests -t .     # 117 tests, ~10 seconds
./demo.sh                                      # a scripted session, printed
```

`GET /tools` serves the tool list a model reads before choosing one. `POST /reset`
restores the data and clears the log. Every answer, refusals included, is
`{"ok":true,"data":…}` or `{"ok":false,"error":{"code","message"}}`, always with HTTP
200: a refusal is an answer from a tool, not a transport failure. The three action
tools append to `actions_log.jsonl`; nothing is sent to anyone.

## What I found in the data

- Dates in two formats. `17/12/2026` can only be day-first, so the three slash dates
  are read that way and served as ISO. One progress entry is filed against `st003`;
  it belongs to ST003. One student is stored as `" aarav khanna"`; served trimmed.
- Session S057 appears twice, identically. Served once.
- S006 started on 15 December and still says `scheduled`, because the sheet behind it
  was never updated. Two timestamps are in `Z`, a different moment from the same wall
  clock in IST.
- Every session carries an `internal_note` for staff. One of them says not to share
  it with the family.
- Two FAQ questions have two answers: rescheduling (24h and 2 a month, then 12h and
  3) and refunds (30 days full, then 14 days pro-rata). Two entries are marked
  `audience: internal`.

## Decisions, and why

1. **Time comes from `meta.json`, never the clock**, and upcoming versus past is
   computed from `start`, not from `status`. That is why S006 is past, and why a
   cancelled session is never offered as upcoming.
2. **`internal_note` is dropped when the record is built, not filtered when a
   response is rendered**, so no code path added later can leak it. `test_privacy.py`
   checks every session of every student against the source file.
3. **Where two FAQ entries answer one question, only the newer is served.** Serving
   both would let a model pick a policy; serving the old one would state a policy that
   is no longer true. The 12 hours and 3-a-month rule that `reschedule_session`
   enforces comes from that newer entry, F017.
4. **`audience: internal` means coach only.** Coach pay authority and the escalation
   SLA are not for families.
5. **A caller_id must resolve in the table for the role it claims.** `ST001` sent with
   `role: parent` resolves to nobody. A student who exists but is not yours is
   `forbidden`; an id that does not exist is `not_found`. I kept those apart so the
   assistant can tell "wrong id" from "not allowed", accepting that it reveals whether
   an id exists.
6. **`reschedule_session` refuses** a session that has started, a cancelled session, a
   new time in the past, under 12 hours' notice, a fourth in a month, and a
   double-booking, which returns `needs_clarification` and names the clashing session.
   Not checked: mentor availability, which the data does not model. Every successful
   action is logged with the value before and after.
7. **An argument a tool does not take is refused, not ignored.** `get_progress` with
   `date_from` instead of `from` would otherwise return the whole history and read as
   the answer to a filtered question.
8. **`summary` is `summary_for_family`, with the empty string served as `null`.** No
   summary is not an empty one.
9. **The service trusts `caller_id` and `role` as the logged-in app sends them**,
   since the brief says they arrive authenticated. What it does not trust is that they
   reach beyond their own students.

Ambiguity I settled and would want to confirm: a reschedule counts against the month
it is made in, not the month of the new date.
