"""
Feedback generator.

Produces a *complete* explanation of the score: why it came out high, low,
or average, per-parameter rationale referencing the actual engine output,
and an impact-ranked action plan prioritizing the changes that would yield
the largest score gains.

Design goals:
  1. **Narrative first.** A student reading the feedback should come away
     with a clear understanding of what they did well, what they missed,
     and what to do next — not just a list of isolated flags.
  2. **Works at every score level.** A 95/100 answer gets an explanation of
     why it's strong (referencing the quality parameters), not silence.
  3. **Actionable, ranked.** Improvement suggestions are sorted by
     estimated score impact so the student knows what to tackle first.
"""

from __future__ import annotations

from typing import Any, Dict, List

from scorer import COMPONENT_LABELS, rank_impact


# Threshold bands used for framing commentary.
_BAND_EXCELLENT = 85
_BAND_GOOD = 70
_BAND_AVG = 55


def generate_feedback(
    engine_outputs: Dict[str, Any],
    components: Dict[str, float],
    weights_used: Dict[str, float],
    final_score: float,
) -> Dict[str, Any]:
    """
    Build the full feedback payload.

    Returns a dict with:
      - overall_assessment    (narrative paragraph)
      - why_this_score        {strengths_paragraph, weaknesses_paragraph}
      - per_parameter         [{key, label, score, band, explanation}]
      - action_plan           [{priority, action, estimated_gain}]
    """
    overall = _overall_assessment(final_score, components)
    why = _why_this_score(components, weights_used, engine_outputs, final_score)
    per_param = _per_parameter_narrative(components, engine_outputs)
    plan = _action_plan(components, weights_used, engine_outputs, final_score)

    return {
        "overall_assessment": overall,
        "why_this_score": why,
        "per_parameter": per_param,
        "action_plan": plan,
    }


# ---------------------------------------------------------------------- #
# 1. Overall assessment                                                  #
# ---------------------------------------------------------------------- #

def _overall_assessment(score: float, components: Dict[str, float]) -> str:
    """Single paragraph summarizing the answer's overall quality."""
    top = _top_components(components, n=2)
    bottom = _bottom_components(components, n=2)

    if score >= 90:
        top_phrase = _join_labels(top)
        return (
            f"Excellent response. Your answer scored {score:.0f}/100, which places it "
            f"in the top band. It demonstrates strong {top_phrase}, and there are no "
            f"serious deficiencies across the twelve quality parameters evaluated. "
            f"Minor polish is possible but the substance is clearly there."
        )

    if score >= _BAND_EXCELLENT:
        top_phrase = _join_labels(top)
        weakest = _join_labels(bottom[:1])
        return (
            f"Strong response. Your answer scored {score:.0f}/100. It shows solid "
            f"{top_phrase}, with only {weakest} noticeably trailing the other "
            f"parameters. A small number of targeted edits would lift this to the "
            f"top band."
        )

    if score >= _BAND_GOOD:
        top_phrase = _join_labels(top)
        weakest = _join_labels(bottom)
        return (
            f"Solid but improvable. Your answer scored {score:.0f}/100. The "
            f"strongest signals are {top_phrase}; the weakest are {weakest}. "
            f"The core ideas are present but the answer is not yet complete or "
            f"polished enough for a top grade."
        )

    if score >= _BAND_AVG:
        weakest = _join_labels(bottom)
        return (
            f"Partial response. Your answer scored {score:.0f}/100. Significant "
            f"gaps remain — particularly in {weakest}. The ideas have merit but "
            f"the answer is thin or misses key points. Focus your revisions on "
            f"the weakest parameters first."
        )

    # Below 55
    weakest = _join_labels(bottom)
    return (
        f"This answer needs substantial revision. It scored {score:.0f}/100, with "
        f"the most serious gaps in {weakest}. Consider re-reading the question, "
        f"reviewing the expected content, and starting from a clearer outline."
    )


