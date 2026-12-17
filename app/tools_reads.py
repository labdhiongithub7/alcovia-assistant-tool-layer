"""The four read tools.

Nothing in this module changes state. Each one authorises the caller against
the student before it builds a response, and where the data cannot support an
answer it says so rather than filling the gap.
"""

from . import policy
from .data import match_key, parse_date
from .errors import invalid, not_found
from .views import session_view



def list_students(dataset, caller, args):
    name = args.get("name")
    if name is not None and not isinstance(name, str):
        raise invalid("name must be text")

    needle = match_key(name) if name else ""
    rows = []
    for student_id in sorted(caller.student_ids):
        student = dataset.students.get(student_id)
        if student is None:
            continue
        if needle and needle not in match_key(student["name"]):
            continue
        rows.append(
            {
                "student_id": student["student_id"],
                "name": student["name"],
                "grade": student["grade"],
                "coach_id": student["coach_id"],
                "status": student["status"],
            }
        )
    return {"students": rows}


def get_roadmap(dataset, caller, args):
    student = policy.require_student(dataset, caller, args.get("student_id"))
    roadmap = dataset.roadmaps.get(student["student_id"])
    if roadmap is None:
        raise not_found(f"{student['name']} has no roadmap on file.")

    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"].isoformat(),
        "goals": [
            {
                "goal_id": goal["goal_id"],
                "title": goal["title"],
                "milestones": [
                    {
                        "milestone_id": milestone["milestone_id"],
                        "title": milestone["title"],
                        "status": milestone["status"],
                        "due_date": milestone["due_date"],
                    }
                    for milestone in goal["milestones"]
                ],
            }
            for goal in roadmap["goals"]
        ],
    }


def list_sessions(dataset, caller, args):
    student = policy.require_student(dataset, caller, args.get("student_id"))

    status = args.get("status")
    if status is not None:
        if not isinstance(status, str) or status.strip().lower() not in ("upcoming", "past"):
            raise invalid("status must be 'upcoming', 'past', or left out to get every session")
        status = status.strip().lower()

    sessions = dataset.sessions_for(student["student_id"])
    if status == "upcoming":
        # Time decides this, not the status field: one past session still says
        # "scheduled" because the sheet behind it was never updated. A
        # cancelled session is not upcoming whatever its start says.
        sessions = [s for s in sessions if s["start"] > dataset.now and s["status"] != "cancelled"]
    elif status == "past":
        sessions = [s for s in sessions if s["start"] <= dataset.now]

    return {"sessions": [session_view(s) for s in sessions]}


def get_progress(dataset, caller, args):
    student = policy.require_student(dataset, caller, args.get("student_id"))

    date_from = parse_date(args["from"], "from") if args.get("from") else None
    date_to = parse_date(args["to"], "to") if args.get("to") else None
    if date_from and date_to and date_from > date_to:
        raise invalid(f"from ({date_from}) is after to ({date_to}); the range would always be empty")

    entries = [e for e in dataset.progress if e["student_id"] == student["student_id"]]
    if date_from:
        entries = [e for e in entries if e["date"] >= date_from]
    if date_to:
        entries = [e for e in entries if e["date"] <= date_to]
    entries.sort(key=lambda e: (e["date"], e["log_id"]))

    return {
        "entries": [
            {
                "log_id": entry["log_id"],
                "student_id": entry["student_id"],
                "date": entry["date"].isoformat(),
                "text": entry["text"],
            }
            for entry in entries
        ]
    }
