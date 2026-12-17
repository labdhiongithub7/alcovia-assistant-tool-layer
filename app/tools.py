"""The tool registry: the eight names the service exposes.

The handlers live in three modules, split by what they do to the world:

    tools_reads    read only, no state changes
    tools_faqs     the FAQ search and its two judgement calls
    tools_actions  the three tools that change something and write the log

This module only assembles them and enforces the argument names each one
declares in tool_specs, which is also what GET /tools serves. One list, so the
schema a model reads and the check the service applies cannot drift apart.
"""

from .errors import invalid
from .tool_specs import TOOL_SPECS
from .tools_actions import escalate_to_coach, log_feedback, reschedule_session
from .tools_faqs import search_faqs
from .tools_reads import get_progress, get_roadmap, list_sessions, list_students

_HANDLERS = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}

_SPEC_BY_NAME = {spec["name"]: spec for spec in TOOL_SPECS}


def _argument_checked(name, function):
    """Refuse an argument the tool does not take.

    Dropping an unrecognised argument quietly would turn a filtered question
    into an unfiltered answer: get_progress with "date_from" instead of "from"
    would return the whole history and read as if that were the range asked
    for. A refusal the model can act on is better than a confident wrong
    answer, so the argument names in the schema are enforced.
    """
    allowed = sorted(_SPEC_BY_NAME[name]["input_schema"]["properties"])

    def wrapper(dataset, caller, args):
        unknown = sorted(set(args) - set(allowed))
        if unknown:
            raise invalid(f"{name} does not take {', '.join(unknown)}. It takes: {', '.join(allowed)}.")
        return function(dataset, caller, args)

    wrapper.__name__ = name
    return wrapper


TOOLS = {name: _argument_checked(name, function) for name, function in _HANDLERS.items()}
