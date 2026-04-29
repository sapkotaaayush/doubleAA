// Renders the full feedback payload produced by the backend.
// Layout is unchanged from v2 — this is a pure styling port to Tailwind.
//
// Sections per result:
//   1. Header with score + grade
//   2. Overall assessment (narrative paragraph)
//   3. Why-this-score (strengths/weaknesses two-column)
//   4. Score breakdown (bar chart across the 12 parameters)
//   5. Per-parameter explanations (collapsible, sorted weakest first)
//   6. Action plan (impact-ranked, priority-colored)

import { cn } from "@/lib/utils";

// Marked-bold segments (`**Label**`) come from the backend feedback generator;
// this renders them as <strong>. Keeps things simple without a markdown lib.
function renderInlineBold(text) {
  const parts = (text || "").split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="font-semibold text-foreground">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <span key={i}>{part}</span>
    )
  );
}

const BAND_STYLES = {
  excellent: {
    bar: "bg-band-excellent",
    text: "text-band-excellent",
    pill: "bg-band-excellent text-white",
    border: "border-l-band-excellent",
  },
  good: {
    bar: "bg-band-good",
    text: "text-band-good",
    pill: "bg-band-good text-white",
    border: "border-l-band-good",
  },
  average: {
    bar: "bg-band-average",
    text: "text-band-average",
    pill: "bg-band-average text-white",
    border: "border-l-band-average",
  },
  weak: {
    bar: "bg-band-weak",
    text: "text-band-weak",
    pill: "bg-band-weak text-white",
    border: "border-l-band-weak",
  },
};

const PRIORITY_STYLES = {
  high: { border: "border-l-band-weak", pill: "bg-band-weak text-white" },
  medium: { border: "border-l-band-average", pill: "bg-band-average text-white" },
  low: { border: "border-l-muted-foreground", pill: "bg-muted-foreground text-background" },
};

function bandOf(score) {
  if (score >= 85) return "excellent";
  if (score >= 70) return "good";
  if (score >= 55) return "average";
  return "weak";
}

