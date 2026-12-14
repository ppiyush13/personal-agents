import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  PlayCircle,
  X,
  XCircle,
} from "lucide-react";
import type { ChoreItem } from "../types/agent";

interface ChoreInspectorProps {
  chore: ChoreItem | null;
  onClose: () => void;
}

// Slide-over evidence panel: Notte replay video, screenshots, Notte and trace links, official grade.
export function ChoreInspector({ chore, onClose }: ChoreInspectorProps) {
  const [index, setIndex] = useState(0);
  const media = chore?.media ?? [];

  useEffect(() => {
    setIndex(0);
  }, [chore?.id]);

  const step = useCallback(
    (delta: number) => {
      if (media.length === 0) return;
      setIndex((prev) => (prev + delta + media.length) % media.length);
    },
    [media.length]
  );

  useEffect(() => {
    if (!chore) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowRight") step(1);
      if (event.key === "ArrowLeft") step(-1);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [chore, onClose, step]);

  if (!chore) return null;
  const current = media[Math.min(index, Math.max(media.length - 1, 0))];
  const passed = chore.ok ?? chore.status === "verified";
  const running = chore.status === "in_progress";
  const waiting = !passed && !running && chore.status === "queued" && (chore.failedChecks ?? []).length === 0 && !chore.gradedAt;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button
        type="button"
        aria-label="Close evidence panel"
        onClick={onClose}
        className="absolute inset-0 bg-[#3A2618]/30 backdrop-blur-[1px] dark:bg-black/50"
      />
      <aside
        role="dialog"
        aria-label={`Evidence for ${chore.title}`}
        className="tabby-slide-in relative flex h-full w-full max-w-[640px] flex-col overflow-y-auto border-l border-[#EBDEC9] bg-[#FFFDF9] shadow-2xl dark:border-[#35281E] dark:bg-[#201813]"
      >
        <header className="flex items-start justify-between gap-4 border-b border-[#EBDEC9] px-6 py-4 dark:border-[#35281E]">
          <div className="min-w-0">
            <p className="text-xs font-medium text-[#8B6F5C] dark:text-[#A9927E]">
              {chore.group === "heldout"
                ? "Held-out chore"
                : chore.group === "chat"
                  ? "Chat chore"
                  : "Public chore"}
            </p>
            <h2 className="font-display truncate text-xl font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
              {chore.title}
            </h2>
            {chore.task && (
              <p className="font-mono text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                {chore.task}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#E6D4BC] bg-white text-[#6E5442] hover:border-[#F4A259] hover:text-[#3A2618] dark:border-[#3D2E22] dark:bg-[#261D17] dark:text-[#C4AE9A]"
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        <div className="space-y-5 px-6 py-5">
          {media.length > 0 && current ? (
            <div>
              <div className="relative overflow-hidden rounded-2xl border border-[#E6D4BC] bg-[#19130F] dark:border-[#3D2E22]">
                {current.kind === "video" ? (
                  <video
                    key={current.url}
                    src={current.url}
                    controls
                    preload="metadata"
                    className="aspect-video w-full bg-black"
                  />
                ) : (
                  <img
                    key={current.url}
                    src={current.url}
                    alt={current.name}
                    className="aspect-video w-full bg-white object-contain"
                  />
                )}
                {media.length > 1 && (
                  <>
                    <button
                      type="button"
                      onClick={() => step(-1)}
                      aria-label="Previous"
                      className="absolute left-3 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] text-[#3A2618] shadow hover:border-[#F4A259]"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => step(1)}
                      aria-label="Next"
                      className="absolute right-3 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] text-[#3A2618] shadow hover:border-[#F4A259]"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </>
                )}
              </div>
              <div className="mt-3 flex items-center gap-2 overflow-x-auto pb-1">
                {media.map((item, i) => (
                  <button
                    key={item.url}
                    type="button"
                    onClick={() => setIndex(i)}
                    aria-label={item.name}
                    className={`flex h-14 w-20 shrink-0 items-center justify-center overflow-hidden rounded-lg border-2 bg-white transition-colors dark:bg-[#261D17] ${
                      i === index
                        ? "border-[#F4A259]"
                        : "border-[#E6D4BC] hover:border-[#F4A259]/60 dark:border-[#3D2E22]"
                    }`}
                  >
                    {item.kind === "video" ? (
                      <PlayCircle className="h-6 w-6 text-[#F4A259]" />
                    ) : (
                      <img
                        src={item.url}
                        alt=""
                        loading="lazy"
                        className="h-full w-full object-cover object-top"
                      />
                    )}
                  </button>
                ))}
                <span className="ml-auto shrink-0 font-mono text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                  {index + 1}/{media.length} · {current.name}
                </span>
              </div>
            </div>
          ) : (
            <p className="rounded-2xl border border-dashed border-[#E6D4BC] px-4 py-8 text-center text-sm text-[#8B6F5C] dark:border-[#3D2E22] dark:text-[#A9927E]">
              No media saved for this run yet.
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2">
            {chore.notteUrl && (
              <a
                href={chore.notteUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#E6D4BC] bg-white px-3 py-1 text-xs font-semibold text-[#3A2618] hover:border-[#F4A259] dark:border-[#3D2E22] dark:bg-[#261D17] dark:text-[#FFF8EE]"
              >
                <span className="h-2 w-2 rounded-full bg-[#6C63FF]" /> Notte
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {chore.traceUrl && (
              <a
                href={chore.traceUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#E6D4BC] bg-white px-3 py-1 text-xs font-semibold text-[#3A2618] hover:border-[#F4A259] dark:border-[#3D2E22] dark:bg-[#261D17] dark:text-[#FFF8EE]"
              >
                <span className="h-2 w-2 rounded-full bg-[#F4A259]" /> Trace
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl border border-[#E6D4BC] bg-white p-4 dark:border-[#3D2E22] dark:bg-[#261D17]">
              <p className="text-xs font-medium text-[#8B6F5C] dark:text-[#A9927E]">
                Official grade
              </p>
              <p
                className={`mt-1 flex items-center gap-1.5 text-sm font-semibold ${
                  passed
                    ? "text-[#1F7A6F] dark:text-[#52C4B6]"
                    : running || waiting
                      ? "text-[#B85A18] dark:text-[#F4A259]"
                      : "text-[#B4412B] dark:text-[#F28B74]"
                }`}
              >
                {passed ? (
                  <CheckCircle2 className="h-4 w-4" />
                ) : running || waiting ? (
                  <Clock className="h-4 w-4" />
                ) : (
                  <XCircle className="h-4 w-4" />
                )}
                {passed ? "Pass" : running ? "Running" : waiting ? "Not run yet" : "Not passed"}
                {chore.gradedAt ? ` · ${chore.gradedAt}` : ""}
              </p>
              {(chore.failedChecks ?? []).length > 0 && (
                <p className="mt-1 font-mono text-xs text-[#B4412B] dark:text-[#F28B74]">
                  {(chore.failedChecks ?? []).join(", ")}
                </p>
              )}
            </div>
            <div className="rounded-2xl border border-[#E6D4BC] bg-white p-4 dark:border-[#3D2E22] dark:bg-[#261D17]">
              <p className="text-xs font-medium text-[#8B6F5C] dark:text-[#A9927E]">
                Confirmation
              </p>
              <p className="mt-1 font-mono text-sm font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                {chore.confirmationCode ?? "—"}
              </p>
            </div>
          </div>

          <dl className="space-y-2 text-xs">
            {[
              ["TraceRoot run", chore.traceId],
              ["Notte session", chore.notteSession],
              ["Grade file", chore.gradeFile],
            ]
              .filter(([, value]) => Boolean(value))
              .map(([label, value]) => (
                <div
                  key={label}
                  className="rounded-xl border border-[#EBDEC9] bg-[#FAF2E6] px-3 py-2 dark:border-[#35281E] dark:bg-[#1B1410]"
                >
                  <dt className="font-semibold text-[#6E5442] dark:text-[#C4AE9A]">
                    {label}
                  </dt>
                  <dd className="mt-0.5 break-all font-mono text-[#3A2618] dark:text-[#FFF8EE]">
                    {value}
                  </dd>
                </div>
              ))}
          </dl>
        </div>
      </aside>
    </div>
  );
}
