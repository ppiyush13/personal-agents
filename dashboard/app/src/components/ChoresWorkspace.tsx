import { useMemo, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  Circle,
  Clock,
  Play,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { CHORE_TYPE_META, TABBY_ASSETS } from "../data/defaults";
import type { ChoreItem, ChoreStatus, ChoreType } from "../types/agent";
import { TabbyImage } from "./TabbyAvatar";

interface ChoresWorkspaceProps {
  chores: ChoreItem[];
  onAddChore: (chore: Omit<ChoreItem, "id">) => void;
  onUpdateChore: (
    id: string,
    patch: Partial<Pick<ChoreItem, "status" | "confirmationCode">>
  ) => void;
  onDeleteChore: (id: string) => void;
  onRunChoreWithTabby: (prompt: string) => void;
  onBack: () => void;
  onInspectChore?: (chore: ChoreItem) => void;
}

type StatusFilter = "all" | ChoreStatus;

const STATUS_LABELS: Record<ChoreStatus, string> = {
  queued: "Up Next",
  in_progress: "Working on it",
  verified: "Done",
};

function formatCents(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

export function ChoresWorkspace({
  chores,
  onAddChore,
  onUpdateChore,
  onDeleteChore,
  onRunChoreWithTabby,
  onBack,
  onInspectChore,
}: ChoresWorkspaceProps) {
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");
  const [title, setTitle] = useState("");
  const [choreType, setChoreType] = useState<ChoreType>("cancel");
  const [service, setService] = useState("");
  const [dollars, setDollars] = useState("0.00");

  const counts = useMemo(() => {
    const queued = chores.filter((c) => c.status === "queued").length;
    const inProgress = chores.filter((c) => c.status === "in_progress").length;
    const verified = chores.filter((c) => c.status === "verified").length;
    return { all: chores.length, queued, in_progress: inProgress, verified };
  }, [chores]);

  const filteredChores = useMemo(() => {
    const q = search.trim().toLowerCase();
    return chores.filter((c) => {
      if (filter !== "all" && c.status !== filter) return false;
      if (
        q &&
        !c.title.toLowerCase().includes(q) &&
        !c.service.toLowerCase().includes(q) &&
        !CHORE_TYPE_META[c.choreType].label.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [chores, filter, search]);

  function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) return;
    const parsedDollars = Number.parseFloat(dollars);
    const amountCents =
      Number.isFinite(parsedDollars) && parsedDollars >= 0
        ? Math.round(parsedDollars * 100)
        : 0;
    onAddChore({
      title: trimmed,
      choreType,
      status: "queued",
      service: service.trim() || "Personal Account",
      amountCents,
    });
    setTitle("");
    setService("");
    setDollars("0.00");
  }

  function cycleStatus(chore: ChoreItem) {
    const next: ChoreStatus =
      chore.status === "queued"
        ? "in_progress"
        : chore.status === "in_progress"
          ? "verified"
          : "queued";
    onUpdateChore(chore.id, {
      status: next,
      confirmationCode:
        next === "verified" && !chore.confirmationCode
          ? `TB-${Math.random().toString(36).slice(2, 8).toUpperCase()}`
          : chore.confirmationCode,
    });
  }

  return (
    <div className="h-full overflow-y-auto px-4 py-6 sm:px-8">
      <div className="mx-auto max-w-5xl space-y-6">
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
                src={TABBY_ASSETS.checklist}
                alt="Tabby holding a checklist and pencil"
                className="h-full w-full object-contain"
              />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold tracking-tight text-[#3A2618] dark:text-[#FFF8EE]">
                Tasks &amp; Errands
              </h1>
              <p className="mt-1 text-sm text-[#6E5442] dark:text-[#BBA793]">
                Keep track of subscriptions to cancel, bills to pay, refunds to
                follow up on, or bookings to sort out.
              </p>
            </div>
          </div>
        </div>

        <form
          onSubmit={handleCreate}
          className="tabby-card grid grid-cols-1 gap-3 rounded-2xl border border-[#E6D4BC] bg-white p-4 sm:grid-cols-12 dark:border-[#3D2E22] dark:bg-[#221913]"
        >
          <div className="sm:col-span-4">
            <label htmlFor="new-chore-title" className="sr-only">
              Task description
            </label>
            <input
              id="new-chore-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="What should Tabby take care of?"
              className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-3 py-2 text-sm text-[#3A2618] placeholder:text-[#9A7D67] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
            />
          </div>
          <div className="sm:col-span-3">
            <label htmlFor="new-chore-type" className="sr-only">
              Task category
            </label>
            <select
              id="new-chore-type"
              value={choreType}
              onChange={(e) => setChoreType(e.target.value as ChoreType)}
              className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-3 py-2 text-sm text-[#3A2618] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
            >
              <option value="cancel">Subscriptions</option>
              <option value="pay">Bills &amp; Payments</option>
              <option value="dispute">Refunds &amp; Disputes</option>
              <option value="booking">Bookings &amp; Travel</option>
            </select>
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="new-chore-service" className="sr-only">
              Site or company
            </label>
            <input
              id="new-chore-service"
              type="text"
              value={service}
              onChange={(e) => setService(e.target.value)}
              placeholder="Company or site"
              className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-3 py-2 text-sm text-[#3A2618] placeholder:text-[#9A7D67] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
            />
          </div>
          <div className="sm:col-span-1">
            <label htmlFor="new-chore-amount" className="sr-only">
              Amount in dollars
            </label>
            <input
              id="new-chore-amount"
              type="number"
              min="0"
              step="0.01"
              value={dollars}
              onChange={(e) => setDollars(e.target.value)}
              placeholder="0.00"
              className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-2.5 py-2 font-mono tabular-nums text-sm text-[#3A2618] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
            />
          </div>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={!title.trim()}
              className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#2A9D8F] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#238579] disabled:cursor-not-allowed disabled:opacity-45 whitespace-nowrap"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Add Task</span>
            </button>
          </div>
        </form>

        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div className="inline-flex flex-wrap items-center gap-1 rounded-xl bg-[#F4E8D6] p-1 dark:bg-[#261D17]">
            {(["all", "queued", "in_progress", "verified"] as const).map(
              (tab) => {
                const label = tab === "all" ? "All" : STATUS_LABELS[tab];
                const active = filter === tab;
                return (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setFilter(tab)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                      active
                        ? "bg-[#FFFDF9] text-[#3A2618] shadow-xs dark:bg-[#3A2B20] dark:text-[#FFF8EE]"
                        : "text-[#6E5442] hover:text-[#3A2618] dark:text-[#BBA793] dark:hover:text-[#FFF8EE]"
                    }`}
                  >
                    {label}{" "}
                    <span className="ml-1 font-mono tabular-nums text-[#8B6F5C] dark:text-[#A9927E]">
                      {counts[tab]}
                    </span>
                  </button>
                );
              }
            )}
          </div>

          <div className="relative w-full sm:w-64">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#9A7D67]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tasks…"
              aria-label="Search tasks"
              className="w-full rounded-xl border border-[#E6D4BC] bg-white py-1.5 pr-3 pl-8 text-xs text-[#3A2618] placeholder:text-[#9A7D67] focus:border-[#2A9D8F] focus:outline-none dark:border-[#3D2E22] dark:bg-[#221913] dark:text-[#FFF8EE]"
            />
          </div>
        </div>

        {filteredChores.length === 0 ? (
          <div className="tabby-card grid grid-cols-1 items-stretch overflow-hidden rounded-2xl border border-[#E6D4BC] bg-gradient-to-br from-white to-[#FFF4E0] md:grid-cols-12 dark:border-[#3D2E22] dark:from-[#261D17] dark:to-[#221913]">
            <div className="flex flex-col justify-center p-6 sm:p-8 md:col-span-7">
              <h2 className="font-display text-xl font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                {chores.length === 0
                  ? "All caught up!"
                  : "No tasks match your search"}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                {chores.length === 0
                  ? "Add an errand above or head back to Chat whenever something new comes up."
                  : "Switch back to All tasks or clear your search filter."}
              </p>
              <div className="mt-5 flex flex-wrap gap-3">
                {filter !== "all" || search ? (
                  <button
                    type="button"
                    onClick={() => {
                      setFilter("all");
                      setSearch("");
                    }}
                    className="rounded-xl bg-[#2A9D8F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#238579]"
                  >
                    Show all tasks
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={onBack}
                    className="rounded-xl bg-[#2A9D8F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#238579]"
                  >
                    Go back
                  </button>
                )}
              </div>
            </div>
            <div className="flex items-center justify-center border-t border-[#EBDEC9] bg-gradient-to-b from-[#FFF6E5] to-[#FFEAD0]/60 p-6 md:col-span-5 md:border-t-0 md:border-l dark:border-[#3A2C21] dark:from-[#2B2017] dark:to-[#221913]">
              <TabbyImage
                src={TABBY_ASSETS.celebrate}
                alt="Tabby celebrating with confetti and a golden star"
                className="h-48 w-48 object-contain"
              />
            </div>
          </div>
        ) : (
          <div className="tabby-card overflow-hidden rounded-2xl border border-[#E6D4BC] bg-white dark:border-[#3D2E22] dark:bg-[#221913]">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[#EBDEC9] bg-[#FAF2E6] text-xs font-medium text-[#6E5442] dark:border-[#35281E] dark:bg-[#1B1410] dark:text-[#A9927E]">
                    <th className="py-2.5 pr-3 pl-4">Task</th>
                    <th className="px-3 py-2.5">Category</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5">Confirmation</th>
                    <th className="px-3 py-2.5 text-right">Amount</th>
                    <th className="py-2.5 pr-4 pl-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFE3D2] dark:divide-[#35281E]">
                  {filteredChores.map((chore) => {
                    const isDone = chore.status === "verified";
                    const StatusIcon =
                      chore.status === "verified"
                        ? CheckCircle2
                        : chore.status === "in_progress"
                          ? Clock
                          : Circle;
                    const statusColor =
                      chore.status === "verified"
                        ? "text-[#1F7A6F] dark:text-[#52C4B6]"
                        : chore.status === "in_progress"
                          ? "text-[#B85A18] dark:text-[#F4A259]"
                          : "text-[#8B6F5C] dark:text-[#A9927E]";

                    return (
                      <tr
                        key={chore.id}
                        onClick={(event) => {
                          const target = event.target as HTMLElement;
                          if (!chore.task || target.closest("a, input, select, [aria-label^='Delete'], [aria-label^='Remove']")) return;
                          onInspectChore?.(chore);
                        }}
                        className={`transition-colors hover:bg-[#FFF9EE] dark:hover:bg-[#2A1F17] ${
                          chore.task ? "cursor-pointer" : ""
                        }`}
                      >
                        <td className="py-3 pr-3 pl-4">
                          <button
                            type="button"
                            onClick={() => cycleStatus(chore)}
                            className="flex items-start gap-2.5 text-left"
                          >
                            <StatusIcon
                              className={`mt-0.5 h-4 w-4 shrink-0 ${statusColor}`}
                              aria-hidden="true"
                            />
                            <div>
                              <p
                                className={
                                  isDone
                                    ? "font-medium text-[#8B6F5C] dark:text-[#A9927E]"
                                    : "font-medium text-[#3A2618] dark:text-[#FFF8EE]"
                                }
                              >
                                {chore.title}
                              </p>
                              <p className="text-xs text-[#8B6F5C] dark:text-[#98806D]">
                                {chore.service}
                              </p>
                            </div>
                          </button>
                        </td>
                        <td className="px-3 py-3 text-xs font-medium text-[#6E5442] whitespace-nowrap dark:text-[#DFCBB8]">
                          {CHORE_TYPE_META[chore.choreType].label}
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => cycleStatus(chore)}
                            className={`text-xs font-medium hover:underline ${statusColor}`}
                          >
                            {STATUS_LABELS[chore.status]}
                          </button>
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-[#6E5442] whitespace-nowrap dark:text-[#BBA793]">
                          {chore.confirmationCode || "—"}
                        </td>
                        <td className="px-3 py-3 text-right font-mono tabular-nums text-xs text-[#3A2618] whitespace-nowrap dark:text-[#FFF8EE]">
                          {formatCents(chore.amountCents)}
                        </td>
                        <td className="py-3 pr-4 pl-2 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            {!isDone && (
                              <button
                                type="button"
                                onClick={() =>
                                  onRunChoreWithTabby(
                                    `Please help me handle this task for "${chore.service}": ${chore.title}`
                                  )
                                }
                                title="Ask Tabby to handle this"
                                className="inline-flex items-center gap-1 rounded-lg border border-[#E6D4BC] bg-[#FFFDF9] px-2.5 py-1 text-xs font-medium text-[#1F7A6F] transition-colors hover:border-[#2A9D8F] hover:bg-[#EBF7F5] dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#52C4B6] dark:hover:bg-[#1D2D2A]"
                              >
                                <Play className="h-3 w-3" aria-hidden="true" />
                                <span>Ask Tabby</span>
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => onDeleteChore(chore.id)}
                              aria-label={`Delete task ${chore.title}`}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[#9A7D67] transition-colors hover:bg-[#FAF1E4] hover:text-red-600 dark:hover:bg-[#33261C] dark:hover:text-red-400"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
