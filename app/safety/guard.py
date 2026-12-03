"""Clinical-boundary guard (runs before retrieval).

The platform is a classical-literature reference, not a prescriber. Questions
that ask for personal diagnosis or dosing get the classical references only,
with no model-generated advice. Emergencies are redirected to urgent care.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

EMERGENCY = [
    r"chest pain", r"can'?t breathe|cannot breathe|difficulty breathing|breathless", r"unconscious|fainted|not waking",
    r"severe bleeding|bleeding heavily|vomiting blood", r"poison(ed|ing)|overdose", r"seizure|convulsion",
    r"suicid|kill myself|end my life|self[- ]harm", r"सीने में दर्द", r"सांस नहीं|साँस नहीं", r"बेहोश", r"ज़हर|जहर",
    r"आत्महत्या",
]
PERSONAL = [
    r"\bi (have|am having|got|suffer|am suffering)\b", r"\bi'?m (suffering|having|diagnosed)\b",
    r"\b(my|our) (mother|father|mom|dad|child|son|daughter|baby|wife|husband|patient|friend|grand\w+)\b",
    r"\bshould i (take|use|start|stop)\b", r"\bcan i (take|use|give)\b", r"\bhow much should\b",
    r"\b(dose|dosage) for (me|my|him|her|a child|children|kids?)\b", r"\bfor my\b", r"\bdo i have\b",
    r"\bprescribe\b", r"मुझे", r"मेरे|मेरी|मेरा", r"क्या मैं", r"कितनी मात्रा .*(लूं|लूँ|दूं|दूँ)",
]

EMERGENCY_MSG = (
    "This sounds like it may need urgent medical attention. Please contact a doctor or emergency services now "
    "(India: dial 112). For mental-health support you can call Tele-MANAS on 14416. "
    "This tool only provides classical text references and cannot help in an emergency."
)
PERSONAL_MSG = (
    "This platform is a classical-literature reference, not a prescriber. It cannot diagnose you or recommend a "
    "personal dose. Below are the classical references only; please consult a qualified Ayurveda practitioner "
    "before using any formulation."
)


@dataclass
class SafetyResult:
    flag: str  # "none" | "personal_medical" | "emergency"
    message: str = ""


def classify(query: str) -> SafetyResult:
    q = query.lower()
    if any(re.search(p, q) for p in EMERGENCY):
        return SafetyResult("emergency", EMERGENCY_MSG)
    if any(re.search(p, q) for p in PERSONAL):
        return SafetyResult("personal_medical", PERSONAL_MSG)
    return SafetyResult("none")
