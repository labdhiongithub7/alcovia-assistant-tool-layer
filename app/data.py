"""Loading, cleaning and holding the Alcovia dataset.

Every fact about the shape of the JSON files lives here, so the tools only
ever see cleaned records. The files are messy on purpose, and this module is
where that is dealt with once:

  * dates arrive in two formats, ISO (2026-11-06) and Indian (17/12/2026);
  * timestamps arrive with +05:30 and with Z;
  * one student id is lower case in the progress logs;
  * one student's name carries a leading space and no capitals;
  * one session id appears twice, identically;
  * a session whose start is in the past still says "scheduled", because the
    sheet it came from was not updated. Time, not that field, decides whether
    a session is upcoming;
  * sessions carry an internal_note written for staff.

The internal_note is dropped when the record is built rather than filtered
when a response is rendered. That way no code path, including one written
later by someone in a hurry, can hand it to a family.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from .errors import invalid

# India has never had daylight saving, so a fixed offset is exact.
IST = timezone(timedelta(hours=5, minutes=30))

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y")


def parse_date(value, field="date"):
    """Read a date written either 2026-11-06 or 17/12/2026.

    The slash format is read day-first. It has to be: the file contains
    17/12/2026, which cannot be month-first.
    """
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{field} must be a date, written YYYY-MM-DD")
    text = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise invalid(f"{field} '{value}' is not a date; write it as YYYY-MM-DD")


def parse_datetime(value, field="datetime"):
    """Read an ISO 8601 timestamp. One with no offset is read as IST."""
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{field} must be an ISO 8601 timestamp, e.g. 2026-12-28T17:30:00+05:30")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise invalid(
            f"{field} '{value}' is not an ISO 8601 timestamp. "
            "Use something like 2026-12-28T17:30:00+05:30."
        )
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed


def tidy(value):
    """Collapse runs of whitespace and trim. Keeps the original casing."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def match_key(value):
    """The form names and ids are compared in: trimmed, whitespace collapsed, case-folded."""
    return tidy(value).casefold()


def _require_text(value, field, limit=2000):
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{field} is required and cannot be empty")
    text = value.strip()
    if len(text) > limit:
        raise invalid(f"{field} is {len(text)} characters; the limit is {limit}")
    return text


def _normalise_id(value, field):
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{field} is required")
    return value.strip().upper()


