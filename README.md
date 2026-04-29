# Answer Analyzer · v3

Intelligent evaluation of student-written answers across twelve weighted quality parameters, with persistent user accounts and per-user history of past analyses.

## What's in v3

- **Auth**: email + password signup/login, bcrypt-hashed passwords, JWT sessions with 7-day lifetime
- **MongoDB**: local Compass-friendly, stores users and a per-user history of past analyses
- **Persistent history**: every analysis is automatically saved with full feedback, revisit any past submission later
- **Refresh-persistent login**: JWT stored in localStorage, validated against `/auth/me` on boot
- **Per-question removal**: drop any extracted question before analysis with an inline confirmation
- **Analyzing modal**: full-screen progress overlay with cycling parameter messages while engines run
- **Retro-accent UI**: Win98-style buttons over a warm editorial base, dark animated login page
- **No RAG**: every semantic comparison uses SBERT embeddings + cosine similarity (per project constraint)

---

## 1. Architecture

```
┌────────────────────────────────┐         ┌──────────────────────────────┐
│  Frontend — React + Vite       │         │  FastAPI Backend             │
│  + Tailwind + Radix primitives │         │                              │
│                                │  HTTP   │  /auth/{signup,login,me}     │
│  Login ───▶ gate ──▶ Analyzer  │ <─────▶ │  /extract-questions (public) │
│                    └──▶ History│   JWT   │  /analyze  (auth-gated)      │
│                                │ Bearer  │  /history/* (auth-gated)     │
└────────────────────────────────┘         │                              │
                                           │  Engines (unchanged from v2) │
                                           │  · Semantic (SBERT+cosine)   │
                                           │  · Completeness              │
                                           │  · Originality (n-gram+cos)  │
                                           │  · Reasoning, Structure,     │
                                           │    Keyword, Grammar, NLI,    │
                                           │    Redundancy, Readability   │
                                           │                              │
                                           │  ┌──────────────────────┐    │
                                           │  │  MongoDB             │    │
                                           │  │  · users             │    │
                                           │  │  · history           │    │
                                           │  └──────────────────────┘    │
                                           └──────────────────────────────┘
```

## 2. Data model

### `users`
```
{ _id, email (unique),
  password_hash (bcrypt cost 12),
  display_name, created_at }
```

### `history`
```
{ _id, user_id,
  title, pdf_filename, created_at,
  question_count, average_score,
  submissions: [ {
    question_id, question,
    student_answer, model_answer,
    final_score, grade,
    components: { semantic: 72.0, completeness: 55.0, ... },
    feedback: {
      overall_assessment, why_this_score,
      per_parameter, action_plan
    }
  } ]
}
```

Indexes: `users.email` unique, `history.user_id + created_at` compound. `question_count` reflects post-removal submissions only — if a user removes 3 questions before submitting, `question_count = original - 3`.

## 3. API

| Method | Path | Auth | Purpose |
|---|---|:---:|---|
| POST | `/auth/signup` | — | Create account, returns `{token, user}` |
| POST | `/auth/login` | — | Authenticate, returns `{token, user}` |
| GET | `/auth/me` | ✓ | Validate current token, return user |
| POST | `/extract-questions` | — | Parse PDF, return detected questions |
| POST | `/analyze` | ✓ | Score answers + persist to history |
| GET | `/history` | ✓ | Paginated list of user's past analyses |
| GET | `/history/{id}` | ✓ | Full detail including feedback |
| DELETE | `/history/{id}` | ✓ | Permanently remove an analysis |

Auth header: `Authorization: Bearer <jwt>`. Tokens are HS256, signed with `JWT_SECRET` from env, expire after `JWT_EXPIRY_DAYS` (default 7).

## 4. Scoring (unchanged from v2)

Twelve parameters, weighted to sum to 100%:

| Parameter | Weight | Source |
|---|---:|---|
| Semantic similarity | 18% | Semantic engine |
| Completeness | 14% | Completeness engine |
| Reasoning & depth | 12% | Reasoning engine |
| Originality (non-verbatim) | 10% | Originality engine |
| Logical consistency | 10% | Contradiction engine |
| Keyword coverage | 8% | Keyword engine |
| Question-type fit | 7% | Structure engine |
| Grammar | 5% | Grammar engine |
| Non-redundancy | 5% | Originality engine |
| Relevance (on-topic) | 5% | Semantic engine |
| Readability | 4% | Readability engine |
| Example usage | 2% | Keyword engine |

## 5. Setup

### System requirements
- **Python 3.10–3.12** (3.14 has wheel compatibility issues with some pinned packages)
- **Java 17+** (required by `language-tool-python`)
- **MongoDB** running locally — easiest via [MongoDB Compass](https://www.mongodb.com/products/compass) (installs the `mongod` service) or a local `mongod` install
- **Node.js 18+**

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): .venv/Scripts/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# Copy env template and adjust if needed
cp .env.example .env
# Default values work for local Compass at mongodb://localhost:27017

uvicorn main:app --reload --port 8000
```

First startup downloads SBERT (~90 MB), RoBERTa NLI (~1.4 GB), LanguageTool JAR (~300 MB). Cached afterwards. Total cold-start: ~2–4 minutes. Subsequent starts: fast.

### Frontend

```bash
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

Set `VITE_API_URL` in a `.env.local` if your backend runs anywhere other than `http://localhost:8000`.

### Verify setup

1. Open http://localhost:5173 → you should see the dark Login page
2. Click **Sign up**, create an account — if the backend is connected to Mongo you'll be logged in immediately
3. Upload a PDF with numbered questions → fill in an answer → click **Analyze**
4. When results render, switch to the **History** tab — your analysis should appear there

## 6. Extending

- **New engine** — add to `backend/engines/`, register in `main.py:_run_one`, add a weight to `scorer.py`, teach `feedback_generator.py` about it
- **Tune scoring weights** — edit `WEIGHTS` in `scorer.py` only; nothing else changes
- **Add Google OAuth** — add a `/auth/google` endpoint that verifies a Google ID token and issues your own JWT; frontend already handles JWT storage
- **Add password reset** — new collection for reset tokens, email-sending service, new routes

## 7. Security notes

- Passwords hashed with bcrypt cost 12 (~250ms/hash, industry standard)
- JWT secret **must** be changed in production — default in `.env.example` is not secure
- CORS restricted to `ALLOWED_ORIGINS` from env
- Client-side input sanitization strips HTML-ish tags and control characters; backend enforces max lengths via pydantic
- History entries scoped to the owning user — ID-guessing attacks return 404 the same as non-existent IDs
- Generic error on failed login (doesn't leak whether email exists)

## 8. Known limitations

- No refresh tokens — when the 7-day JWT expires, the user is bounced to login
- No email verification — trust-based signup
- LanguageTool grammar check catches mechanics, not argumentation quality
- Contradiction detection is intra-student only (paraphrasing the model answer doesn't flag contradictions)
- First cold start is slow due to ML model loads
- No realtime progress — the analyzing modal's cycling messages are cosmetic, not tied to backend stages
