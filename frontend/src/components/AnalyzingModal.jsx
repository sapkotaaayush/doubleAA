// Full-screen overlay shown while /analyze is running. The progress messages
// cycle through the 12 evaluation parameters on a timer — cosmetic, not tied
// to actual backend progress, but it makes the ~5-15s wait feel purposeful.

import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/Dialog";

const STEPS = [
  "Parsing your answers",
  "Running semantic similarity",
  "Measuring key-point coverage",
  "Analyzing reasoning depth",
  "Checking for verbatim copying",
  "Scanning for contradictions",
  "Evaluating keyword coverage",
  "Matching question-type format",
  "Grammar and spelling check",
  "Detecting redundancy",
  "Scoring readability",
  "Synthesizing feedback",
];

export default function AnalyzingModal({ open }) {
  const [stepIndex, setStepIndex] = useState(0);

  useEffect(() => {
    if (!open) {
      setStepIndex(0);
      return;
    }
    // Advance through steps; hold on the last one until analysis actually returns.
    const interval = setInterval(() => {
      setStepIndex((i) => Math.min(i + 1, STEPS.length - 1));
    }, 1100);
    return () => clearInterval(interval);
  }, [open]);

  return (
    <Dialog open={open}>
      <DialogContent
        hideClose
        className="max-w-md bg-[#0a0806] text-white border-white/10"
        // Prevent closing on outside click / escape since analysis must run.
        onPointerDownOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
        onInteractOutside={(e) => e.preventDefault()}
      >
        <div className="py-6 text-center">
          {/* Three pulsing dots — animation defined in tailwind.config.js */}
          <div className="flex justify-center gap-2 mb-8">
            <span
              className="w-2 h-2 rounded-full bg-white animate-pulse-dot"
              style={{ animationDelay: "0ms" }}
            />
            <span
              className="w-2 h-2 rounded-full bg-white animate-pulse-dot"
              style={{ animationDelay: "200ms" }}
            />
            <span
              className="w-2 h-2 rounded-full bg-white animate-pulse-dot"
              style={{ animationDelay: "400ms" }}
            />
          </div>

          <DialogTitle className="text-2xl font-display mb-2">
            Analyzing your answers
          </DialogTitle>
          <DialogDescription className="text-white/60 mb-6">
            This takes a few seconds on the first run.
          </DialogDescription>

          <div
            className="font-mono text-xs uppercase tracking-[0.2em] text-white/70 min-h-[1.5rem] transition-opacity"
            aria-live="polite"
          >
            {STEPS[stepIndex]}
            <span className="ml-1 opacity-60">…</span>
          </div>

          {/* Progress bar showing which step we're on */}
          <div className="mt-6 mx-auto max-w-xs h-px bg-white/10 relative overflow-hidden rounded-full">
            <div
              className="absolute left-0 top-0 h-full bg-white/70 transition-all duration-700 ease-out"
              style={{
                width: `${((stepIndex + 1) / STEPS.length) * 100}%`,
              }}
            />
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