# ---------------------------------------------------------------------- #
# 2. Why this score — strengths + weaknesses                             #
# ---------------------------------------------------------------------- #

def _why_this_score(
    components: Dict[str, float],
    weights_used: Dict[str, float],
    engine_outputs: Dict[str, Any],
    final_score: float,
) -> Dict[str, str]:
    """Two paragraphs: what pulled the score up, and what pulled it down."""
    # Identify which components contributed most positively and negatively.
    # Note: weights_used values are in percent (e.g. 18.0 means 18%), and
    # components values are in percent (e.g. 72.0 means 72/100). We want the
    # contribution expressed in final-score points: weight_fraction × score_fraction × 100.
    contributions: List[tuple[str, float, float]] = []
    for key, score_pct in components.items():
        weight_pct = weights_used.get(key, 0.0)   # e.g., 18.0 (percent)
        # Contribution to final score in points (0–100 scale).
        contribution = (score_pct / 100.0) * weight_pct
        # Potential points lost to this parameter.
        loss = weight_pct - contribution
        contributions.append((key, contribution, loss))

    contributions.sort(key=lambda kv: kv[1], reverse=True)
    strengths = [c for c in contributions if components[c[0]] >= _BAND_GOOD][:3]

    contributions.sort(key=lambda kv: kv[2], reverse=True)
    weaknesses = [c for c in contributions if components[c[0]] < _BAND_GOOD][:3]

    strengths_text = _strengths_paragraph(strengths, components, engine_outputs)
    weaknesses_text = _weaknesses_paragraph(weaknesses, components, engine_outputs)

    return {
        "strengths_paragraph": strengths_text,
        "weaknesses_paragraph": weaknesses_text,
    }


def _strengths_paragraph(
    strengths: List[tuple[str, float, float]],
    components: Dict[str, float],
    engine_outputs: Dict[str, Any],
) -> str:
    if not strengths:
        return (
            "No parameter reached the 'good' band (70+). The answer did not earn "
            "meaningful credit in any evaluated dimension."
        )

    pieces: List[str] = ["Your score was lifted primarily by:"]
    for key, contribution, _loss in strengths:
        label = COMPONENT_LABELS[key]
        score = components[key]
        detail = _strength_detail(key, score, engine_outputs)
        pieces.append(
            f" **{label}** ({score:.0f}/100, contributing ~{contribution:.1f} points) — {detail}"
        )
    return "  ".join(pieces)


def _weaknesses_paragraph(
    weaknesses: List[tuple[str, float, float]],
    components: Dict[str, float],
    engine_outputs: Dict[str, Any],
) -> str:
    if not weaknesses:
        return (
            "No parameter fell below the 'good' band (70+). There are no "
            "significant weaknesses pulling the score down."
        )

    pieces: List[str] = ["The score was held back by:"]
    for key, _contribution, loss in weaknesses:
        label = COMPONENT_LABELS[key]
        score = components[key]
        detail = _weakness_detail(key, score, engine_outputs)
        pieces.append(
            f" **{label}** ({score:.0f}/100, costing ~{loss:.1f} points) — {detail}"
        )
    return "  ".join(pieces)


# ---------------------------------------------------------------------- #
# 3. Per-parameter narrative                                             #
# ---------------------------------------------------------------------- #

