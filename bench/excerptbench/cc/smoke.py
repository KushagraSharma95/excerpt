"""The built-in document and its one question, for `cc smoke`, `cc lists` and the warm-up sessions."""
from __future__ import annotations

from typing import Optional

from .. import tokens
from ..datasets import Doc, Question, Split

# The built-in document of `smoke`: plain prose in six sections; the answer is in "History".
SMOKE_DOC_ID = "harbour-library"
SMOKE_TITLE = "The Harbour Library"
SMOKE_SECTIONS = (
    ("Overview", "The Harbour Library is a small public library on the waterfront of a fishing town. It lends books, "
                 "keeps the town records and runs a reading room that is open every day of the week."),
    ("History", "The library began as a shelf of donated books in the back room of the harbour office. "
                "In 1931 the library moved into the old customs house on Quay Street, where it still stands. "
                "The move doubled the space for books and gave the town its first reading room."),
    ("Building", "The customs house is a two storey stone building with tall windows that face the sea. "
                 "The ground floor holds the lending shelves; the upper floor holds the reading room and the archive."),
    ("Collections", "The collections cover local history, fishing and boat building, tide tables, novels and a "
                    "children's corner. The archive keeps letters, photographs and harbour logs donated by families."),
    ("Opening hours", "The lending desk opens at nine in the morning and closes at six in the evening. On Sundays "
                      "only the reading room is open, from ten until four."),
    ("Membership", "Anyone who lives or works in the town can join for free. Visitors may read in the reading room "
                   "without joining, but only members can borrow books or use the archive."),
)
SMOKE_QUESTION = "In which year did the library move into the old customs house?"
SMOKE_EVIDENCE = "In 1931 the library moved into the old customs house on Quay Street, where it still stands."
SMOKE_ANSWERS = [{"answer": {"unanswerable": False, "extractive_spans": ["1931"], "free_form_answer": "",
                             "yes_no": None, "evidence": [SMOKE_EVIDENCE]}}]


def smoke_split(big: Optional[int] = None) -> Split:
    """The built-in document and its one question; `big` pads it with filler sections to about that many tokens."""
    parts = [f"# {SMOKE_TITLE}", ""]
    for heading, text in SMOKE_SECTIONS:
        parts += [f"## {heading}", "", text, ""]
    markdown = "\n".join(parts)
    size = tokens.count(markdown)  # the estimate adds up over lines, so sections can be counted one by one
    k = 0
    while big is not None and size < big:
        k += 1
        notes = " ".join(f"Note {k}-{j}: the volunteers counted {k * 7 + j} crates of old newspapers, sorted "
                         f"them by decade and stored them on shelf {k}." for j in range(1, 9))
        section = f"\n## Storage room {k}\n\n{notes}\n"
        markdown += section
        size += tokens.count(section)
    doc = Doc(SMOKE_DOC_ID, SMOKE_TITLE, markdown)
    question = Question("smoke-1", SMOKE_DOC_ID, SMOKE_QUESTION, [[SMOKE_EVIDENCE]], SMOKE_ANSWERS)
    return Split("smoke", "synthetic", {SMOKE_DOC_ID: doc}, [question])
