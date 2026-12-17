"""What GET /tools serves.

This is the only thing a model reads before it decides what to call, so the
descriptions are written for that reader: when to use the tool, what the
arguments mean, and what each error code tells it to do next.
"""

STUDENT_ID = {
    "type": "string",
    "description": "A student id such as ST012, exactly as list_students returned it.",
}

TOOL_SPECS = [
    {
        "name": "list_students",
        "description": (
            "List the students this caller is allowed to act for. Call this first when you do not "
            "already have a student_id: every other student tool needs one, and a student_id from "
            "anywhere else will be refused. A teen gets only themselves, a parent gets their own "
            "children, a coach gets the students assigned to them. If the caller names a child, pass "
            "the name here to find them; the match ignores case and spacing. An empty list means the "
            "name matched nobody this caller can act for."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Optional. Part of a student's name, e.g. 'Tara' or 'nair'.",
                }
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": (
            "Return a student's goals for the year and the milestones under each, with a status "
            "(done, in_progress, not_started) and a due date for every milestone. Use this for "
            "'what is left on the roadmap', 'what is she working on', and 'is anything overdue' "
            "(compare due_date with the current date yourself; a milestone whose due date has "
            "passed can still be in_progress). updated_at is when the roadmap was last edited, so "
            "a status that looks old may simply not have been updated yet."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"student_id": STUDENT_ID},
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sessions",
        "description": (
            "Return a student's mentor sessions, earliest first. status='upcoming' gives sessions "
            "that start after the current time and have not been cancelled; status='past' gives "
            "sessions that have already started, including cancelled ones; leave status out to get "
            "every session. Whether a session is upcoming is decided by its start time, not by its "
            "status field, because that field is sometimes stale. Each session carries start with a "
            "UTC offset, duration_min, and summary, which is what was shared with the family after "
            "the session and is null when nothing was. Staff notes are never returned. To move a "
            "session use reschedule_session, not this tool."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "status": {
                    "type": "string",
                    "enum": ["upcoming", "past"],
                    "description": "Optional. 'upcoming', 'past', or left out for all sessions.",
                },
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": (
            "Return dated progress entries for a student, earliest first. from and to are inclusive "
            "dates written YYYY-MM-DD and both are optional; leave them out for the whole history. "
            "Use this for 'how has she been doing' and 'what happened in November'. The entries are "
            "short factual notes a coach wrote after a check-in, not a report. A range with nothing "
            "in it returns an empty list, which means nobody logged anything then."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "from": {"type": "string", "description": "Optional. Inclusive start date, YYYY-MM-DD."},
                "to": {"type": "string", "description": "Optional. Inclusive end date, YYYY-MM-DD."},
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": (
            "Search the programme FAQs, best match first. Use this for policy and how-it-works "
            "questions: rescheduling notice, refunds, payments, sibling discount, workshops, "
            "holidays, pausing the programme, changing a mentor. Each result has the current answer "
            "and the date it was last updated. Where a question has been answered twice, only the "
            "newer answer is returned, so quote it as the current policy. Entries written for staff "
            "only are never returned to a teen or a parent. An empty result means no entry covers "
            "the question: say you do not know and offer to escalate, rather than answering from "
            "general knowledge."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The caller's question, in their words."}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": (
            "Move one session to a new time. new_datetime must be ISO 8601 with an offset, e.g. "
            "2026-12-28T17:30:00+05:30; a time with no offset is read as IST. The change takes effect "
            "immediately, and list_sessions will show the new time. It is refused when the session "
            "has already started, when it was cancelled, when the new time is in the past, when it is "
            "less than 12 hours away, when the student has already rescheduled 3 sessions this month, "
            "or when the student already has another session then. Read the error message: it says "
            "which of these it was and, where there is one, the earliest time that would work."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "A session id from list_sessions, e.g. S005."},
                "new_datetime": {
                    "type": "string",
                    "description": "The new start, ISO 8601 with an offset, e.g. 2026-12-28T17:30:00+05:30.",
                },
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "Create a task for the student's coach. Use this when the request needs a person to "
            "act: a mentor change, a timetable clash, a wellbeing concern, a billing question, "
            "anything you have no tool for. reason is a short label for the coach, such as "
            "mentor_change, timetable, wellbeing, billing or other. summary is one or two sentences "
            "the coach will read, so write it for them, including anything the caller said that "
            "matters. Nothing is sent to the family by this tool; tell the caller the coach will "
            "pick it up."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "reason": {"type": "string", "description": "Short label, e.g. mentor_change."},
                "summary": {"type": "string", "description": "One or two sentences for the coach."},
            },
            "required": ["student_id", "reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": (
            "Record feedback or a complaint about the programme. Use this when the caller wants "
            "something noted rather than answered. text is what they said, in their own words, "
            "without your commentary. Logging feedback does not notify anyone and does not create a "
            "task: if the caller wants a reply, escalate_to_coach as well."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "text": {"type": "string", "description": "What the caller said, in their words."},
            },
            "required": ["student_id", "text"],
            "additionalProperties": False,
        },
    },
]

ERROR_CODES = {
    "forbidden": "The caller is not allowed to see or act on this. Do not retry with the same arguments and do not look for another way in.",
    "not_found": "The id does not exist. Check it with list_students or list_sessions before trying again.",
    "invalid_request": "An argument is missing, malformed, or the action breaks a rule. The message says which.",
    "needs_clarification": "The request is answerable but needs a decision from the caller. Ask them, then call again.",
}
