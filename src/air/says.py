"""How a sentence is put when it is spoken and not read."""
from __future__ import annotations

import re

QUOTED = re.compile(r"(“[^”]*”)")
SHORTER = [(re.compile(form), short) for form, short in (
    (r"\b(do|does|did|is|are|was|were|have|has|had|would|could|should) not\b", r"\1n't"), (r"\b([Cc]an)not\b", r"\1't"), (r"\bwill not\b", "won't"),
    (r"\bI am\b(?= \w)", "I'm"), (r"\bI have\b(?= (?:not|been|done|found|put|made|got)\b)", "I've"), (r"\bI will\b(?= \w)", "I'll"),
    (r"\b([Ii]t|[Tt]hat|[Tt]here|[Ww]hat|[Hh]ere) is\b(?= (?:a|an|the|not|now|still|no|only|in|on|finished|done)\b)", r"\1's"))]


def aloud(sentence, lang="en"):
    """As it is spoken: “I don't” for “I do not”. What stands between quotation marks is somebody else's and stays."""
    if lang != "en":
        return sentence
    parts = QUOTED.split(sentence)
    for form, short in SHORTER:
        parts[::2] = [form.sub(short, part) for part in parts[::2]]
    return "".join(parts)
