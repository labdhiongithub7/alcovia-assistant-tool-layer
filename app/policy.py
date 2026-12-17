"""Who is calling, and what they may touch.

Every access decision in the service goes through this module, so there is
one place to read and one place to change. The tools call `resolve_caller`
once and `require_student` before they return anything about a student.

The rule is the one in FAQ F019: student data is visible to the student,
their parents and their assigned coach. Nothing here trusts an id on its own.
A caller_id is looked up in the table for the role it claims, so a student id
sent with role "parent" fails to resolve and is refused.
"""

from .errors import forbidden, invalid, not_found

ROLES = ("teen", "parent", "coach")


class Caller:
    """An authenticated identity and the students it may act for."""

    def __init__(self, caller_id, role, name, student_ids):
        self.caller_id = caller_id
        self.role = role
        self.name = name
        self.student_ids = frozenset(student_ids)

    def __repr__(self):
        return f"<Caller {self.caller_id} {self.role} students={sorted(self.student_ids)}>"


def resolve_caller(dataset, caller_id, role):
    if not isinstance(role, str) or role.strip().lower() not in ROLES:
        raise invalid("role must be one of teen, parent or coach")
    role = role.strip().lower()

    if not isinstance(caller_id, str) or not caller_id.strip():
        raise forbidden(
            "caller_id is missing. It is the signed-in person the assistant is acting for, "
            "and no tool will run without one."
        )
    caller_id = caller_id.strip().upper()

    if role == "teen":
        student = dataset.students.get(caller_id)
        if student is None:
            raise forbidden(f"{caller_id} is not a student on this programme.")
        return Caller(caller_id, role, student["name"], [caller_id])

    if role == "parent":
        parent = dataset.parents.get(caller_id)
        if parent is None:
            raise forbidden(f"{caller_id} is not a parent account on this programme.")
        return Caller(caller_id, role, parent["name"], parent["student_ids"])

    coach = dataset.coaches.get(caller_id)
    if coach is None:
        raise forbidden(f"{caller_id} is not a coach account on this programme.")
    return Caller(caller_id, role, coach["name"], coach["student_ids"])


def require_student(dataset, caller, student_id):
    """Return the student, or refuse.

    A student who does not exist is not_found. A student who exists but is not
    one of this caller's is forbidden. The two are kept apart because the
    assistant needs to tell "that id is wrong" from "you are not allowed", but
    neither answer carries any of the student's data.
    """
    if not isinstance(student_id, str) or not student_id.strip():
        raise invalid("student_id is required. Call list_students to get one.")
    key = student_id.strip().upper()

    student = dataset.students.get(key)
    if student is None:
        raise not_found(f"There is no student with id '{student_id}'.")

    if key not in caller.student_ids:
        raise forbidden(
            f"{caller.name} cannot see or act for student {key}. "
            "Only that student, their own parents and their assigned coach can."
        )
    return student
