"""
FastAPI application entry point — v3.

What's new vs. v2:
  - MongoDB connection managed in the lifespan (via db.py)
  - /auth/signup, /auth/login, /auth/me via routes_auth
  - /history list/detail/delete via routes_history
  - /analyze now requires auth and persists the result to history
  - CORS restricted to configured origins with credentials support
  - Pydantic protected_namespaces=() silences the model_answer warning
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from auth import get_current_user
from db import connect, disconnect, ensure_indexes, get_db
from engines import (
    CompletenessEngine,
    ContradictionEngine,
    GrammarEngine,
    KeywordEngine,
    OriginalityEngine,
    ReadabilityEngine,
    ReasoningEngine,
    SemanticEngine,
    StructureEngine,
)
from feedback_generator import generate_feedback
from pdf_parser import parse_pdf
from question_extractor import extract_questions
from routes_auth import router as auth_router
from routes_history import router as history_router
from scorer import COMPONENT_LABELS, compute_final_score, grade_letter


load_dotenv()


# --------------------------------------------------------------------------- #
# Lifespan: Mongo + heavy ML models                                           #
# --------------------------------------------------------------------------- #

engines: Dict[str, Any] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    await ensure_indexes()

    # Engine init order matters: completeness + originality reuse SBERT.
    engines["semantic"] = SemanticEngine()
    engines["completeness"] = CompletenessEngine(engines["semantic"])
    engines["originality"] = OriginalityEngine(engines["semantic"])
    engines["keyword"] = KeywordEngine()
    engines["grammar"] = GrammarEngine()
    engines["contradiction"] = ContradictionEngine()
    engines["reasoning"] = ReasoningEngine()
    engines["structure"] = StructureEngine()
    engines["readability"] = ReadabilityEngine()

    yield

    engines["grammar"].close()
    engines.clear()
    await disconnect()


app = FastAPI(title="Answer Analyzer", version="3.0.0", lifespan=lifespan)


# --------------------------------------------------------------------------- #
# CORS                                                                        #
# --------------------------------------------------------------------------- #

def _allowed_origins() -> List[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,      # needed if we ever switch to cookie auth
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------- #
# Sub-routers                                                                 #
# --------------------------------------------------------------------------- #

app.include_router(auth_router)
app.include_router(history_router)


# --------------------------------------------------------------------------- #
# Public: extract questions (no auth per spec — automated flow)               #
# --------------------------------------------------------------------------- #

class QuestionOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    id: str
    text: str
    model_answer: Optional[str] = None


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/extract-questions", response_model=List[QuestionOut])
async def extract_questions_endpoint(file: UploadFile = File(...)) -> List[QuestionOut]:
    if file.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail="File must be a PDF.")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        parsed = parse_pdf(raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse PDF: {exc}")

    questions = extract_questions(parsed.full_text)
    if not questions:
        raise HTTPException(
            status_code=422,
            detail="No questions detected in the PDF. Check formatting.",
        )
    return [QuestionOut(id=q.id, text=q.text, model_answer=q.model_answer) for q in questions]


# --------------------------------------------------------------------------- #
# Protected: analyze + auto-persist to history                                #
# --------------------------------------------------------------------------- #

class AnswerSubmission(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    question_id: str
    question: str = Field(min_length=1, max_length=5000)
    student_answer: str = Field(max_length=20000)
    model_answer: Optional[str] = Field(default=None, max_length=20000)


class AnalyzeRequest(BaseModel):
    submissions: List[AnswerSubmission] = Field(min_length=1, max_length=50)
    pdf_filename: Optional[str] = Field(default=None, max_length=200)
    title: Optional[str] = Field(default=None, max_length=200)


class AnalyzeResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    question_id: str
    question: str
    student_answer: str
    model_answer: Optional[str] = None
    final_score: float
    grade: str
    components: Dict[str, float]
    weights_used: Dict[str, float]
    component_labels: Dict[str, str]
    feedback: Dict[str, Any]
    details: Dict[str, Any]


class AnalyzeResponse(BaseModel):
    history_id: str
    results: List[AnalyzeResult]


def _run_one(sub: AnswerSubmission) -> AnalyzeResult:
    """Run all engines over a single submission. Pure compute, no DB."""
    student = sub.student_answer or ""
    model = sub.model_answer or ""

    semantic_out     = engines["semantic"].score(student, model, sub.question)
    completeness_out = engines["completeness"].score(student, model, sub.question)
    originality_out  = engines["originality"].score(student, model, sub.question)
    keyword_out      = engines["keyword"].score(student, model, sub.question)
    grammar_out      = engines["grammar"].score(student, model, sub.question)
    contradiction_out = engines["contradiction"].score(student, model, sub.question)
    reasoning_out    = engines["reasoning"].score(student, model, sub.question)
    structure_out    = engines["structure"].score(student, model, sub.question)
    readability_out  = engines["readability"].score(student, model, sub.question)

    components = {
        "semantic":     semantic_out["similarity"],
        "completeness": completeness_out["completeness"],
        "reasoning":    reasoning_out["reasoning_score"],
        "originality":  originality_out["originality"],
        "consistency":  contradiction_out["score"],
        "keyword":      keyword_out["coverage"],
        "question_fit": structure_out["fit_score"],
        "grammar":      grammar_out["score"],
        "redundancy":   originality_out["redundancy_score"],
        "relevance":    semantic_out["relevance"],
        "readability":  readability_out["readability_score"],
        "example":      keyword_out["example_score"],
    }
    scoring = compute_final_score(components)

    engine_outputs = {
        "semantic": semantic_out,
        "completeness": completeness_out,
        "originality": originality_out,
        "keyword": keyword_out,
        "grammar": grammar_out,
        "contradiction": contradiction_out,
        "reasoning": reasoning_out,
        "structure": structure_out,
        "readability": readability_out,
    }
    feedback = generate_feedback(
        engine_outputs=engine_outputs,
        components=scoring["components"],
        weights_used=scoring["weights_used"],
        final_score=scoring["final_score"],
    )

    return AnalyzeResult(
        question_id=sub.question_id,
        question=sub.question,
        student_answer=sub.student_answer,
        model_answer=sub.model_answer,
        final_score=scoring["final_score"],
        grade=grade_letter(scoring["final_score"]),
        components=scoring["components"],
        weights_used=scoring["weights_used"],
        component_labels=COMPONENT_LABELS,
        feedback=feedback,
        details=engine_outputs,
    )


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    body: AnalyzeRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> AnalyzeResponse:
    """
    Run all engines over each submission, aggregate, persist as a single
    history entry, and return the results along with the new history_id.
    """
    results: List[AnalyzeResult] = [_run_one(sub) for sub in body.submissions]

    avg = sum(r.final_score for r in results) / max(1, len(results))
    title = (body.title or body.pdf_filename or "Untitled analysis").strip()

    db = get_db()
    history_doc = {
        "user_id": user["_id"],
        "title": title,
        "pdf_filename": body.pdf_filename or "",
        "created_at": datetime.now(tz=timezone.utc),
        "question_count": len(results),
        "average_score": round(avg, 1),
        # Dump each result as a plain dict for Mongo storage. By including the
        # full feedback object we can render old analyses with the same UI as
        # fresh ones without having to re-run the engines.
        "submissions": [r.model_dump() for r in results],
    }
    insert = await db.history.insert_one(history_doc)
    return AnalyzeResponse(history_id=str(insert.inserted_id), results=results)
