"""search_faqs, and the two judgement calls behind it: which answer is current,
and which answers this caller is allowed to see."""

from .arguments import required_text
from .data import match_key
from .errors import invalid

FAQ_STOPWORDS = frozenset(
    """
    a an the is are was were be been am do does did how what when where which who why
    can could should would will shall may might must i we you he she it they me my our
    your his her its their of to in on at for from by with about into over after before
    and or but not no if then than that this these those there here get got have has had
    """.split()
)


def query_tokens(text):
    cleaned = "".join(char if (char.isalnum() or char.isspace()) else " " for char in text.casefold())
    return {word for word in cleaned.split() if word not in FAQ_STOPWORDS and len(word) > 1}


def overlap(query_words, document_words):
    """How many query words the document answers, allowing a shared stem.

    Exact equality alone would miss "pause" against "paused" and "reschedule"
    against "rescheduling", which are the words callers actually use. A word of
    four letters or more also counts when it is the start of a longer one.
    """
    hits = 0
    for word in query_words:
        for other in document_words:
            if word == other:
                hits += 1
                break
            if len(word) >= 4 and len(other) >= 4 and (other.startswith(word) or word.startswith(other)):
                hits += 1
                break
    return hits


def current_faqs(dataset):
    """One entry per question: the newest version.

    faqs.json holds two answers each for rescheduling and for refunds, with
    different terms. Serving both would hand the model two policies and let it
    pick; serving the old one would state a policy that is no longer true. The
    later updated_at wins.
    """
    newest = {}
    for faq in dataset.faqs:
        key = match_key(faq["question"])
        if key not in newest or faq["updated_at"] > newest[key]["updated_at"]:
            newest[key] = faq
    return list(newest.values())


def search_faqs(dataset, caller, args):
    query = required_text(args, "query", 500)
    tokens = query_tokens(query)
    if not tokens:
        raise invalid("query needs at least one word to search on")

    # F020 and F021 are marked audience "internal": coach pay authority and the
    # escalation SLA. They are not for families.
    visible = [faq for faq in current_faqs(dataset) if caller.role == "coach" or faq["audience"] != "internal"]

    scored = []
    for faq in visible:
        question_words = query_tokens(faq["question"])
        answer_words = query_tokens(faq["answer"])
        score = 3 * overlap(tokens, question_words) + overlap(tokens, answer_words)
        if match_key(query).rstrip("? ") in match_key(faq["question"]):
            score += 10
        if score > 0:
            scored.append((score, faq))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["faq_id"]))

    return {
        "results": [
            {
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq["updated_at"].isoformat(),
            }
            for _, faq in scored
        ]
    }
