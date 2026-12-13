"""Deterministic mock analyst used for local testing with zero model downloads.

It behaves like the real pipeline output: speaker-labelled segments plus one result
per checklist item with a status, a proof line copied from the transcript and a
time in seconds. Swap AI_PROVIDER=modal to use the real models.
"""

from __future__ import annotations

import hashlib


def _seg(speaker: str, start: float, end: float, text: str, lang: str = "en") -> dict:
    return {"start": start, "end": end, "speaker": speaker, "text": text, "language": lang}


FIXTURES: list[dict] = [
    {
        "name": "strong call",
        "summary": (
            "Counselor introduced himself and the organization, disclosed that the call was "
            "recorded, confirmed the parent and student, and learned that the student scored "
            "78% in Maths. The program (2 hours daily, weekly mock tests, personal mentor) was "
            "explained and fees of Rs 45,000 with installments and 6-8 pm classes were shared. "
            "The parent asked for weekend doubt sessions; the counselor confirmed Saturday "
            "sessions and agreed to send details on WhatsApp. The parent agreed to review them."
        ),
        "segments": [
            _seg("counselor", 0, 9, "Namaste andi, nenu Ravi, BrightPath nundi call chestunnanu. Ee call record avutundi, okay na?", "te"),
            _seg("parent", 9, 12, "Namaste, cheppandi.", "te"),
            _seg("counselor", 12, 19, "Meeru Sita garu, Rohan ki mother, correct ah?", "te"),
            _seg("parent", 19, 21, "Avunu, nene.", "te"),
            _seg("counselor", 21, 30, "Rohan ippudu 10th class chaduvutunnadu kada? Recent exams ela unnay?", "te"),
            _seg("parent", 30, 38, "Maths lo konchem thakkuva vachhayi, 78 percent vachhayi.", "te"),
            _seg("counselor", 38, 46, "Okay. Future lo Rohan ki em cheyyalani undi? Engineering interest unda?", "te"),
            _seg("parent", 46, 51, "Vadu computer science chadavalani antunnadu.", "te"),
            _seg("counselor", 51, 63, "Manchi choice andi. Maa program lo daily two hours classes untay, weekly mock tests untay, and personal mentor untadu.", "en"),
            _seg("parent", 63, 68, "Fees entha? And schedule evening ah?", "te"),
            _seg("counselor", 68, 79, "Fees 45,000 per year, installments kuda allowed. Classes evening 6 to 8, online or offline.", "en"),
            _seg("parent", 79, 84, "Okay, but naku weekend doubt sessions kavali.", "te"),
            _seg("counselor", 84, 93, "Sure andi, Saturday doubt session untundi. Nenu details WhatsApp lo pampistanu. Meeru okay na?", "te"),
            _seg("parent", 93, 97, "Sare, pampandi, chusi chepthanu.", "te"),
            _seg("counselor", 97, 101, "Thank you andi, good day.", "en"),
        ],
        "coverage": {
            0: ("done", "Namaste andi, nenu Ravi, BrightPath nundi call chestunnanu.", 0),
            1: ("done", "Meeru Sita garu, Rohan ki mother, correct ah?", 12),
            2: ("done", "Ee call record avutundi, okay na?", 0),
            3: ("done", "Rohan ippudu 10th class chaduvutunnadu kada? Recent exams ela unnay?", 21),
            4: ("done", "Future lo Rohan ki em cheyyalani undi? Engineering interest unda?", 38),
            5: ("done", "Maa program lo daily two hours classes untay, weekly mock tests untay, and personal mentor untadu.", 51),
            6: ("done", "Saturday doubt session untundi.", 84),
            7: ("done", "Fees 45,000 per year, installments kuda allowed. Classes evening 6 to 8.", 68),
            8: ("done", "Nenu details WhatsApp lo pampistanu. Meeru okay na?", 84),
            9: ("done", "Thank you andi, good day.", 97),
        },
    },
    {
        "name": "average call",
        "summary": (
            "Counselor greeted the parent and described the program and fees, but did not state "
            "that the call was being recorded and did not ask about the student's goals. The "
            "parent's question about a fee refund was not answered clearly. The parent asked for "
            "time and the counselor agreed to call again next week."
        ),
        "segments": [
            _seg("counselor", 0, 6, "Hello, good evening, nenu Priya from BrightPath.", "en"),
            _seg("parent", 6, 9, "Hello, cheppandi.", "te"),
            _seg("counselor", 9, 15, "Meeru Ramesh garu, Aditya ki father kada?", "te"),
            _seg("parent", 15, 17, "Yes, correct.", "en"),
            _seg("counselor", 17, 26, "Aditya 12th class lo unnadu. Maa program lo Physics and Chemistry classes untay.", "te"),
            _seg("parent", 26, 33, "Maths kuda untunda? Vaadu maths lo weak.", "te"),
            _seg("counselor", 33, 42, "Maths separate batch untundi. Fees 60,000, full year.", "en"),
            _seg("parent", 42, 50, "Fees ekkuva anipistundi. Refund policy enti?", "te"),
            _seg("counselor", 50, 56, "Hmm, adi nenu confirm cheyyaleru. And schedule weekday evening untundi.", "te"),
            _seg("parent", 56, 62, "Okay, nenu wife tho discuss chesi chepthanu.", "te"),
            _seg("counselor", 62, 68, "Sure, next week call chestanu. Thank you.", "en"),
        ],
        "coverage": {
            0: ("done", "Hello, good evening, nenu Priya from BrightPath.", 0),
            1: ("done", "Meeru Ramesh garu, Aditya ki father kada?", 9),
            2: ("missed", "No recording disclosure found in the transcript.", None),
            3: ("done", "Aditya 12th class lo unnadu.", 17),
            4: ("missed", "The student's goals or interests were never discussed.", None),
            5: ("done", "Maa program lo Physics and Chemistry classes untay.", 17),
            6: ("unclear", "Hmm, adi nenu confirm cheyyaleru.", 50),
            7: ("done", "Fees 60,000, full year.", 33),
            8: ("done", "Sure, next week call chestanu.", 62),
            9: ("done", "Thank you.", 62),
        },
    },
    {
        "name": "weak call",
        "summary": (
            "The counselor started directly with fees, skipped the introduction, identity "
            "confirmation and recording disclosure, did not discuss the student's studies, goals "
            "or concerns, and ended abruptly. Only the program name and next step were covered."
        ),
        "segments": [
            _seg("counselor", 0, 5, "Hello, BrightPath nundi call chestunnanu.", "te"),
            _seg("parent", 5, 8, "Cheppandi.", "te"),
            _seg("counselor", 8, 14, "Maa new batch start avutundi. Fees 50,000.", "en"),
            _seg("parent", 14, 20, "Enti program? Entha time?", "te"),
            _seg("counselor", 20, 27, "Online classes, roju 1 hour. Fees fixed.", "en"),
            _seg("parent", 27, 32, "Ala aithe vaddu, later chepthanu.", "te"),
            _seg("counselor", 32, 36, "Okay, bye.", "en"),
        ],
        "coverage": {
            0: ("missed", "No greeting or self-introduction was given.", None),
            1: ("missed", "The parent was not identified.", None),
            2: ("missed", "No recording disclosure found in the transcript.", None),
            3: ("missed", "The student was never mentioned.", None),
            4: ("missed", "The student's goals were never discussed.", None),
            5: ("done", "Maa new batch start avutundi. Fees 50,000.", 8),
            6: ("missed", "The parent's question about the program was only partly answered.", None),
            7: ("done", "Online classes, roju 1 hour.", 20),
            8: ("unclear", "The counselor did not confirm any next action.", None),
            9: ("done", "Okay, bye.", 32),
        },
    },
]


def choose_fixture(call_id: str) -> dict:
    digest = hashlib.md5(call_id.encode()).hexdigest()
    return FIXTURES[int(digest, 16) % len(FIXTURES)]


def mock_analyze(call_id: str, checklist: list[dict]) -> dict:
    fixture = choose_fixture(call_id)
    coverage = fixture["coverage"]
    results = []
    for index, item in enumerate(checklist):
        status, proof, time = coverage.get(
            index, ("unclear", "Not enough evidence in the transcript.", None)
        )
        results.append(
            {
                "item": item["text"],
                "status": status,
                "proof_line": proof,
                "time": time,
            }
        )
    return {
        "provider": "mock",
        "fixture": fixture["name"],
        "segments": fixture["segments"],
        "counselor_label": "counselor",
        "results": results,
        "summary": fixture["summary"],
        "languages": sorted({s["language"] for s in fixture["segments"]}),
    }
