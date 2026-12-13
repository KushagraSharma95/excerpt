"""The fixed text of a live session: instructions, question and later turns, reference material.

Everything a session sends that is not a tool result comes from here, so
paired sessions differ only where the protocol says they may: the nonce,
the question and the tool results.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import List, Sequence, Tuple

from ..datasets import Question

# The system instructions, the same for every tool family. One line per
# paragraph, except that the required answer form sits on its own line.
INSTRUCTIONS = "\n\n".join((
    "You are an assistant working in a document workspace during a long session.",
    "The reference material at the end of this message is source code that was loaded "
    "earlier in the session for other tasks. It does not contain the files you will be "
    "asked about.",
    "When the user asks a question about a file, the file is not in your context. Read it "
    "with the tools you have been given, then answer from what you read. If what you have "
    "read does not contain the answer, you may read more of the file. If the file does not "
    "contain the answer, say so.",
    "Answer briefly. End every answer to a question about a file with one final line in "
    "exactly this form:\n"
    "Final answer: <your answer>\n"
    "The answer after the colon must be short: a few words, a number, a name, or a short "
    "phrase copied from the file where possible; \"Yes\" or \"No\" for a yes/no question; the "
    "letter of the option when options are given; or \"Unanswerable\" if the file does not "
    "contain the answer.",
    "Requests that are not about a file need no tools and no final line.",
))

WARMUP_TEXT = "warm-up"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")

# Five instructions, rotating over the sentences: pair j is
# (LATER_INSTRUCTIONS[j % 5], LATER_SENTENCES[j]).
LATER_INSTRUCTIONS = (
    "Rewrite this sentence in plain English, in one sentence:",
    "State the main point of this sentence in at most fifteen words:",
    "Turn this sentence into a question that it answers:",
    "List the three most important words of this sentence:",
    "Say whether this sentence states a rule, a fact or advice, in one sentence:",
)

# Fifty neutral sentences of 40 to 60 words about office and household routines.
LATER_SENTENCES = (
    "When the office printer runs low on paper, the person who notices first usually refills "
    "the tray from the cupboard by the kitchen, and anyone who takes the last full pack is "
    "expected to write a short note on the supply sheet so that more can be ordered before the "
    "end of the week.",
    "Meeting rooms can be booked through the shared calendar up to two weeks ahead, but a "
    "booking that nobody uses for the first fifteen minutes may be taken by someone else, so "
    "it helps to cancel early when plans change and to leave the room tidy for the next group.",
    "Every Friday afternoon the shared fridge is cleared of anything without a name or a date, "
    "which keeps the shelves free for fresh food, and the containers that are left behind are "
    "washed and stacked on the drying rack beside the sink for their owners to collect.",
    "Invoices that arrive by post are scanned on the day they come in, filed in the folder for "
    "the current month, and passed to the accounts team with a short note that says which "
    "project they belong to and whether the work has already been checked.",
    "A plant on a desk near the window usually needs water about twice a week in summer and "
    "once a week in winter, although the soil is a better guide than the calendar, since dry "
    "soil a finger deep means it is time to water again.",
    "The coffee machine in the corridor works best when it is descaled once a month, a task "
    "that takes about twenty minutes and needs only the descaling liquid kept in the cupboard "
    "below it, a large jug, and someone willing to wait for the rinse cycle to finish.",
    "Paper, cans and plastic bottles go into the blue bins on each floor, food waste goes into "
    "the small green caddy in the kitchen, and anything else goes into the general waste bin, "
    "which is emptied by the cleaning team every evening after the office closes.",
    "Sorting laundry into whites, darks and delicates before washing keeps colours from "
    "running, and checking every pocket for tissues, coins and receipts saves a great deal of "
    "trouble later, because a single forgotten tissue can leave small white flakes over a whole "
    "load of dark clothes.",
    "A dishwasher cleans better when plates face the centre, glasses sit between the prongs "
    "rather than over them, and large pans go on the bottom rack, and running it only when it "
    "is full saves both water and electricity over the course of a year.",
    "A shopping list kept on the fridge door and updated whenever something runs out makes the "
    "weekly trip to the shop much quicker, and grouping the items by where they are found in "
    "the store means less walking back and forth between the aisles.",
    "Planning the evening meals for the week on Sunday helps to use up vegetables before they "
    "spoil, reduces the number of small trips to the shop, and leaves fewer decisions for tired "
    "weekday evenings, when cooking something simple is often all anyone wants to do.",
    "Windows are easiest to clean on a dry, cloudy day, because direct sunshine dries the "
    "cleaning liquid too quickly and leaves streaks, and a rubber blade pulled across the glass "
    "from top to bottom removes most of the water in a few smooth strokes.",
    "Watering the garden early in the morning gives plants time to take up moisture before the "
    "heat of the day, while watering at night can leave leaves damp for hours, and a deep "
    "soaking twice a week is usually better than a light sprinkle every day.",
    "Keeping a bicycle chain clean and lightly oiled makes riding quieter and easier, and a "
    "quick check of the tyre pressure and the brakes before a longer trip takes only a few "
    "minutes but can prevent a slow journey home on foot.",
    "When a light bulb goes out it is worth switching off the power at the wall and letting the "
    "old bulb cool down first, then checking the fitting and the wattage printed on the old "
    "bulb before putting in a new one of the same kind.",
    "The batteries in a smoke alarm should be tested once a month by pressing the test button "
    "until it beeps, and replaced at least once a year, a job that many households remember by "
    "doing it on the same day that the clocks change.",
    "Turning the thermostat down by one degree in the colder months can noticeably lower the "
    "heating bill without making the rooms feel uncomfortable, especially if doors are kept "
    "closed and thick curtains are drawn as soon as it gets dark in the evening.",
    "Packing a lunch the evening before saves time on busy mornings, and keeping a few "
    "reusable boxes of different sizes in one drawer makes it easy to portion leftovers, so "
    "that nothing goes to waste and fewer meals need to be bought near the office.",
    "Towels dry faster and stay softer when they are shaken out before being hung on the line, "
    "and folding them in thirds lengthwise and then in half lets them stand upright on the "
    "shelf, which makes it easy to see at a glance how many are left.",
    "Cleaning the oven is far less work when spills are wiped up soon after they happen, while "
    "the oven is still warm but not hot, because burnt food that has been heated several times "
    "becomes hard and needs long soaking and scrubbing to remove.",
    "Storage boxes in the attic are much easier to search when each one has a label listing "
    "what is inside and the date it was packed, and keeping a simple list of the boxes on a "
    "sheet near the ladder saves climbing up just to look.",
    "Shirts are easier to iron while they are still slightly damp, starting with the collar, "
    "then the cuffs and sleeves, and finishing with the body, and hanging each one straight "
    "away on a hanger keeps it smooth until it is worn.",
    "The filter of a vacuum cleaner should be emptied or rinsed regularly, since a clogged "
    "filter reduces the suction and makes the motor work harder, and most filters can simply be "
    "washed under cold water and left to dry completely for a day before refitting.",
    "Adding reminders to the shared calendar for regular tasks, such as renewing the parking "
    "permit or ordering more printer ink, means that the job does not depend on any one person "
    "remembering it, and anyone can see what is coming up in the next weeks.",
    "When the team orders lunch together, one person collects the choices on a single sheet, "
    "places the order at least an hour ahead, and keeps the receipt, so that everyone pays the "
    "right amount and nobody is left waiting while the food goes cold.",
    "During a phone conference it is polite to mute the microphone when not speaking, to say "
    "your name before making a point, and to wait a moment before replying, because a small "
    "delay on the line can make people talk over each other without meaning to.",
    "A clear subject line that names the topic and any deadline helps colleagues decide when to "
    "read a message, and keeping each email to one subject makes it much easier to find the "
    "right conversation again weeks later when someone asks what was decided.",
    "Keeping receipts for larger purchases in one envelope or folder makes returns and repairs "
    "much simpler, because most shops and service centres ask for proof of the date and place "
    "of purchase before they will exchange an item or fix it under guarantee.",
    "Writing down every regular household bill with its due date and usual amount gives a clear "
    "picture of the month ahead, and setting aside the money for those bills on the day wages "
    "arrive makes it less likely that a payment will be missed.",
    "Post that arrives at home is easier to manage when it is opened on the same day, with "
    "anything that needs action placed in one tray, papers to keep filed straight away, and "
    "advertising leaflets put directly into the recycling bin by the door.",
    "A shoe rack by the front door keeps the hallway clear and stops dirt from being carried "
    "through the house, and leaving wet boots on a tray rather than on the floor protects both "
    "the boots and the boards underneath them from water stains.",
    "Kitchen knives stay sharp longer when they are kept in a block or on a magnetic strip "
    "rather than loose in a drawer, washed by hand rather than in the dishwasher, and used on a "
    "wooden or plastic board rather than on a plate or the countertop.",
    "A freezer works more efficiently when the ice inside is kept thin, so it is worth "
    "defrosting it whenever the frost grows thicker than a coin, ideally when the stock of "
    "frozen food is low and the remaining items can wait in a cool box.",
    "Bread keeps its texture longer in a cloth bag or a bread bin at room temperature than in "
    "the fridge, where it tends to go stale quickly, and slices that will not be eaten within a "
    "few days can be frozen and toasted straight from the freezer.",
    "A compost heap needs a mixture of green material, such as vegetable peelings and grass "
    "cuttings, and brown material, such as dry leaves and torn cardboard, and turning it every "
    "few weeks lets in air and speeds up the change into rich, dark soil.",
    "Many streets have neighbours who are happy to lend a ladder or a drill for an afternoon, "
    "and returning the tool clean, on time and with a short thank you note makes it much more "
    "likely that the favour will be offered again in the future.",
    "Library books can usually be renewed online before the due date, which avoids small late "
    "fees, and keeping borrowed books on one particular shelf at home makes it easy to gather "
    "them all together when it is time to take them back.",
    "When a colleague has a birthday, a card is often passed quietly around the office for "
    "everyone to sign, and the person who organises it checks the date in advance so that the "
    "card and perhaps a small cake are ready on the right morning.",
    "Whiteboard markers last longer when their caps are pushed on firmly after use and when they "
    "are stored lying flat, and keeping a dry cloth next to the board makes it easy to wipe away "
    "notes before the next meeting begins in that room.",
    "Tidying the cables under a desk with a few simple clips or ties makes cleaning the floor "
    "easier, reduces the chance of tripping, and makes it much quicker to find the right plug "
    "when a laptop charger or a lamp needs to be moved.",
    "In an open office it helps to take long phone calls in a small meeting room, to use "
    "headphones for music or videos, and to keep conversations at desks short and quiet, so "
    "that colleagues who need to concentrate are not disturbed too often.",
    "An umbrella stand near the entrance keeps wet umbrellas from dripping across the floor, "
    "and a spare umbrella left there for anyone to borrow is often appreciated on days when the "
    "rain starts unexpectedly in the middle of the afternoon.",
    "Keeping a set of clean towels and a spare toothbrush in a cupboard means that a visitor "
    "who stays overnight can be made comfortable without any last minute rush, and a small "
    "basket by the bed with a glass for water is a welcome touch.",
    "Houseplants that have filled their pots with roots can be moved into a pot one size "
    "larger in spring, using fresh compost and watering well afterwards, and most of them will "
    "pause their growth for a week or two before settling into the new space.",
    "A thorough clean in spring often starts at the top of each room and works downwards, "
    "dusting shelves and light fittings before the floor is vacuumed, so that dust falling from "
    "higher places is collected at the end rather than spread over clean surfaces.",
    "Leftovers in the fridge are safer and easier to use when each container is labelled with "
    "what is inside and the date it was cooked, and most cooked dishes should be eaten within "
    "two or three days or moved to the freezer for later.",
    "A rota for the few parking spaces behind the office gives everyone a fair share over the "
    "month, and swapping a day with a colleague is simple as long as both names are changed on "
    "the sheet so that the reception desk knows who to expect.",
    "When office keys are handed over at the end of a contract, both people sign a short form "
    "listing each key and its number, which makes it clear later who held which key and "
    "whether any of them still need to be returned to the front desk.",
    "Before a holiday it is useful to add the dates to the team calendar, to name a colleague "
    "who will look after urgent requests, and to leave a short note listing open tasks, so that "
    "nothing important waits for a week and the return to work is calm.",
    "When a recipe written for four people has to feed six, every ingredient can be multiplied "
    "by one and a half, although cooking times usually change less than the amounts, so it is "
    "best to check the dish a little earlier than the recipe suggests.",
)

assert len(LATER_SENTENCES) == 50
LATER_BANK: Tuple[Tuple[str, str], ...] = tuple(
    (LATER_INSTRUCTIONS[j % len(LATER_INSTRUCTIONS)], s) for j, s in enumerate(LATER_SENTENCES))


def flat(text: str) -> str:
    """Whitespace runs, newlines included, as one space, so a turn keeps its line structure."""
    return " ".join(str(text).split())


def doc_path(dataset: str, doc_id: str) -> str:
    """`<dataset>/<doc_id>.md`, every character of the id outside [A-Za-z0-9._-] replaced by `_`."""
    return f"{dataset}/{_UNSAFE.sub('_', doc_id)}.md"


def key_text(block: str, dataset: str, qid: str, arm: str, repeat: int) -> str:
    """The canonical text of a session key, unambiguous whatever the ids contain."""
    return json.dumps([block, dataset, qid, arm, repeat], separators=(",", ":"), ensure_ascii=False)


def nonce(run: str, key: str, attempt: int) -> str:
    """The first 12 hex digits of sha256(run name | session key | attempt)."""
    return hashlib.sha256(f"{run}|{key}|{attempt}".encode("utf-8")).hexdigest()[:12]


def question_turn(nonce_: str, path: str, question: Question) -> str:
    """The question turn: a plain string with the nonce, the path, and the question's parts."""
    lines = [f"[request {nonce_}]", f"File: {path}"]
    scenario = question.meta.get("scenario")
    if scenario:
        lines.append(f"Scenario: {flat(scenario)}")
    lines.append(f"Question: {flat(question.query)}")
    options = question.meta.get("options")
    if options:
        if len(options) > len(LETTERS):
            raise ValueError(f"question {question.qid}: too many options")
        lines.append("Options:")
        lines += [f"{LETTERS[i]}. {flat(o)}" for i, o in enumerate(options)]
    return "\n".join(lines)


