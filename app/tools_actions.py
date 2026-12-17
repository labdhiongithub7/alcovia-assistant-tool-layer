"""The three action tools.

Each one changes something a family will notice, so each one is written as a
list of reasons to refuse, in the order a person would check them, and only
then does the change. A refused action leaves no trace: nothing is mutated and
nothing reaches the action log.
"""

from datetime import timedelta

from . import policy
from .arguments import required_text
from .data import parse_datetime
from .errors import invalid, needs_clarification, not_found
from .views import session_view

# Policy taken from the current FAQ entry on rescheduling (F017, updated
# 2026-09-01). The older entry F002 says 24 hours and 2 a month; F017 replaced
# it, so F017 is what these tools enforce.
RESCHEDULE_MIN_NOTICE = timedelta(hours=12)
RESCHEDULE_MAX_PER_MONTH = 3


def reschedule_session(dataset, caller, args):
    session_id = args.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise invalid("session_id is required")
    session = dataset.sessions.get(session_id.strip().upper())
    if session is None:
        raise not_found(f"There is no session with id '{session_id}'.")

    # Authorise against the session's own student, so a session id cannot be
    # used to reach a family the caller has nothing to do with.
    student = policy.require_student(dataset, caller, session["student_id"])

    if session["status"] == "cancelled":
        raise invalid(
            f"Session {session['session_id']} was cancelled, so there is nothing to move. "
            "A new time has to be booked with the coach."
        )
    if session["start"] <= dataset.now:
        raise invalid(
            f"Session {session['session_id']} started at {session['start_text']}, "
            f"which is in the past (it is now {dataset.now.isoformat()}). A past session cannot be moved."
        )

    new_start = parse_datetime(args.get("new_datetime"), "new_datetime")
    if new_start <= dataset.now:
        raise invalid(
            f"new_datetime {new_start.isoformat()} is not in the future; it is now {dataset.now.isoformat()}."
        )

    earliest = dataset.now + RESCHEDULE_MIN_NOTICE
    if new_start < earliest:
        raise invalid(
            f"Sessions can only be moved with at least {int(RESCHEDULE_MIN_NOTICE.total_seconds() // 3600)} "
            f"hours' notice. The earliest this one can move to is {earliest.isoformat()}."
        )

    used = dataset.reschedule_count(student["student_id"])
    if used >= RESCHEDULE_MAX_PER_MONTH:
        raise invalid(
            f"{student['name']} has already rescheduled {used} sessions this month, "
            f"which is the limit of {RESCHEDULE_MAX_PER_MONTH}. Ask the coach about any further change."
        )

    clash = dataset.clashing_session(
        student["student_id"], new_start, session["duration_min"], ignore_session_id=session["session_id"]
    )
    if clash is not None:
        raise needs_clarification(
            f"{student['name']} already has session {clash['session_id']} starting {clash['start_text']}, "
            f"which overlaps {new_start.isoformat()}. Moving this one there would double-book them. "
            "Ask whether they want a different time."
        )

    previous = session["start_text"]
    session["start"] = new_start
    session["start_text"] = new_start.isoformat()
    dataset.record_reschedule(student["student_id"])

    view = session_view(session)
    dataset.log_action(
        "reschedule_session",
        caller,
        {"session_id": session["session_id"], "new_datetime": args.get("new_datetime")},
        {"previous_start": previous, "session": view},
    )
    return {"session": view}


def escalate_to_coach(dataset, caller, args):
    student = policy.require_student(dataset, caller, args.get("student_id"))
    reason = required_text(args, "reason", 200)
    summary = required_text(args, "summary", 4000)

    task = {
        "task_id": dataset.next_task_id(),
        "student_id": student["student_id"],
        "coach_id": student["coach_id"],
        "reason": reason,
    }
    dataset.log_action(
        "escalate_to_coach",
        caller,
        {"student_id": student["student_id"], "reason": reason, "summary": summary},
        {"task": task},
    )
    return {"task": task}


def log_feedback(dataset, caller, args):
    student = policy.require_student(dataset, caller, args.get("student_id"))
    text = required_text(args, "text", 5000)

    feedback = {"feedback_id": dataset.next_feedback_id(), "student_id": student["student_id"]}
    dataset.log_action(
        "log_feedback",
        caller,
        {"student_id": student["student_id"], "text": text},
        {"feedback": feedback},
    )
    return {"feedback": feedback}
