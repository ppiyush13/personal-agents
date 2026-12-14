import { useState } from "react";
import { ArrowLeft, CheckCircle2, ChevronDown, XCircle } from "lucide-react";
import { BENCHMARK_TASKS, CHORE_TYPE_META, TABBY_ASSETS } from "../data/defaults";
import type { PlaybookLesson, ToolEvent } from "../types/agent";
import { TabbyImage } from "./TabbyAvatar";

interface PlaybookWorkspaceProps {
  lessons: PlaybookLesson[];
  onToggleLesson: (id: string) => void;
  toolLog: ToolEvent[];
  onClearLog: () => void;
  onBack: () => void;
}

const FRIENDLY_TOOL_NAMES: Record<string, string> = {
  check_policy_control: "Safety check",
  create_chore: "Added task",
  update_chore: "Updated task",
  start_chore: "Started a chore",
  official_grade: "Official grade",
  whatsapp_via_photon: "WhatsApp message",
  duplicate_payment_check: "Already-paid check",
};

const ERRAND_ORDER = ["cancel", "pay", "dispute", "booking"] as const;

function readable(task: string): string {
  const text = task.replace(/-/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function detail(entry: ToolEvent): string {
  const task = entry.args.task ?? entry.result.task;
  if (entry.name === "official_grade") {
    const failed = (entry.result.failed as string[] | undefined) ?? [];
    return failed.length > 0 ? `Not passed: ${failed.join(", ")}` : "Passed 1 of 1";
  }
  if (entry.name === "duplicate_payment_check")
    return `Stopped a repeat payment${task ? `: ${readable(String(task))}` : ""}`;
  if (entry.name === "whatsapp_via_photon") return entry.result.sent ? "Sent to your phone" : "Not sent";
  if (typeof task === "string" && task) return readable(task);
  return Object.entries(entry.args)
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(" · ");
}

export function PlaybookWorkspace({
  lessons,
  onToggleLesson,
  toolLog,
  onClearLog,
  onBack,
}: PlaybookWorkspaceProps) {
  const enabledCount = lessons.filter((l) => l.enabled).length;
  const [openRule, setOpenRule] = useState<string | null>(null);
  const errands = ERRAND_ORDER.map((type) => {
    const rows = BENCHMARK_TASKS.filter((row) => row.choreType === type);
    return { type, rows, passed: rows.filter((row) => row.trustedCompletion).length };
  }).filter((group) => group.rows.length > 0);

  return (
    <div className="h-full overflow-y-auto px-4 py-6 sm:px-8">
      <div className="mx-auto max-w-5xl space-y-8">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-medium text-[#6E5442] transition-colors hover:bg-[#F5E9D8] hover:text-[#3A2618] dark:text-[#C4AE9A] dark:hover:bg-[#2C2119] dark:hover:text-[#FFF8EE]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Back</span>
          </button>
        </div>

        <div className="flex flex-col justify-between gap-4 border-b border-[#EBDEC9] pb-5 sm:flex-row sm:items-center dark:border-[#35281E]">
          <div className="flex items-center gap-4">
            <div className="hidden h-16 w-16 shrink-0 overflow-hidden rounded-2xl border border-[#E6D4BC] bg-gradient-to-br from-[#FFF2DC] to-[#FFFDF9] p-1 sm:block dark:border-[#3D2E22] dark:from-[#2C2119] dark:to-[#221913]">
              <TabbyImage
                src={TABBY_ASSETS.research}
                alt="Tabby holding a magnifying glass and checklist"
                className="h-full w-full object-contain"
              />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold tracking-tight text-[#3A2618] dark:text-[#FFF8EE]">
                Skills &amp; History
              </h1>
              <p className="mt-1 text-sm text-[#6E5442] dark:text-[#BBA793]">
                What Tabby learned from its own mistakes, what it can do today,
                and what it did for you.
              </p>
            </div>
          </div>
          <p className="font-mono tabular-nums text-xs text-[#8B6F5C] dark:text-[#A9927E]">
            {enabledCount} lessons in use
          </p>
        </div>

        <section className="space-y-3">
          <div>
            <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
              What Tabby has learned
            </h2>
            <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
              Each one came from a real mistake, and was kept only after the official grader scored it better. Switch one off and Tabby runs your next chat chore without it.
            </p>
          </div>
          <ul className="tabby-card divide-y divide-[#EFE3D2] overflow-hidden rounded-2xl border border-[#E6D4BC] bg-white dark:divide-[#35281E] dark:border-[#3D2E22] dark:bg-[#221913]">
            {lessons.map((lesson) => {
              const open = openRule === lesson.id;
              return (
                <li key={lesson.id} className="px-5 py-4">
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <h3 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                        {lesson.title}
                      </h3>
                      <p className="mt-0.5 text-sm text-[#573F2E] dark:text-[#DFCBB8]">
                        {lesson.plain ?? lesson.rule}
                      </p>
                      {lesson.why && (
                        <p className="mt-1 text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                          <span className="font-semibold">Learned when:</span> {lesson.why}
                        </p>
                      )}
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1.5">
                      <button
                        type="button"
                        role="switch"
                        aria-checked={lesson.enabled}
                        aria-label={`${lesson.enabled ? "Turn off" : "Turn on"}: ${lesson.title}`}
                        onClick={() => onToggleLesson(lesson.id)}
                        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F] ${
                          lesson.enabled ? "bg-[#2A9D8F]" : "bg-[#DFD0BC] dark:bg-[#3F3126]"
                        }`}
                      >
                        <span
                          className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                            lesson.enabled ? "translate-x-6" : "translate-x-1"
                          }`}
                        />
                      </button>
                      <span className="text-xs font-semibold text-[#6E5442] dark:text-[#C4AE9A]">
                        {lesson.enabled ? "In use" : "Off for new chores"}
                      </span>
                      {lesson.evidence && (
                        <span className="font-mono tabular-nums text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                          {lesson.evidence}
                        </span>
                      )}
                    </div>
                  </div>
                  {lesson.plain && (
                    <div className="mt-2">
                      <button
                        type="button"
                        aria-expanded={open}
                        onClick={() => setOpenRule(open ? null : lesson.id)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-[#1F7A6F] hover:underline dark:text-[#52C4B6]"
                      >
                        <ChevronDown
                          className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`}
                          aria-hidden="true"
                        />
                        {open ? "Hide the exact rule" : "Show the exact rule"}
                      </button>
                      {open && (
                        <p className="mt-2 rounded-xl border border-[#EBDEC9] bg-[#FAF2E6] px-3 py-2 text-xs leading-relaxed text-[#573F2E] dark:border-[#35281E] dark:bg-[#1B1410] dark:text-[#DFCBB8]">
                          {lesson.rule}
                        </p>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>

        <section className="space-y-3">
          <div>
            <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
              What Tabby can do today
            </h2>
            <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
              Chores it has finished in a real browser and had checked by the official grader.
            </p>
          </div>
          <ul className="tabby-card divide-y divide-[#EFE3D2] overflow-hidden rounded-2xl border border-[#E6D4BC] bg-white dark:divide-[#35281E] dark:border-[#3D2E22] dark:bg-[#221913]">
            {errands.map((group) => (
              <li key={group.type} className="px-5 py-4">
                <div className="flex items-baseline justify-between gap-4">
                  <h3 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                    {CHORE_TYPE_META[group.type].label}
                  </h3>
                  <span className="font-mono tabular-nums text-xs font-semibold text-[#1F7A6F] dark:text-[#52C4B6]">
                    {group.passed} of {group.rows.length} verified
                  </span>
                </div>
                <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1.5">
                  {group.rows.map((row) => (
                    <li
                      key={row.task}
                      className="inline-flex items-center gap-1.5 text-sm text-[#573F2E] dark:text-[#DFCBB8]"
                    >
                      {row.trustedCompletion ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#2A9D8F]" aria-label="Verified" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5 text-red-600 dark:text-red-400" aria-label="Not passed" />
                      )}
                      {readable(row.task)}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
            {errands.length === 0 && (
              <li className="px-5 py-4 text-sm text-[#6E5442] dark:text-[#BBA793]">No graded chores yet.</li>
            )}
          </ul>
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Recent Activity
              </h2>
              <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
                What Tabby did when you asked it for something in chat.
              </p>
            </div>
            {toolLog.length > 0 && (
              <button
                type="button"
                onClick={onClearLog}
                className="text-xs font-medium text-[#8B6F5C] hover:text-[#3A2618] hover:underline dark:text-[#A9927E] dark:hover:text-[#FFF8EE]"
              >
                Clear history
              </button>
            )}
          </div>

          {toolLog.length === 0 ? (
            <div className="rounded-2xl border border-[#E6D4BC] bg-white p-6 text-sm text-[#6E5442] dark:border-[#3D2E22] dark:bg-[#221913] dark:text-[#BBA793]">
              No activity recorded yet. Ask Tabby to help with a task in Chat
              and her steps will show up here.
            </div>
          ) : (
            <div className="tabby-card overflow-hidden rounded-2xl border border-[#E6D4BC] bg-white dark:border-[#3D2E22] dark:bg-[#221913]">
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#EBDEC9] bg-[#FAF2E6] font-medium text-[#6E5442] dark:border-[#35281E] dark:bg-[#1B1410] dark:text-[#A9927E]">
                      <th className="py-2.5 pr-3 pl-4">Action</th>
                      <th className="px-3 py-2.5">Details</th>
                      <th className="px-3 py-2.5">Result</th>
                      <th className="py-2.5 pr-4 pl-3 text-right">Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EFE3D2] dark:divide-[#35281E]">
                    {toolLog.map((entry) => (
                      <tr key={entry.id}>
                        <td className="py-3 pr-3 pl-4 font-medium text-[#3A2618] whitespace-nowrap dark:text-[#FFF8EE]">
                          {FRIENDLY_TOOL_NAMES[entry.name] ?? entry.name}
                        </td>
                        <td className="max-w-md truncate px-3 py-3 text-[#6E5442] dark:text-[#BBA793]">
                          {detail(entry)}
                        </td>
                        <td
                          className={`px-3 py-3 font-medium whitespace-nowrap ${
                            entry.status === "completed"
                              ? "text-[#1F7A6F] dark:text-[#52C4B6]"
                              : "text-red-700 dark:text-red-400"
                          }`}
                        >
                          {entry.status === "completed" ? "Done" : entry.name === "duplicate_payment_check" ? "Blocked" : "Did not pass"}
                        </td>
                        <td className="py-3 pr-4 pl-3 text-right font-mono tabular-nums text-[#6E5442] whitespace-nowrap dark:text-[#BBA793]">
                          {entry.timestamp}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
