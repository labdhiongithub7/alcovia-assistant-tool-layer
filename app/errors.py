"""The one error type the tools raise.

`code` is one of the four the brief defines. `message` is written for the
model that called the tool: it says what went wrong and, where it can, what
the caller could do instead. It is never written for a log file.
"""

CODES = ("forbidden", "not_found", "invalid_request", "needs_clarification")


class ToolError(Exception):
    def __init__(self, code, message):
        assert code in CODES, code
        super().__init__(message)
        self.code = code
        self.message = message


def forbidden(message):
    return ToolError("forbidden", message)


def not_found(message):
    return ToolError("not_found", message)


def invalid(message):
    return ToolError("invalid_request", message)


def needs_clarification(message):
    return ToolError("needs_clarification", message)
