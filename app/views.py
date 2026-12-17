"""The one place a session is turned into the JSON a caller sees.

Keeping it here means the shape cannot drift between list_sessions and
reschedule_session, and that staff fields have exactly one exit to check.
"""


def session_view(session):
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": session["start_text"],
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": session["summary"],
    }
