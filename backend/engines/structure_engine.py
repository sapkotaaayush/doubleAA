"""
Structure and question-type alignment engine.

Different question types demand different answer shapes. A "list" question
needs enumerated items; a "compare" question needs both sides addressed;
an "explain" question needs elaboration with reasoning.

This engine:
  1. Detects the question's intent from its verb and keywords.
  2. Scores how well the student's answer shape fits that intent.

Intent detection is deliberately a keyword cascade rather than a classifier,
to stay fast and dependency-free. It handles the common academic verbs.
"""

from __future__ import annotations

import re
from typing import Dict, List


_QUESTION_INTENTS: Dict[str, List[str]] = {
    # Order matters — earlier intents take priority when keywords overlap.
    "compare":     ["compare", "contrast", "differentiate", "distinguish",
                    "versus", " vs ", "differences between", "similarities between"],
    "list":        ["list", "enumerate", "name ", "identify ", "mention",
                    "state the", "what are the", "give the"],
    "define":      ["define", "what is ", "what are ", "meaning of"],
    "analyze":     ["analyze", "analyse", "evaluate", "examine",
                    "critique", "assess", "justify"],
    "demonstrate": ["show that", "prove", "demonstrate", "derive"],
    "explain":     ["explain", "describe", "discuss", "elaborate",
                    "how does", "how do ", "why does", "why do "],
}

# Markers that signal each answer shape.
_LIST_MARKERS = re.compile(
    r"(?:(?:^|\n)\s*(?:\d+[\.\)]|[-•*])\s)"      # bulleted / numbered lines
    r"|\b(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth(?:ly)?|"
    r"lastly|finally|moreover|furthermore|additionally|also)\b",
    re.IGNORECASE,
)

_CONTRAST_MARKERS = re.compile(
    r"\b(?:whereas|while|however|but|on the other hand|in contrast|"
    r"unlike|differ|different from|similar|similarly|both|neither|"
    r"on one hand|conversely)\b",
    re.IGNORECASE,
)


class StructureEngine:
    def score(self, student: str, model: str, question: str) -> Dict:
        student = student.strip()
        question_intent = _detect_intent(question)

        if not student:
            return {
                "fit_score": 0.0,
                "detected_intent": question_intent,
                "expected_shape": _expected_shape(question_intent),
                "observed_features": {},
            }

        fit_score, features = _score_fit(student, question_intent)

        return {
            "fit_score": float(fit_score),
            "detected_intent": question_intent,
            "expected_shape": _expected_shape(question_intent),
            "observed_features": features,
        }


# ---------------------------------------------------------------------- #
# Intent detection                                                       #
# ---------------------------------------------------------------------- #

def _detect_intent(question: str) -> str:
    q = question.lower()
    for intent, keywords in _QUESTION_INTENTS.items():
        if any(kw in q for kw in keywords):
            return intent
    return "explain"  # safe default for open-ended questions


def _expected_shape(intent: str) -> str:
    return {
        "list":        "Enumerated items (bullets, numbering, or 'first/second/...' structure)",
        "compare":     "Both subjects addressed with explicit contrast markers",
        "define":      "Concise definition; avoid tangents",
        "explain":     "Elaboration with reasoning markers (because, therefore, ...)",
        "analyze":     "Multiple perspectives with evaluative language",
        "demonstrate": "Step-by-step derivation or proof",
    }.get(intent, "Elaborated response with reasoning")


# ---------------------------------------------------------------------- #
# Fit scoring                                                            #
# ---------------------------------------------------------------------- #

def _score_fit(answer: str, intent: str) -> tuple[float, Dict]:
    words = len(answer.split())
    features: Dict = {"word_count": words}

    if intent == "list":
        items = len(_LIST_MARKERS.findall(answer))
        features["enumeration_markers"] = items
        # 3+ items = full score
        score = min(1.0, items / 3.0)
        return score, features

    if intent == "compare":
        contrast = len(_CONTRAST_MARKERS.findall(answer))
        features["contrast_markers"] = contrast
        # Needs at least 2 contrast markers and reasonable length
        marker_score = min(1.0, contrast / 2.0)
        length_score = min(1.0, words / 60.0)
        return float(marker_score * 0.7 + length_score * 0.3), features

    if intent == "define":
        # Good definitions are concise and front-loaded. Penalize answers
        # longer than ~80 words for a pure "define" question.
        if words <= 80:
            score = 1.0
        else:
            score = max(0.3, 1.0 - (words - 80) / 100.0)
        features["is_concise"] = words <= 80
        return score, features

    if intent == "demonstrate":
        # Look for stepwise structure.
        step_markers = len(_LIST_MARKERS.findall(answer))
        has_steps = step_markers >= 2 or bool(re.search(r"\bstep\s+\d+\b", answer, re.I))
        features["step_markers"] = step_markers
        length_score = min(1.0, words / 80.0)
        return float((0.6 if has_steps else 0.3) + length_score * 0.4), features

    if intent == "analyze":
        contrast = len(_CONTRAST_MARKERS.findall(answer))
        features["perspective_markers"] = contrast
        length_score = min(1.0, words / 80.0)
        marker_score = min(1.0, contrast / 2.0)
        return float(marker_score * 0.5 + length_score * 0.5), features

    # Default: "explain" — expects reasoning density and adequate length.
    # Reasoning density is scored by the reasoning engine; here we just check length.
    length_score = min(1.0, words / 60.0)
    features["length_ratio"] = length_score
    return float(length_score), features