def later_turn(nonce_: str, j: int) -> str:
    """The j-th later turn (1-based); the bank repeats after 50 turns."""
    if j < 1:
        raise ValueError("later turns are numbered from 1")
    instruction, sentence = LATER_BANK[(j - 1) % len(LATER_BANK)]
    return f"[request {nonce_}-{j}] Unrelated quick task, no tools needed. {instruction}\n\"{sentence}\""


def filler_lines(files: Sequence[Tuple[str, str]]) -> List[str]:
    """The pinned filler files as lines: each file as `File: <name>`, then its text.

    Files are separated by one empty line; line endings are normalised to `\\n`.
    """
    parts = []
    for name, text in files:
        body = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        parts.append(f"File: {name}\n{body}")
    return "\n\n".join(parts).split("\n") if parts else []


def reference_material(lines: Sequence[str], cut: int) -> str:
    """The second system block: the first `cut` filler lines inside the reference tags."""
    if not 0 <= cut <= len(lines):
        raise ValueError(f"filler cut {cut} outside 0..{len(lines)}")
    return "<reference_material>\n" + "\n".join(lines[:cut]) + "\n</reference_material>"


def system_blocks(reference: str) -> List[dict]:
    """The system prompt: the instructions, then the reference material with the explicit breakpoint."""
    return [{"type": "text", "text": INSTRUCTIONS},
            {"type": "text", "text": reference, "cache_control": {"type": "ephemeral"}}]
