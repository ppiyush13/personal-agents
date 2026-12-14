import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { STARTER_PROMPTS, TABBY_ASSETS } from "../data/defaults";
import type {
  ChatMessage,
  PlaybookLesson,
  ToolEvent,
  WorkspaceView,
} from "../types/agent";
import { MarkdownProse } from "./MarkdownProse";
import { TabbyImage } from "./TabbyAvatar";

interface ChatWorkspaceProps {
  mode: "home" | "chat";
  messages: ChatMessage[];
  isSending: boolean;
  runStatus?: { title: string; stage: string } | null;
  errorBanner: string | null;
  onDismissError: () => void;
  onSendMessage: (text: string) => void;
  onBackHome: () => void;
  lessons: PlaybookLesson[];
  approvalCapDollars: string;
  onNavigateView: (view: WorkspaceView) => void;
}

const FRIENDLY_TOOL_NAMES: Record<string, string> = {
  check_policy_control: "Safety check",
  create_chore: "Added task",
  update_chore: "Updated task",
  start_chore: "Started the chore",
  official_grade: "Official grade",
  whatsapp_via_photon: "WhatsApp message",
  duplicate_payment_check: "Already-paid check",
};

function ToolActivityTrace({ events }: { events: ToolEvent[] }) {
  const [expanded, setExpanded] = useState(false);

  if (events.length === 0) return null;
  // A stopped step means the action was not taken: say so in red, with a cross.
  const stopped = events.filter((e) => e.status !== "completed").length;

  return (
    <div
      className={`mt-3 rounded-xl border ${
        stopped > 0
          ? "border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/30"
          : "border-[#E8D8C3] bg-[#FDF7EC] dark:border-[#3D2E22] dark:bg-[#271E17]"
      }`}
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-3.5 py-2 text-left text-xs font-medium text-[#573F2E] hover:text-[#3A2618] dark:text-[#DFCBB8] dark:hover:text-[#FFF8EE]"
      >
        <span className="flex items-center gap-2">
          {stopped > 0 ? (
            <XCircle
              className="h-4 w-4 text-red-600 dark:text-red-400"
              aria-hidden="true"
            />
          ) : (
            <ShieldCheck
              className="h-3.5 w-3.5 text-[#2A9D8F] dark:text-[#52C4B6]"
              aria-hidden="true"
            />
          )}
          <span className={stopped > 0 ? "text-red-800 dark:text-red-200" : ""}>
            {stopped > 0
              ? "Not done: Tabby stopped here"
              : `Tabby checked ${events.length} ${events.length === 1 ? "step" : "steps"}`}
          </span>
          <span className="text-[#B79D88]" aria-hidden="true">
            ·
          </span>
          <span className="text-[11px] text-[#8B6F5C] dark:text-[#A9927E]">
            {events
              .map((e) => FRIENDLY_TOOL_NAMES[e.name] ?? e.name)
              .join(", ")}
          </span>
        </span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-[#8B6F5C]" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-[#8B6F5C]" />
        )}
      </button>

      {expanded && (
        <div className="divide-y divide-[#EBDEC9] border-t border-[#EBDEC9] dark:divide-[#3D2E22] dark:border-[#3D2E22]">
          {events.map((event) => (
            <div key={event.id} className="px-3.5 py-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[#3A2618] dark:text-[#FFF8EE]">
                  {FRIENDLY_TOOL_NAMES[event.name] ?? event.name}
                </span>
                <span className="font-mono tabular-nums text-[11px] text-[#8B6F5C] dark:text-[#A9927E]">
                  {event.status === "completed" ? "Done" : "❌ Stopped"} ·{" "}
                  {event.timestamp}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-[#6E5442] break-words dark:text-[#C4AE9A]">
                {typeof event.args.task === "string" && event.args.task
                  ? String(event.args.task).replace(/-/g, " ")
                  : Object.entries(event.args)
                      .map(([k, v]) => `${k}: ${String(v)}`)
                      .join(" · ")}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatWorkspace({
  mode,
  messages,
  isSending,
  runStatus = null,
  errorBanner,
  onDismissError,
  onSendMessage,
  onBackHome,
  lessons,
  approvalCapDollars,
  onNavigateView,
}: ChatWorkspaceProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);
  const enabledLessonsCount = lessons.filter((l) => l.enabled).length;

  const showHomeScreen = mode === "home" || messages.length === 0;

  useEffect(() => {
    if (!showHomeScreen) {
      endRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages.length, isSending, showHomeScreen]);

  function handleSubmit() {
    const trimmed = draft.trim();
    if (!trimmed || isSending) return;
    setDraft("");
    onSendMessage(trimmed);
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
        <div className="mx-auto max-w-4xl">
          {errorBanner && (
            <div
              role="alert"
              className="mb-6 flex items-start justify-between gap-3 rounded-2xl border border-red-200 bg-red-50/90 px-4 py-3 text-sm text-red-900 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
                <div>
                  <p className="font-medium">Unable to reach Tabby</p>
                  <p className="mt-0.5 text-xs text-red-800 dark:text-red-300">
                    {errorBanner}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onDismissError}
                className="text-xs font-medium underline underline-offset-2 hover:opacity-80"
              >
                Dismiss
              </button>
            </div>
          )}

          {showHomeScreen ? (
            <div className="space-y-8 pt-2">
              <div className="tabby-card grid grid-cols-1 items-stretch overflow-hidden rounded-2xl border border-[#E6D4BC] bg-gradient-to-br from-[#FFFFFF] via-[#FFFDF9] to-[#FFF2DC] md:grid-cols-12 dark:border-[#3D2E22] dark:from-[#261D17] dark:via-[#211913] dark:to-[#2D2118]">
                <div className="flex flex-col justify-between p-6 sm:p-8 md:col-span-7">
                  <div>
                    <p className="text-xs font-semibold text-[#1F7A6F] dark:text-[#52C4B6]">
                      Your personal cat assistant
                    </p>
                    <h1 className="mt-2 font-display text-2xl font-bold tracking-tight text-[#3A2618] text-balance sm:text-3xl dark:text-[#FFF8EE]">
                      Tabby keeps tabs, so you don’t have to.
                    </h1>
                    <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#6E5442] dark:text-[#D1BDA8]">
                      Hand off your everyday errands—subscriptions, bills,
                      refunds, bookings, and whatever else comes up. Tabby
                      always checks in before making big changes or spending
                      your money.
                    </p>
                  </div>

                  <div className="mt-6 flex flex-wrap items-center gap-4 border-t border-[#EBDEC9] pt-4 text-xs text-[#8B6F5C] dark:border-[#3A2C21] dark:text-[#A9927E]">
                    <span>Spend limit {approvalCapDollars}</span>
                    <span aria-hidden="true">·</span>
                    <span>{enabledLessonsCount} safety habits on</span>
                    <span aria-hidden="true">·</span>
                    <button
                      type="button"
                      onClick={() => onNavigateView("chores")}
                      className="font-medium text-[#3A2618] hover:text-[#2A9D8F] hover:underline dark:text-[#F5E6D3] dark:hover:text-[#52C4B6]"
                    >
                      View tasks
                    </button>
                    <span aria-hidden="true">·</span>
                    <button
                      type="button"
                      onClick={() => onNavigateView("policy")}
                      className="font-medium text-[#3A2618] hover:text-[#2A9D8F] hover:underline dark:text-[#F5E6D3] dark:hover:text-[#52C4B6]"
                    >
                      Safety rules
                    </button>
                    {messages.length > 0 && (
                      <>
                        <span aria-hidden="true">·</span>
                        <button
                          type="button"
                          onClick={() => onNavigateView("chat")}
                          className="font-medium text-[#1F7A6F] hover:underline dark:text-[#52C4B6]"
                        >
                          Resume active chat
                        </button>
                      </>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-center border-t border-[#EBDEC9] bg-gradient-to-b from-[#FFF6E5] to-[#FFEAD0]/70 p-6 md:col-span-5 md:border-t-0 md:border-l dark:border-[#3A2C21] dark:from-[#2B2017] dark:to-[#221913]">
                  <TabbyImage
                    src={TABBY_ASSETS.laptop}
                    alt="Tabby the ginger cat working at a laptop"
                    className="h-52 w-52 object-contain drop-shadow-[0_8px_16px_rgba(92,54,24,0.12)] sm:h-60 sm:w-60"
                    fallbackLabel="Tabby at her laptop"
                  />
                </div>
              </div>

              <div>
                <h2 className="mb-3 text-sm font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                  Ways Tabby can help
                </h2>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {STARTER_PROMPTS.map((item) => (
                    <button
                      key={item.title}
                      type="button"
                      onClick={() => onSendMessage(item.prompt)}
                      className="group flex flex-col items-start rounded-2xl border border-[#E8D8C3] bg-white p-4 text-left transition-all hover:border-[#F4A259] hover:bg-gradient-to-br hover:from-[#FFFDF9] hover:to-[#FFF3E0] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F] dark:border-[#3A2C21] dark:bg-[#221913] dark:hover:border-[#F4A259] dark:hover:from-[#2B2018] dark:hover:to-[#261C15]"
                    >
                      <span className="text-[11px] font-semibold text-[#1F7A6F] dark:text-[#52C4B6]">
                        {item.choreType}
                      </span>
                      <span className="mt-1 text-sm font-semibold text-[#3A2618] group-hover:text-[#1F7A6F] dark:text-[#FFF8EE] dark:group-hover:text-[#52C4B6]">
                        {item.title}
                      </span>
                      <span className="mt-1 text-xs leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                        {item.prompt}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-6">
              <div>
                <button
                  type="button"
                  onClick={onBackHome}
                  className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-medium text-[#6E5442] transition-colors hover:bg-[#F5E9D8] hover:text-[#3A2618] dark:text-[#C4AE9A] dark:hover:bg-[#2C2119] dark:hover:text-[#FFF8EE]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Back to Home</span>
                </button>
              </div>

              {messages.map((msg) => {
                const isUser = msg.role === "user";
                return (
                  <div
                    key={msg.id}
                    className={
                      isUser ? "flex justify-end" : "flex items-start gap-3.5"
                    }
                  >
                    {!isUser && (
                      <div className="mt-0.5 h-10 w-10 shrink-0 overflow-hidden rounded-xl border border-[#E6D4BC] bg-gradient-to-br from-[#FFF1DA] to-[#FFFDF9] p-0.5 dark:border-[#443326] dark:from-[#30231B] dark:to-[#221913]">
                        <TabbyImage
                          src={TABBY_ASSETS.support}
                          alt="Tabby"
                          className="h-full w-full object-contain"
                        />
                      </div>
                    )}

                    <div
                      className={
                        isUser
                          ? "max-w-[82%] rounded-2xl border border-[#E8D8C3] bg-gradient-to-b from-[#FAF0E1] to-[#F6E8D4] px-4 py-3 text-[15px] leading-relaxed text-[#3A2618] dark:border-[#443326] dark:from-[#32251C] dark:to-[#2A1F17] dark:text-[#FFF8EE]"
                          : "min-w-0 flex-1"
                      }
                    >
                      <div className="mb-1 flex items-center gap-2 text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                        <span className="font-semibold text-[#3A2618] dark:text-[#F5E6D3]">
                          {isUser ? "You" : "Tabby"}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span className="font-mono tabular-nums text-[11px]">
                          {msg.timestamp}
                        </span>
                      </div>

                      {isUser ? (
                        <p className="whitespace-pre-wrap">{msg.text}</p>
                      ) : (
                        <MarkdownProse content={msg.text} />
                      )}

                      {!isUser && msg.toolEvents && msg.toolEvents.length > 0 && (
                        <ToolActivityTrace events={msg.toolEvents} />
                      )}
                    </div>
                  </div>
                );
              })}

              {runStatus && !isSending && (
                <div
                  data-run-status
                  role="status"
                  className="ml-[54px] flex items-center gap-2 text-xs text-[#8B6F5C] dark:text-[#A9927E]"
                >
                  <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-[#F4A259]" aria-hidden="true" />
                  <span>
                    <span className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                      {runStatus.stage}
                    </span>
                    <span aria-hidden="true"> · </span>
                    {runStatus.title}
                  </span>
                </div>
              )}

              {isSending && (
                <div className="flex items-start gap-3.5">
                  <div className="mt-0.5 h-10 w-10 shrink-0 overflow-hidden rounded-xl border border-[#F4A259]/70 bg-gradient-to-br from-[#FFF1DA] to-[#FFFDF9] p-0.5 dark:border-[#F4A259]/50 dark:from-[#30231B] dark:to-[#221913]">
                    <TabbyImage
                      src={TABBY_ASSETS.idea}
                      alt="Tabby thinking"
                      className="h-full w-full object-contain animate-tabby-bob"
                    />
                  </div>
                  <div className="pt-1">
                    <p className="text-xs font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                      Tabby is looking into that…
                    </p>
                    <p className="mt-1 text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                      Checking your tasks and safety preferences
                    </p>
                  </div>
                </div>
              )}

              <div ref={endRef} />
            </div>
          )}
        </div>
      </div>

      <div className="border-t border-[#EBDEC9] bg-[#FFFDF9] px-4 py-3.5 sm:px-8 dark:border-[#35281E] dark:bg-[#201813]">
        <div className="mx-auto max-w-4xl">
          <div className="rounded-2xl border border-[#E4D3BC] bg-[#FAF3E8] p-2.5 transition-colors focus-within:border-[#2A9D8F] focus-within:bg-white dark:border-[#3D2E22] dark:bg-[#19130F] dark:focus-within:border-[#2A9D8F] dark:focus-within:bg-[#251C16]">
            <label htmlFor="tabby-composer" className="sr-only">
              Ask Tabby to help with a task
            </label>
            <textarea
              id="tabby-composer"
              rows={2}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit();
                }
              }}
              placeholder="Tell Tabby what you need done—cancel a subscription, check a bill, chase a refund, or book a trip…"
              className="w-full resize-none bg-transparent px-1.5 py-1 text-sm text-[#3A2618] placeholder:text-[#9A7D67] focus:outline-none dark:text-[#FFF8EE] dark:placeholder:text-[#8E7663]"
            />
            <div className="mt-2 flex items-center justify-between gap-4 border-t border-[#EBDEC9] pt-2 dark:border-[#35281E]">
              <div className="flex items-center gap-3 text-xs text-[#8B6F5C] dark:text-[#A9927E]">
                <button
                  type="button"
                  onClick={() => onNavigateView("playbook")}
                  className="hover:text-[#3A2618] hover:underline dark:hover:text-[#FFF8EE]"
                >
                  {enabledLessonsCount} smart habits active
                </button>
                <span className="hidden sm:inline" aria-hidden="true">
                  ·
                </span>
                <span className="hidden sm:inline">Enter to send</span>
              </div>

              <button
                type="button"
                onClick={handleSubmit}
                disabled={isSending || !draft.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#2A9D8F] px-4 py-2 text-xs font-semibold text-white shadow-[0_3px_10px_-3px_rgba(42,157,143,0.45)] transition-colors hover:bg-[#238579] disabled:cursor-not-allowed disabled:opacity-45 whitespace-nowrap shrink-0"
              >
                <span>{isSending ? "Sending" : "Send"}</span>
                <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
