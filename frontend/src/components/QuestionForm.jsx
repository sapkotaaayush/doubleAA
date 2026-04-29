// Per-question form. Each question gets a card with a × button; clicking it
// swaps the card header for an inline "Remove this question?" confirmation
// rather than opening a modal (lighter-weight, per your spec).
//
// On submit, student answers and model answers are sanitized client-side;
// the backend also validates length/type via pydantic.

import { ChevronDown, ChevronUp, X } from "lucide-react";
import { useState } from "react";
import { Input } from "@/components/ui/Input";
import { Textarea } from "@/components/ui/Textarea";
import { Win98Button } from "@/components/ui/Win98Button";
import { sanitizeAnswer, sanitizeSingleLine } from "@/lib/sanitize";
import { cn } from "@/lib/utils";

export default function QuestionForm({ questions, onSubmit, submitting }) {
  // We keep state keyed by question id so removals don't shift indices.
  const [answers, setAnswers] = useState(() =>
    Object.fromEntries(questions.map((q) => [q.id, ""]))
  );
  const [modelAnswers, setModelAnswers] = useState(() =>
    Object.fromEntries(questions.map((q) => [q.id, q.model_answer || ""]))
  );
  const [expanded, setExpanded] = useState({});
  const [pendingRemoval, setPendingRemoval] = useState(null);
  const [activeQuestions, setActiveQuestions] = useState(questions);

  const setAnswer = (id, text) =>
    setAnswers((a) => ({ ...a, [id]: text }));

  const setModelAnswer = (id, text) =>
    setModelAnswers((m) => ({ ...m, [id]: text }));

  const toggleExpanded = (id) =>
    setExpanded((e) => ({ ...e, [id]: !e[id] }));

  const confirmRemove = (id) => {
    setActiveQuestions((qs) => qs.filter((q) => q.id !== id));
    setPendingRemoval(null);
    // We intentionally keep answers/modelAnswers state around so a restart
    // could recover them if we ever add undo. Not exposed in the UI now.
  };

  const cancelRemove = () => setPendingRemoval(null);

  const handleSubmit = () => {
    const submissions = activeQuestions.map((q, idx) => ({
      question_id: q.id,
      question: sanitizeSingleLine(q.text, 5000),
      student_answer: sanitizeAnswer(answers[q.id] || ""),
      model_answer: modelAnswers[q.id]
        ? sanitizeAnswer(modelAnswers[q.id])
        : null,
    }));
    onSubmit(submissions);
  };

  const hasAnyAnswer = activeQuestions.some(
    (q) => (answers[q.id] || "").trim().length > 0
  );

  if (activeQuestions.length === 0) {
    return (
      <div className="border border-border rounded-lg p-10 text-center bg-card">
        <p className="text-muted-foreground mb-4">
          All questions have been removed.
        </p>
        <p className="text-sm text-muted-foreground/70">
          Refresh the page or upload a different PDF to start over.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="label-caps mb-6 flex items-center gap-3">
        <span className="inline-block w-6 h-px bg-accent" />
        {activeQuestions.length} question{activeQuestions.length === 1 ? "" : "s"}
        {activeQuestions.length !== questions.length && (
          <span className="ml-1 text-[0.6rem] opacity-60">
            ({questions.length - activeQuestions.length} removed)
          </span>
        )}
      </div>

      <div className="divide-y divide-border">
        {activeQuestions.map((q, idx) => {
          const isPending = pendingRemoval === q.id;
          const isExpanded = expanded[q.id];
          return (
            <div key={q.id} className="py-7 first:pt-0">
              {/* Header row: question number + remove control */}
              {isPending ? (
                <div className="flex items-center gap-3 mb-3 bg-muted/60 border border-border rounded-md px-3 py-2">
                  <span className="text-sm">
                    Remove this question from the analysis?
                  </span>
                  <div className="ml-auto flex gap-2">
                    <Win98Button
                      type="button"
                      variant="destructive"
                      onClick={() => confirmRemove(q.id)}
                      className="h-7 min-w-0 px-3"
                    >
                      <span className="flex items-center">Yes</span>
                    </Win98Button>
                    <Win98Button
                      type="button"
                      onClick={cancelRemove}
                      className="h-7 min-w-0 px-3"
                    >
                      <span className="flex items-center">Cancel</span>
                    </Win98Button>
                  </div>
                </div>
              ) : (
                <div className="flex items-start justify-between mb-2 gap-3">
                  <div className="font-mono text-[0.7rem] uppercase tracking-[0.2em] text-accent">
                    Q{String(idx + 1).padStart(2, "0")}
                  </div>
                  <button
                    type="button"
                    onClick={() => setPendingRemoval(q.id)}
                    aria-label={`Remove question ${idx + 1}`}
                    className="text-muted-foreground hover:text-destructive transition-colors p-1 -m-1 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}

              <div className="font-display text-lg leading-snug mb-4">
                {q.text}
              </div>

              <Textarea
                placeholder="Write your answer here…"
                value={answers[q.id] || ""}
                onChange={(e) => setAnswer(q.id, e.target.value)}
                disabled={submitting}
                maxLength={20000}
              />

              <button
                type="button"
                onClick={() => toggleExpanded(q.id)}
                className="mt-3 flex items-center gap-1 text-xs font-mono uppercase tracking-wider text-muted-foreground hover:text-accent transition-colors"
              >
                {isExpanded ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
                Model answer
              </button>

              {isExpanded && (
                <div className="mt-3 space-y-2">
                  {q.model_answer && (
                    <div className="text-xs bg-muted/60 border-l-2 border-accent/60 px-3 py-2 rounded-r-sm text-muted-foreground">
                      <span className="font-mono uppercase tracking-wider text-[0.65rem] text-accent">
                        From PDF:
                      </span>{" "}
                      {q.model_answer}
                    </div>
                  )}
                  <Input
                    placeholder="Optional: paste or edit the model answer used for scoring"
                    value={modelAnswers[q.id] || ""}
                    onChange={(e) => setModelAnswer(q.id, e.target.value)}
                    disabled={submitting}
                    maxLength={20000}
                  />
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-8 flex justify-end">
        <Win98Button
          type="button"
          onClick={handleSubmit}
          disabled={submitting || !hasAnyAnswer}
          className="min-w-[160px]"
        >
          <span>{submitting ? "Analyzing…" : "Analyze answers"}</span>
        </Win98Button>
      </div>
    </div>
  );
}