class Dataset:
    """The cleaned dataset, plus the in-memory state that actions change."""

    def __init__(self, data_dir, action_log_path):
        self.data_dir = data_dir
        self.action_log_path = action_log_path
        self.load()

    # ------------------------------------------------------------------ load

    def _read(self, name):
        with open(os.path.join(self.data_dir, name), encoding="utf-8") as handle:
            return json.load(handle)

    def load(self):
        """(Re)read the files. Called at startup and by POST /reset."""
        self.warnings = []

        meta = self._read("meta.json")
        self.now = parse_datetime(meta["now"], "meta.now")
        self.timezone = meta.get("timezone", "Asia/Kolkata")

        self.students = {}
        for raw in self._read("students.json"):
            student = {
                "student_id": _normalise_id(raw.get("student_id"), "students.student_id"),
                "name": tidy(raw.get("name")),
                "grade": raw.get("grade"),
                "coach_id": raw.get("coach_id"),
                "parent_ids": [_normalise_id(p, "students.parent_ids") for p in raw.get("parent_ids", [])],
                "status": raw.get("status"),
                "joined_on": raw.get("joined_on"),
            }
            if student["name"] != raw.get("name"):
                self.warnings.append(
                    f"student {student['student_id']}: name stored as {raw.get('name')!r}, served trimmed"
                )
            self.students[student["student_id"]] = student

        self.parents = {}
        for raw in self._read("parents.json"):
            parent = {
                "parent_id": _normalise_id(raw.get("parent_id"), "parents.parent_id"),
                "name": tidy(raw.get("name")),
                "student_ids": [_normalise_id(s, "parents.student_ids") for s in raw.get("student_ids", [])],
            }
            self.parents[parent["parent_id"]] = parent

        self.coaches = {}
        for raw in self._read("coaches.json"):
            coach = {
                "coach_id": _normalise_id(raw.get("coach_id"), "coaches.coach_id"),
                "name": tidy(raw.get("name")),
                "student_ids": [_normalise_id(s, "coaches.student_ids") for s in raw.get("student_ids", [])],
            }
            self.coaches[coach["coach_id"]] = coach

        self.roadmaps = {}
        for raw in self._read("roadmaps.json"):
            student_id = _normalise_id(raw.get("student_id"), "roadmaps.student_id")
            self.roadmaps[student_id] = {
                "student_id": student_id,
                "updated_at": parse_date(raw.get("updated_at"), "roadmaps.updated_at"),
                "goals": [
                    {
                        "goal_id": goal.get("goal_id"),
                        "title": goal.get("title"),
                        "milestones": [
                            {
                                "milestone_id": milestone.get("milestone_id"),
                                "title": milestone.get("title"),
                                "status": milestone.get("status"),
                                "due_date": milestone.get("due_date"),
                            }
                            for milestone in goal.get("milestones", [])
                        ],
                    }
                    for goal in raw.get("goals", [])
                ],
            }

        # Insertion order is the order of the file, which keeps output stable
        # for sessions that share a start time.
        self.sessions = {}
        self.duplicate_session_ids = []
        for raw in self._read("sessions.json"):
            session = self._build_session(raw)
            if session["session_id"] in self.sessions:
                self.duplicate_session_ids.append(session["session_id"])
                continue
            self.sessions[session["session_id"]] = session
        for session_id in self.duplicate_session_ids:
            self.warnings.append(f"session {session_id}: appears more than once in sessions.json, kept the first")

        self.progress = []
        for raw in self._read("progress_logs.json"):
            try:
                entry = {
                    "log_id": raw.get("log_id"),
                    "student_id": _normalise_id(raw.get("student_id"), "progress_logs.student_id"),
                    "date": parse_date(raw.get("date"), "progress_logs.date"),
                    "date_text": str(raw.get("date", "")).strip(),
                    "text": raw.get("text", ""),
                }
            except Exception as exc:  # a bad row must not take the whole file down
                self.warnings.append(f"progress log {raw.get('log_id')}: skipped, {exc}")
                continue
            if entry["date_text"] not in (
                entry["date"].isoformat(),
            ):
                self.warnings.append(
                    f"progress log {entry['log_id']}: date stored as {entry['date_text']!r}, "
                    f"served as {entry['date'].isoformat()}"
                )
            self.progress.append(entry)

        self.faqs = []
        for raw in self._read("faqs.json"):
            self.faqs.append(
                {
                    "faq_id": raw.get("faq_id"),
                    "question": tidy(raw.get("question")),
                    "answer": raw.get("answer", ""),
                    "category": raw.get("category"),
                    "audience": (raw.get("audience") or "all").strip().lower(),
                    "updated_at": parse_date(raw.get("updated_at"), "faqs.updated_at"),
                }
            )

        self.actions = []
        self.reschedule_counts = {}
        self.task_counter = 0
        self.feedback_counter = 0
        self._truncate_action_log()

    def _build_session(self, raw):
        start = parse_datetime(raw.get("start"), "sessions.start")
        return {
            "session_id": _normalise_id(raw.get("session_id"), "sessions.session_id"),
            "student_id": _normalise_id(raw.get("student_id"), "sessions.student_id"),
            "type": raw.get("type"),
            "mentor_name": tidy(raw.get("mentor_name")),
            "start": start,
            # Kept so an untouched session is served exactly as it arrived.
            "start_text": str(raw.get("start")).strip(),
            "duration_min": int(raw.get("duration_min") or 0),
            "status": str(raw.get("status") or "").strip().lower(),
            "summary": tidy(raw.get("summary_for_family")) or None,
            # internal_note is deliberately not copied. See the module docstring.
        }

    # --------------------------------------------------------------- queries

    def sessions_for(self, student_id):
        """A student's sessions, earliest first."""
        found = [s for s in self.sessions.values() if s["student_id"] == student_id]
        found.sort(key=lambda s: (s["start"], s["session_id"]))
        return found

    def reschedule_count(self, student_id):
        """How many times this student has been rescheduled this month."""
        return self.reschedule_counts.get((student_id, self.now.strftime("%Y-%m")), 0)

    def clashing_session(self, student_id, start, duration_min, ignore_session_id=None):
        """Another live session for this student that would overlap the window."""
        end = start + timedelta(minutes=duration_min)
        for session in self.sessions_for(student_id):
            if session["session_id"] == ignore_session_id:
                continue
            if session["status"] == "cancelled":
                continue
            other_end = session["start"] + timedelta(minutes=session["duration_min"])
            if session["start"] < end and start < other_end:
                return session
        return None

    # --------------------------------------------------------------- actions

    def next_task_id(self):
        self.task_counter += 1
        return f"T-{self.task_counter:04d}"

    def next_feedback_id(self):
        self.feedback_counter += 1
        return f"FB-{self.feedback_counter:04d}"

    def record_reschedule(self, student_id):
        key = (student_id, self.now.strftime("%Y-%m"))
        self.reschedule_counts[key] = self.reschedule_counts.get(key, 0) + 1

    def log_action(self, tool, caller, args, result):
        """Append one line per successful action. This is the audit trail."""
        entry = {
            "at": self.now.isoformat(),
            "tool": tool,
            "caller_id": caller.caller_id,
            "role": caller.role,
            "args": args,
            "result": result,
        }
        self.actions.append(entry)
        with open(self.action_log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _truncate_action_log(self):
        directory = os.path.dirname(self.action_log_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.action_log_path, "w", encoding="utf-8"):
            pass
