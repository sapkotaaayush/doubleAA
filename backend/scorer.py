"""
Scoring module.

Combines the outputs of all evaluation engines into a single 0–100 score.
Weights are centralized here so they can be tuned without touching any
engine. All component inputs must be normalized to [0, 1] before weighting.

If an engine is unavailable for a given answer (e.g., no model answer
provided), its weight is redistributed proportionally across the remaining
active components so the final score stays on the 0–100 scale.
"""

from __future__ import annotations

from typing import Dict, List, Tuple


# Weights summing to 1.0. Tuned so that:
#   - Content-quality signals (semantic, completeness, reasoning) dominate.
#   - Originality prevents copy-paste from earning full credit.
#   - Surface signals (grammar, readability) contribute but don't swing the score.
WEIGHTS: Dict[str, float] = {
    "semantic":      0.18,  # cosine similarity to model answer
    "completeness":  0.14,  # key-point coverage
    "reasoning":     0.12,  # explanation-marker density + length adequacy
    "originality":   0.10,  # paraphrase quality (not verbatim copy)
    "consistency":   0.10,  # absence of contradictions
    "keyword":       0.08,  # keyword coverage
    "question_fit":  0.07,  # match between question intent and answer shape
    "grammar":       0.05,  # grammar correctness
    "redundancy":    0.05,  # absence of repeated ideas
    "relevance":     0.05,  # absence of off-topic sentences
    "readability":   0.04,  # Flesch band fit
    "example":       0.02,  # example usage
}


# Human-readable descriptions used by the feedback generator.
COMPONENT_LABELS: Dict[str, str] = {
    "semantic":     "Semantic similarity",
    "completeness": "Completeness",
    "reasoning":    "Reasoning & depth",
    "originality":  "Originality",
    "consistency":  "Logical consistency",
    "keyword":      "Keyword coverage",
    "question_fit": "Question-type fit",
    "grammar":      "Grammar",
    "redundancy":   "Non-redundancy",
    "relevance":    "Relevance (on-topic)",
    "readability":  "Readability",
    "example":      "Example usage",
}


def compute_final_score(components: Dict[str, float]) -> Dict:
    """
    Compute the final score from a dict of component scores in [0, 1].

    Only components present in the dict contribute — their weights are
    renormalized so they sum to 1.0 across active components.
    """
    active = {k: v for k, v in components.items() if k in WEIGHTS}
    if not active:
        return {"final_score": 0.0, "components": {}, "weights_used": {}}

    total_weight = sum(WEIGHTS[k] for k in active)
    renormalized = {k: WEIGHTS[k] / total_weight for k in active}

    final = sum(active[k] * renormalized[k] for k in active) * 100.0

    return {
        "final_score": round(final, 1),
        "components": {k: round(float(v) * 100.0, 1) for k, v in active.items()},
        "weights_used": {k: round(w * 100.0, 1) for k, w in renormalized.items()},
    }


def rank_impact(components: Dict[str, float], weights_used: Dict[str, float]) -> List[Tuple[str, float]]:
    """
    Rank components by how much they pulled the final score *down*. Used by
    the feedback generator to prioritize improvement suggestions.

    Impact = weight × (1 - normalized_score). A 40/100 score on a 20%-weighted
    param has impact 0.2 × 0.6 = 0.12 — bigger than a 0/100 on a 5% param.
    Returns the list sorted descending by impact.
    """
    impacts: List[Tuple[str, float]] = []
    for key, score_pct in components.items():
        weight = weights_used.get(key, 0) / 100.0
        gap = max(0.0, 1.0 - (score_pct / 100.0))
        impacts.append((key, weight * gap))
    impacts.sort(key=lambda kv: kv[1], reverse=True)
    return impacts


def grade_letter(score: float) -> str:
    """Map a 0–100 score to a letter grade for display purposes."""
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"
