import { ArrowLeft } from "lucide-react";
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
};

export function PlaybookWorkspace({
  lessons,
  onToggleLesson,
  toolLog,
  onClearLog,
  onBack,
}: PlaybookWorkspaceProps) {
  const enabledCount = lessons.filter((l) => l.enabled).length;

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
                Choose the habits Tabby follows, see what she’s great at, and
                review recent steps she took for you.
              </p>
            </div>
          </div>
          <p className="font-mono tabular-nums text-xs text-[#8B6F5C] dark:text-[#A9927E]">
            {enabledCount} / {lessons.length} habits active
          </p>
        </div>

        <section className="space-y-3">
          <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
            Smart Habits
          </h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {lessons.map((lesson) => (
              <div
                key={lesson.id}
                className="tabby-card flex flex-col justify-between rounded-2xl border border-[#E6D4BC] bg-gradient-to-b from-white to-[#FFF9EE] p-5 dark:border-[#3D2E22] dark:from-[#261D17] dark:to-[#221913]"
              >
                <div>
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <h3 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                        {lesson.title}
                      </h3>
                      <p className="mt-0.5 text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                        {lesson.evidence}
                      </p>
                    </div>

                    <button
                      type="button"
                      role="switch"
                      aria-checked={lesson.enabled}
                      aria-label={`Toggle ${lesson.title}`}
                      onClick={() => onToggleLesson(lesson.id)}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F] ${
                        lesson.enabled
                          ? "bg-[#2A9D8F]"
                          : "bg-[#DFD0BC] dark:bg-[#3F3126]"
                      }`}
                    >
                      <span
                        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                          lesson.enabled ? "translate-x-6" : "translate-x-1"
                        }`}
                      />
                    </button>
                  </div>

                  <p className="mt-3 text-sm leading-relaxed text-[#573F2E] dark:text-[#DFCBB8]">
                    {lesson.rule}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-3">
          <div>
            <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
              Everyday Things Tabby Handles
            </h2>
            <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
              Examples of common errands Tabby is ready to take off your plate.
            </p>
          </div>
          <div className="tabby-card overflow-hidden rounded-2xl border border-[#E6D4BC] bg-white dark:border-[#3D2E22] dark:bg-[#221913]">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#EBDEC9] bg-[#FAF2E6] font-medium text-[#6E5442] dark:border-[#35281E] dark:bg-[#1B1410] dark:text-[#A9927E]">
                    <th className="py-2.5 pr-3 pl-4">Errand</th>
                    <th className="px-3 py-2.5">Category</th>
                    <th className="py-2.5 pr-4 pl-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFE3D2] dark:divide-[#35281E]">
                  {BENCHMARK_TASKS.map((row) => (
                    <tr key={row.task}>
                      <td className="py-2.5 pr-3 pl-4 font-medium text-[#3A2618] whitespace-nowrap dark:text-[#FFF8EE]">
                        {row.task}
                      </td>
                      <td className="px-3 py-2.5 text-[#573F2E] whitespace-nowrap dark:text-[#DFCBB8]">
                        {CHORE_TYPE_META[row.choreType].label}
                      </td>
                      <td className="py-2.5 pr-4 pl-3 text-right font-medium text-[#1F7A6F] whitespace-nowrap dark:text-[#52C4B6]">
                        {row.browser}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Recent Activity
              </h2>
              <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
                Every check or task update Tabby makes during your chats appears
                here.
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
                          {Object.entries(entry.args)
                            .map(([k, v]) => `${k}: ${String(v)}`)
                            .join(" · ")}
                        </td>
                        <td
                          className={`px-3 py-3 font-medium whitespace-nowrap ${
                            entry.status === "completed"
                              ? "text-[#1F7A6F] dark:text-[#52C4B6]"
                              : "text-red-700 dark:text-red-400"
                          }`}
                        >
                          {entry.status === "completed"
                            ? "Done"
                            : "Paused by safety"}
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