function ResultCard({ result, index }) {
  const labels = result.component_labels || {};
  return (
    <article className="bg-card border border-border rounded-lg p-6 md:p-8 mb-6">
      {/* Header */}
      <header className="flex flex-col md:flex-row md:items-start md:justify-between gap-4 pb-4 mb-6 border-b border-border">
        <div className="flex-1 min-w-0">
          <div className="label-caps mb-1">
            Q{String(index + 1).padStart(2, "0")}
          </div>
          <h2 className="font-display text-lg leading-snug break-words">
            {result.question}
          </h2>
        </div>
        <div className="text-left md:text-right shrink-0">
          <div className="font-display text-5xl leading-none">
            {Math.round(result.final_score)}
          </div>
          <div className="font-mono text-xs uppercase tracking-[0.2em] text-accent mt-1">
            {result.grade}
          </div>
        </div>
      </header>

      {/* Overall assessment */}
      <div className="bg-muted/50 border-l-2 border-accent rounded-r-md px-4 py-3 mb-6 font-display text-base leading-relaxed">
        {result.feedback.overall_assessment}
      </div>

      {/* Why this score — two column */}
      <div className="grid md:grid-cols-2 gap-3 mb-8">
        <div className="bg-background border border-border border-t-2 border-t-band-excellent rounded-md p-4">
          <div className="label-caps !text-band-excellent mb-2">
            What lifted your score
          </div>
          <p className="text-sm leading-relaxed text-muted-foreground">
            {renderInlineBold(result.feedback.why_this_score.strengths_paragraph)}
          </p>
        </div>
        <div className="bg-background border border-border border-t-2 border-t-band-weak rounded-md p-4">
          <div className="label-caps !text-band-weak mb-2">
            What held your score back
          </div>
          <p className="text-sm leading-relaxed text-muted-foreground">
            {renderInlineBold(result.feedback.why_this_score.weaknesses_paragraph)}
          </p>
        </div>
      </div>

      {/* Score breakdown */}
      <div className="mb-8">
        <div className="label-caps mb-3 pb-2 border-b border-border">
          Score breakdown
        </div>
        <div className="space-y-1.5">
          {Object.entries(result.components).map(([key, value]) => (
            <div
              key={key}
              className="grid grid-cols-[180px_1fr_40px] gap-3 items-center text-sm"
            >
              <div className="font-mono text-[0.7rem] uppercase tracking-wider text-muted-foreground truncate">
                {labels[key] || key}
              </div>
              <div className="h-1 bg-border rounded-full overflow-hidden">
                <div
                  className="h-full bg-accent rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${value}%` }}
                />
              </div>
              <div className="font-mono text-xs text-right">
                {Math.round(value)}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Per-parameter collapsible */}
      <details className="group mb-8">
        <summary className="label-caps cursor-pointer list-none pb-2 border-b border-border flex items-center justify-between hover:text-accent transition-colors">
          <span>
            Per-parameter explanation ({result.feedback.per_parameter.length})
          </span>
          <span className="group-open:rotate-180 transition-transform">▾</span>
        </summary>
        <div className="mt-4 space-y-3">
          {result.feedback.per_parameter.map((row) => {
            const style = BAND_STYLES[row.band] || BAND_STYLES.weak;
            return (
              <div
                key={row.key}
                className={cn(
                  "bg-background rounded-r-md px-4 py-3 border-l-[3px]",
                  style.border
                )}
              >
                <div className="flex items-center gap-3 mb-1.5">
                  <span className="font-mono text-xs uppercase tracking-wider flex-1">
                    {row.label}
                  </span>
                  <span className="font-mono text-sm">
                    {Math.round(row.score)}/100
                  </span>
                  <span
                    className={cn(
                      "font-mono text-[0.6rem] uppercase tracking-[0.15em] px-2 py-0.5 rounded-sm",
                      style.pill
                    )}
                  >
                    {row.band}
                  </span>
                </div>
                <p className="text-sm text-muted-foreground leading-relaxed">
                  {row.explanation}
                </p>
              </div>
            );
          })}
        </div>
      </details>

      {/* Action plan */}
      {result.feedback.action_plan && result.feedback.action_plan.length > 0 && (
        <div>
          <div className="label-caps mb-3 pb-2 border-b border-border">
            Action plan · ranked by score impact
          </div>
          <div className="space-y-3">
            {result.feedback.action_plan.map((a, i) => {
              const style = PRIORITY_STYLES[a.priority] || PRIORITY_STYLES.low;
              return (
                <div
                  key={i}
                  className={cn(
                    "bg-card border border-border rounded-md px-4 py-3 border-l-[3px]",
                    style.border
                  )}
                >
                  <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                    <span
                      className={cn(
                        "font-mono text-[0.6rem] uppercase tracking-[0.15em] px-2 py-0.5 rounded-sm",
                        style.pill
                      )}
                    >
                      {a.priority}
                    </span>
                    <span className="font-mono text-xs uppercase tracking-wider flex-1 truncate">
                      {a.parameter}
                    </span>
                    {a.estimated_gain > 0 && (
                      <span className="font-mono text-xs text-band-excellent">
                        +{a.estimated_gain.toFixed(1)} pts
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    {a.action}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </article>
  );
}

export default function ResultsDisplay({ results, onReset, showReset = true }) {
  const avg =
    results.reduce((s, r) => s + r.final_score, 0) / Math.max(1, results.length);

  return (
    <div>
      <div className="label-caps mb-6 flex items-center gap-3">
        <span className="inline-block w-6 h-px bg-accent" />
        Results · average {avg.toFixed(1)} / 100 · {results.length} question
        {results.length === 1 ? "" : "s"}
      </div>

      {results.map((r, idx) => (
        <ResultCard key={r.question_id || idx} result={r} index={idx} />
      ))}

      {showReset && onReset && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={onReset}
            className="font-mono text-xs uppercase tracking-[0.15em] text-muted-foreground hover:text-accent transition-colors"
          >
            ← Start over
          </button>
        </div>
      )}
    </div>
  );
}
