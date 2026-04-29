// History page — two views driven by internal state:
//   list:   rows per past analysis (title, score, date, view/delete)
//   detail: full feedback for one analysis, reusing ResultsDisplay
//
// Deletion uses a modal confirmation since it's permanent.

import { ArrowLeft, ArrowRight, FileText, Loader2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import ResultsDisplay from "@/components/ResultsDisplay";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/Dialog";
import { Separator } from "@/components/ui/Separator";
import { Win98Button } from "@/components/ui/Win98Button";
import {
  ApiError,
  deleteHistoryEntry,
  getHistoryEntry,
  listHistory,
} from "@/lib/api";

function formatDate(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function ListView({ entries, loading, error, onView, onAskDelete, onRefresh }) {
  if (loading) {
    return (
      <div className="text-center py-24 text-muted-foreground">
        <Loader2 className="inline-block h-4 w-4 animate-spin mr-2" />
        Loading your history…
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-destructive/10 border border-destructive/40 text-destructive rounded-md px-4 py-3 text-sm">
        {error}
      </div>
    );
  }

  if (entries.length === 0) {
    return (
      <div className="border border-border rounded-lg bg-card p-12 text-center">
        <FileText className="h-8 w-8 text-muted-foreground/50 mx-auto mb-4" strokeWidth={1.25} />
        <h3 className="font-display text-xl mb-2">No past analyses yet</h3>
        <p className="text-sm text-muted-foreground">
          Analyze a PDF of questions and your results will appear here so you can
          revisit and improve them.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="label-caps mb-6 flex items-center gap-3">
        <span className="inline-block w-6 h-px bg-accent" />
        {entries.length} past analys{entries.length === 1 ? "is" : "es"}
      </div>

      <div className="flex flex-col">
        <Separator />
        {entries.map((entry) => (
          <div key={entry.id}>
            <div className="grid md:grid-cols-[minmax(0,1fr)_auto_auto] gap-4 items-center py-5 px-2">
              {/* Title + meta */}
              <div className="min-w-0">
                <div className="flex items-center gap-3 mb-1">
                  <span className="inline-flex items-center justify-center w-10 h-10 rounded-md bg-muted shrink-0">
                    <FileText className="h-4 w-4 text-accent" strokeWidth={1.5} />
                  </span>
                  <div className="min-w-0">
                    <h3 className="font-display text-lg truncate">
                      {entry.title}
                    </h3>
                    <p className="text-xs font-mono uppercase tracking-wider text-muted-foreground">
                      {entry.question_count} question
                      {entry.question_count === 1 ? "" : "s"} ·{" "}
                      {formatDate(entry.created_at)}
                    </p>
                  </div>
                </div>
              </div>

              {/* Score */}
              <div className="text-left md:text-center">
                <div className="font-display text-3xl leading-none">
                  {Math.round(entry.average_score)}
                </div>
                <div className="font-mono text-[0.6rem] uppercase tracking-[0.15em] text-muted-foreground mt-1">
                  Avg score
                </div>
              </div>

              {/* Actions */}
              <div className="flex gap-2">
                <Win98Button
                  type="button"
                  onClick={() => onView(entry.id)}
                  className="h-8"
                >
                  <span className="flex items-center gap-1.5">
                    View
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </Win98Button>
                <Win98Button
                  type="button"
                  variant="destructive"
                  onClick={() => onAskDelete(entry)}
                  className="h-8 min-w-0 px-3"
                  aria-label={`Delete ${entry.title}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Win98Button>
              </div>
            </div>
            <Separator />
          </div>
        ))}
      </div>
    </div>
  );
}

function DetailView({ detail, onBack }) {
  return (
    <div>
      <button
        type="button"
        onClick={onBack}
        className="mb-6 inline-flex items-center gap-2 font-mono text-xs uppercase tracking-[0.15em] text-muted-foreground hover:text-accent transition-colors"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to history
      </button>

      <div className="mb-8">
        <h1 className="font-display text-3xl mb-1">{detail.title}</h1>
        <p className="text-sm text-muted-foreground">
          {formatDate(detail.created_at)} · {detail.question_count} question
          {detail.question_count === 1 ? "" : "s"} · average{" "}
          {detail.average_score.toFixed(1)} / 100
        </p>
      </div>

      <ResultsDisplay results={detail.submissions} showReset={false} />
    </div>
  );
}

export default function History() {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [viewingId, setViewingId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [askDelete, setAskDelete] = useState(null); // { id, title } or null
  const [deleting, setDeleting] = useState(false);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await listHistory();
      setEntries(rows);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load history.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadList();
  }, [loadList]);

  const handleView = useCallback(async (id) => {
    setViewingId(id);
    setDetailLoading(true);
    setError(null);
    try {
      const d = await getHistoryEntry(id);
      setDetail(d);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setError(
        e instanceof ApiError ? e.message : "Could not load this analysis."
      );
      setViewingId(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const handleBack = () => {
    setViewingId(null);
    setDetail(null);
  };

  const handleAskDelete = (entry) => setAskDelete(entry);

  const handleConfirmDelete = async () => {
    if (!askDelete) return;
    setDeleting(true);
    try {
      await deleteHistoryEntry(askDelete.id);
      setEntries((rows) => rows.filter((r) => r.id !== askDelete.id));
      // If they were viewing the one they just deleted, bounce back.
      if (viewingId === askDelete.id) {
        handleBack();
      }
      setAskDelete(null);
    } catch (e) {
      setError(
        e instanceof ApiError ? e.message : "Delete failed. Please try again."
      );
    } finally {
      setDeleting(false);
    }
  };

  if (viewingId) {
    if (detailLoading) {
      return (
        <div className="text-center py-24 text-muted-foreground">
          <Loader2 className="inline-block h-4 w-4 animate-spin mr-2" />
          Loading analysis…
        </div>
      );
    }
    if (detail) {
      return <DetailView detail={detail} onBack={handleBack} />;
    }
  }

  return (
    <>
      <ListView
        entries={entries}
        loading={loading}
        error={error}
        onView={handleView}
        onAskDelete={handleAskDelete}
        onRefresh={loadList}
      />

      <Dialog
        open={askDelete !== null}
        onOpenChange={(v) => !v && setAskDelete(null)}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Delete this analysis?</DialogTitle>
            <DialogDescription>
              <span className="font-medium text-foreground">
                "{askDelete?.title}"
              </span>
              {" "}will be permanently removed, along with the feedback and answers
              it contains. This can't be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Win98Button
              type="button"
              onClick={() => setAskDelete(null)}
              disabled={deleting}
            >
              Cancel
            </Win98Button>
            <Win98Button
              type="button"
              variant="destructive"
              onClick={handleConfirmDelete}
              disabled={deleting}
            >
              {deleting ? "Deleting…" : "Delete permanently"}
            </Win98Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