def _per_parameter_narrative(
    components: Dict[str, float],
    engine_outputs: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """One entry per active component with a plain-English explanation."""
    rows: List[Dict[str, Any]] = []
    for key, score in components.items():
        band = _band_name(score)
        explanation = _parameter_explanation(key, score, engine_outputs)
        rows.append({
            "key": key,
            "label": COMPONENT_LABELS.get(key, key),
            "score": score,
            "band": band,
            "explanation": explanation,
        })
    # Sort by score ascending so the reader sees weakest first — that's
    # where most of the useful signal for improvement lives.
    rows.sort(key=lambda r: r["score"])
    return rows


def _parameter_explanation(
    key: str,
    score: float,
    outputs: Dict[str, Any],
) -> str:
    """Return a single-paragraph explanation referencing the engine's raw output."""

    if key == "semantic":
        sim = outputs.get("semantic", {}).get("similarity", 0.0)
        if score >= _BAND_EXCELLENT:
            return (
                f"Cosine similarity to the model answer is {sim:.2f} — your answer "
                f"captures the core concepts the question is asking about."
            )
        if score >= _BAND_GOOD:
            return (
                f"Cosine similarity is {sim:.2f}. The answer is aligned with the "
                f"expected response but some conceptual ground is not covered."
            )
        if score >= _BAND_AVG:
            return (
                f"Cosine similarity is only {sim:.2f}. Key concepts are present but "
                f"the answer drifts away from the expected meaning in parts."
            )
        return (
            f"Cosine similarity is {sim:.2f} — the answer diverges substantially "
            f"from what the question expects. Re-read the prompt."
        )

    if key == "completeness":
        c = outputs.get("completeness", {})
        covered = len(c.get("covered_points", []))
        missing = len(c.get("missing_points", []))
        total = covered + missing
        if total == 0:
            return "Completeness could not be measured — no model answer was provided."
        if score >= _BAND_EXCELLENT:
            return f"You covered {covered} of {total} key points from the model answer — nearly complete."
        return (
            f"You covered {covered} of {total} key points. "
            f"{missing} expected point{'s are' if missing != 1 else ' is'} not addressed in your response."
        )

    if key == "reasoning":
        r = outputs.get("reasoning", {})
        markers = r.get("reasoning_marker_count", 0)
        words = r.get("word_count", 0)
        density = r.get("density_per_100_words", 0)
        if score >= _BAND_EXCELLENT:
            return (
                f"Strong reasoning: {markers} explanation marker{'s' if markers != 1 else ''} "
                f"across {words} words ({density} per 100 words). You explain *why*, not just *what*."
            )
        if score >= _BAND_AVG:
            return (
                f"Moderate reasoning depth: {markers} marker{'s' if markers != 1 else ''} "
                f"in {words} words. The answer states facts but under-explains the connections."
            )
        return (
            f"Thin reasoning: only {markers} explanation marker{'s' if markers != 1 else ''} "
            f"in {words} words. The answer reads as assertions rather than reasoned explanation — "
            f"add *because*, *therefore*, *leads to*, *as a result* to justify your claims."
        )

    if key == "originality":
        o = outputs.get("originality", {})
        verb = o.get("verbatim_fraction", 0.0)
        pct = int(verb * 100)
        if score >= _BAND_EXCELLENT:
            return (
                f"The answer is written in your own words — only {pct}% of phrases "
                f"overlap verbatim with the model answer (a natural level of technical term reuse)."
            )
        if score >= _BAND_AVG:
            return (
                f"{pct}% of your phrases appear verbatim in the model answer. Some "
                f"rewording of copied segments will both read better and score higher."
            )
        return (
            f"{pct}% of your phrasing is copied verbatim from the model answer. "
            f"This suggests heavy lifting rather than paraphrasing. Express the ideas in your own words."
        )

    if key == "consistency":
        c = outputs.get("contradiction", {})
        n = len(c.get("contradictions", []))
        if n == 0:
            return "No internal contradictions detected — your claims are logically consistent."
        return (
            f"{n} pair{'s' if n != 1 else ''} of sentences appear to contradict each "
            f"other. Review your argument for self-consistency."
        )

    if key == "keyword":
        k = outputs.get("keyword", {})
        covered = len(k.get("covered", []))
        missing = len(k.get("missing", []))
        total = covered + missing
        if total == 0:
            return "Keyword coverage could not be measured."
        if score >= _BAND_EXCELLENT:
            return f"You used {covered} of {total} domain keywords from the expected answer."
        if score >= _BAND_GOOD:
            return (
                f"You used {covered} of {total} expected domain terms — strong but "
                f"not complete."
            )
        return (
            f"You used only {covered} of {total} expected domain terms. "
            f"Technical vocabulary is part of demonstrating command of the topic."
        )

    if key == "question_fit":
        s = outputs.get("structure", {})
        intent = s.get("detected_intent", "explain")
        shape = s.get("expected_shape", "")
        if score >= _BAND_EXCELLENT:
            return f"Good format match: question intent is '{intent}' and your answer follows the expected shape ({shape.lower()})."
        if score >= _BAND_AVG:
            return f"Partial format match. Question intent is '{intent}' — expected shape: {shape.lower()}. Your answer partially follows it."
        return f"Format mismatch. The question asks you to **{intent}** ({shape.lower()}), but your answer is not shaped that way."

    if key == "grammar":
        g = outputs.get("grammar", {})
        issues = g.get("issue_count", 0)
        words = g.get("word_count", 0)
        if issues == 0 and words > 0:
            return f"Clean writing — no grammar or spelling issues detected in {words} words."
        return (
            f"{issues} grammar/spelling issue{'s' if issues != 1 else ''} found in "
            f"{words} words. Proofread before submitting."
        )

    if key == "redundancy":
        o = outputs.get("originality", {})
        pairs = o.get("redundant_pairs", [])
        if not pairs:
            return "No redundant sentences — each sentence adds new information."
        return (
            f"{len(pairs)} sentence pair{'s are' if len(pairs) != 1 else ' is'} "
            f"highly similar to something said earlier in your answer. Trim the repetition."
        )

    if key == "relevance":
        sem = outputs.get("semantic", {})
        offtopic = sem.get("offtopic_sentences", [])
        if not offtopic:
            return "Every sentence is relevant to the question and expected answer."
        return (
            f"{len(offtopic)} sentence{'s are' if len(offtopic) != 1 else ' is'} "
            f"off-topic or filler. Remove them to tighten the answer."
        )

    if key == "readability":
        r = outputs.get("readability", {})
        flesch = r.get("flesch_score", 0)
        avg_sent = r.get("avg_sentence_length", 0)
        assess = r.get("assessment", "")
        return (
            f"Flesch Reading Ease = {flesch:.1f} (avg sentence length: {avg_sent:.1f} words). {assess}"
        )

    if key == "example":
        k = outputs.get("keyword", {})
        n = k.get("example_count", 0)
        if n == 0:
            return "No concrete examples used. Descriptive answers benefit from at least one example."
        return f"{n} example{'s' if n != 1 else ''} used — helps illustrate your points."

    return f"Score: {score:.0f}/100."


# ---------------------------------------------------------------------- #
# 4. Action plan                                                         #
# ---------------------------------------------------------------------- #

def _action_plan(
    components: Dict[str, float],
    weights_used: Dict[str, float],
    engine_outputs: Dict[str, Any],
    final_score: float,
) -> List[Dict[str, Any]]:
    """Ranked list of concrete changes and their estimated score gain."""
    # rank_impact returns [(key, impact_weight_times_gap)]
    # We translate each impact into a human-readable action.
    ranked = rank_impact(components, weights_used)
    plan: List[Dict[str, Any]] = []

    for key, impact in ranked:
        if impact < 0.01:  # < 1 point gain — not worth listing
            continue

        gain = round(impact * 100, 1)  # estimated points on the 0-100 scale
        action = _action_for(key, components.get(key, 0.0), engine_outputs)
        if not action:
            continue

        priority = "high" if gain >= 5 else ("medium" if gain >= 2 else "low")
        plan.append({
            "priority": priority,
            "parameter": COMPONENT_LABELS.get(key, key),
            "action": action,
            "estimated_gain": gain,
        })

    # If everything's great (score >= 90 and no meaningful impacts), offer polish advice.
    if not plan and final_score >= 90:
        plan.append({
            "priority": "low",
            "parameter": "Polish",
            "action": "The answer is already strong. Review once for typographical polish and submit.",
            "estimated_gain": 0.0,
        })

    return plan[:8]  # cap to avoid overwhelming


def _action_for(key: str, score: float, outputs: Dict[str, Any]) -> str:
    """Return a concrete, specific action for improving this parameter."""

    if key == "completeness":
        missing = outputs.get("completeness", {}).get("missing_points", [])
        if missing:
            head = _trunc(missing[0], 90)
            if len(missing) == 1:
                return f"Add a sentence addressing: \"{head}\""
            return f"Add sentences addressing: \"{head}\" (and {len(missing) - 1} other missing point{'s' if len(missing) - 1 != 1 else ''})."
        return "Expand the answer to cover more of the expected ground."

    if key == "semantic":
        return "Re-read the question and re-align your answer with what is actually being asked."

    if key == "reasoning":
        return "Add explanations. For each claim, state *why* it's true — using markers like 'because', 'this means that', 'as a result'."

    if key == "originality":
        v = int(outputs.get("originality", {}).get("verbatim_fraction", 0) * 100)
        return f"Rewrite the {v}% of your answer that appears verbatim in the model answer. Express the ideas in your own words."

    if key == "consistency":
        contras = outputs.get("contradiction", {}).get("contradictions", [])
        if contras:
            a = _trunc(contras[0].get("sentence_a", ""), 60)
            b = _trunc(contras[0].get("sentence_b", ""), 60)
            return f"Reconcile contradiction between \"{a}\" and \"{b}\"."
        return "Review your argument for internal consistency."

    if key == "keyword":
        missing = outputs.get("keyword", {}).get("missing", [])
        if missing:
            terms = ", ".join(f"'{m}'" for m in missing[:5])
            return f"Incorporate these domain terms: {terms}."
        return "Use more of the technical vocabulary relevant to this topic."

    if key == "question_fit":
        intent = outputs.get("structure", {}).get("detected_intent", "")
        shape = outputs.get("structure", {}).get("expected_shape", "").lower()
        if intent and shape:
            return f"Restructure to match a '{intent}' question: {shape}."
        return "Match your answer's format to what the question is asking for."

    if key == "grammar":
        issues = outputs.get("grammar", {}).get("issues", [])
        if issues:
            first = issues[0]
            return (
                f"Proofread carefully — e.g., near \"{_trunc(first.get('context', ''), 40)}\": "
                f"{first.get('message', 'review this phrase')}"
            )
        return "Proofread the answer for grammar and spelling."

    if key == "redundancy":
        pairs = outputs.get("originality", {}).get("redundant_pairs", [])
        if pairs:
            a = _trunc(pairs[0].get("sentence_a", ""), 60)
            return f"Merge or drop sentences that repeat the same idea — e.g., the thought expressed by \"{a}\" appears twice."
        return "Remove sentences that duplicate ideas already stated earlier."

    if key == "relevance":
        off = outputs.get("semantic", {}).get("offtopic_sentences", [])
        if off:
            return f"Cut {len(off)} off-topic/filler sentence{'s' if len(off) != 1 else ''} — starting with \"{_trunc(off[0], 60)}\"."
        return "Remove filler or tangential content."

    if key == "readability":
        r = outputs.get("readability", {})
        flesch = r.get("flesch_score", 50)
        if flesch < 30:
            return "Break up long sentences — your prose is too dense. Aim for shorter, clearer sentences."
        if flesch > 70:
            return "Use more precise technical vocabulary — the writing is too simplistic for an academic context."
        return "Polish sentence structure for better flow."

    if key == "example":
        return "Add at least one concrete example, analogy, or case reference (e.g., 'for instance, ...')."

    return ""


# ---------------------------------------------------------------------- #
# Helpers                                                                #
# ---------------------------------------------------------------------- #

def _strength_detail(key: str, score: float, outputs: Dict[str, Any]) -> str:
    """One-sentence "why this is a strength" detail."""
    if key == "semantic":
        sim = outputs.get("semantic", {}).get("similarity", 0)
        return f"answer aligns closely with expected response (cosine similarity {sim:.2f})"
    if key == "completeness":
        c = outputs.get("completeness", {})
        total = len(c.get("covered_points", [])) + len(c.get("missing_points", []))
        return f"covered {len(c.get('covered_points', []))}/{total} expected key points"
    if key == "reasoning":
        return f"strong use of explanation markers ({outputs.get('reasoning', {}).get('reasoning_marker_count', 0)} instances)"
    if key == "originality":
        return "written in your own words rather than copied verbatim"
    if key == "consistency":
        return "claims are logically self-consistent"
    if key == "keyword":
        covered = len(outputs.get("keyword", {}).get("covered", []))
        return f"used {covered} of the expected domain terms"
    if key == "question_fit":
        intent = outputs.get("structure", {}).get("detected_intent", "")
        return f"answer shape matches the '{intent}' question type"
    if key == "grammar":
        return "clean grammar and spelling"
    if key == "redundancy":
        return "each sentence contributes new information"
    if key == "relevance":
        return "every sentence is relevant to the question"
    if key == "readability":
        return f"readability appropriate for academic context (Flesch {outputs.get('readability', {}).get('flesch_score', 0):.0f})"
    if key == "example":
        return f"used {outputs.get('keyword', {}).get('example_count', 0)} concrete example(s)"
    return "performs well on this parameter"


def _weakness_detail(key: str, score: float, outputs: Dict[str, Any]) -> str:
    """One-sentence "why this is a weakness" detail."""
    if key == "semantic":
        sim = outputs.get("semantic", {}).get("similarity", 0)
        return f"answer drifts from the expected response (cosine similarity only {sim:.2f})"
    if key == "completeness":
        missing = len(outputs.get("completeness", {}).get("missing_points", []))
        return f"{missing} expected key point(s) not addressed"
    if key == "reasoning":
        return "few explanation markers — answer reads as assertions rather than reasoned argument"
    if key == "originality":
        v = int(outputs.get("originality", {}).get("verbatim_fraction", 0) * 100)
        return f"{v}% of the answer is copied verbatim from the model"
    if key == "consistency":
        return f"{len(outputs.get('contradiction', {}).get('contradictions', []))} potential contradiction(s) detected"
    if key == "keyword":
        missing = len(outputs.get("keyword", {}).get("missing", []))
        return f"{missing} expected domain term(s) not used"
    if key == "question_fit":
        intent = outputs.get("structure", {}).get("detected_intent", "")
        return f"answer shape does not match the '{intent}' question type"
    if key == "grammar":
        n = outputs.get("grammar", {}).get("issue_count", 0)
        return f"{n} grammar/spelling issue(s) detected"
    if key == "redundancy":
        return "some sentences repeat ideas already stated"
    if key == "relevance":
        n = len(outputs.get("semantic", {}).get("offtopic_sentences", []))
        return f"{n} sentence(s) are off-topic or filler"
    if key == "readability":
        return outputs.get("readability", {}).get("assessment", "readability outside academic band")
    if key == "example":
        return "no concrete examples used"
    return "underperforms on this parameter"


def _band_name(score: float) -> str:
    if score >= _BAND_EXCELLENT:
        return "excellent"
    if score >= _BAND_GOOD:
        return "good"
    if score >= _BAND_AVG:
        return "average"
    return "weak"


def _top_components(components: Dict[str, float], n: int) -> List[str]:
    items = sorted(components.items(), key=lambda kv: kv[1], reverse=True)
    return [k for k, _ in items[:n]]


def _bottom_components(components: Dict[str, float], n: int) -> List[str]:
    items = sorted(components.items(), key=lambda kv: kv[1])
    return [k for k, _ in items[:n]]


def _join_labels(keys: List[str]) -> str:
    labels = [COMPONENT_LABELS.get(k, k).lower() for k in keys]
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def _trunc(text: str, max_len: int) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"
