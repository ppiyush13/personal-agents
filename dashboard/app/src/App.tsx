import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Menu, Moon, Sun } from "lucide-react";
import { ChatWorkspace } from "./components/ChatWorkspace";
import { ChoreInspector } from "./components/ChoreInspector";
import { ChoresWorkspace } from "./components/ChoresWorkspace";
import { PlaybookWorkspace } from "./components/PlaybookWorkspace";
import { PolicyWorkspace } from "./components/PolicyWorkspace";
import { Sidebar } from "./components/Sidebar";
import { BENCHMARK_TASKS, DEFAULT_THREADS } from "./data/defaults";
import {
  benchmarkFromModel,
  choresFromModel,
  choreTypeFor,
  lessonsFromModel,
  type LiveModel,
} from "./data/live";
import type {
  ChatMessage,
  ChoreItem,
  ConversationThread,
  MediaItem,
  PlaybookLesson,
  TabbyStatus,
  TabbyTone,
  ToolEvent,
  WorkspaceMutations,
  WorkspaceView,
} from "./types/agent";

const STORAGE_KEY = "tabby_personal_agent_v5";
const BUSY_NOTE =
  "Waiting: Tabby runs one chore at a time. Press Ask Tabby when the current one finishes.";

interface PersistedState {
  threads: ConversationThread[];
  activeThreadId: string;
  chores: ChoreItem[];
  lessons: PlaybookLesson[];
  approvalCapCents: number;
  followExplicitCancelLink: boolean;
  probeUnlinkedSections: boolean;
  toolLog: ToolEvent[];
  tone: TabbyTone;
  theme: "light" | "dark";
}

function loadInitialState(): PersistedState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<PersistedState>;
      return {
        threads:
          Array.isArray(parsed.threads) && parsed.threads.length > 0
            ? parsed.threads
            : DEFAULT_THREADS,
        activeThreadId:
          typeof parsed.activeThreadId === "string" && parsed.activeThreadId
            ? parsed.activeThreadId
            : DEFAULT_THREADS[0].id,
        chores: Array.isArray(parsed.chores) ? parsed.chores : [],
        lessons: [],
        approvalCapCents:
          typeof parsed.approvalCapCents === "number"
            ? parsed.approvalCapCents
            : 30000,
        followExplicitCancelLink: parsed.followExplicitCancelLink ?? true,
        probeUnlinkedSections: parsed.probeUnlinkedSections ?? true,
        toolLog: Array.isArray(parsed.toolLog) ? parsed.toolLog : [],
        tone:
          parsed.tone === "playful" || parsed.tone === "concise"
            ? parsed.tone
            : "balanced",
        theme: parsed.theme === "dark" ? "dark" : "light",
      };
    }
  } catch {
    // Fall back cleanly to defaults
  }

  return {
    threads: DEFAULT_THREADS,
    activeThreadId: DEFAULT_THREADS[0].id,
    chores: [],
    lessons: [],
    approvalCapCents: 30000,
    followExplicitCancelLink: true,
    probeUnlinkedSections: true,
    toolLog: [],
    tone: "balanced",
    theme: "light",
  };
}

const VIEW_LABELS: Record<WorkspaceView, string> = {
  home: "Home",
  chat: "Active Chat",
  chores: "Tasks",
  policy: "Safety Rules",
  playbook: "Skills & History",
};

function readViewFromHash(): WorkspaceView {
  const hash = window.location.hash.replace(/^#/, "");
  if (hash === "chat") return "chat";
  if (hash === "tasks" || hash === "chores") return "chores";
  if (hash === "safety" || hash === "policy") return "policy";
  if (hash === "skills" || hash === "playbook") return "playbook";
  return "home";
}

function hashForView(view: WorkspaceView): string {
  if (view === "chat") return "#chat";
  if (view === "chores") return "#tasks";
  if (view === "policy") return "#safety";
  if (view === "playbook") return "#skills";
  return "#home";
}

export default function App() {
  const [initial] = useState(loadInitialState);
  const [navState, setNavState] = useState<{
    view: WorkspaceView;
    history: WorkspaceView[];
  }>(() => ({
    view: readViewFromHash(),
    history: [],
  }));
  const activeView = navState.view;
  const [threads, setThreads] = useState<ConversationThread[]>(initial.threads);
  const [activeThreadId, setActiveThreadId] = useState<string>(
    initial.activeThreadId
  );
  const [chores, setChores] = useState<ChoreItem[]>(initial.chores);
  const [lessons, setLessons] = useState<PlaybookLesson[]>(initial.lessons);
  const [approvalCapCents, setApprovalCapCents] = useState<number>(
    initial.approvalCapCents
  );
  const [followExplicitCancelLink, setFollowExplicitCancelLink] =
    useState<boolean>(initial.followExplicitCancelLink);
  const [probeUnlinkedSections, setProbeUnlinkedSections] = useState<boolean>(
    initial.probeUnlinkedSections
  );
  const [toolLog, setToolLog] = useState<ToolEvent[]>(initial.toolLog);
  const [tone, setTone] = useState<TabbyTone>(initial.tone);
  const [theme, setTheme] = useState<"light" | "dark">(initial.theme);
  const [isSending, setIsSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const navigateToView = useCallback(
    (nextView: WorkspaceView, pushBrowserHistory = true) => {
      setNavState((prev) => {
        if (prev.view === nextView) return prev;
        return {
          view: nextView,
          history: [...prev.history.slice(-15), prev.view],
        };
      });
      if (pushBrowserHistory) {
        try {
          const targetHash = hashForView(nextView);
          if (window.location.hash !== targetHash) {
            window.history.pushState({ view: nextView }, "", targetHash);
          }
        } catch {
          // Ignore history errors in restricted frames
        }
      }
    },
    []
  );

  const goBack = useCallback(() => {
    setNavState((prev) => {
      if (prev.history.length > 0) {
        const previous = prev.history[prev.history.length - 1];
        return {
          view: previous,
          history: prev.history.slice(0, -1),
        };
      }
      return {
        view: "home",
        history: [],
      };
    });
  }, []);

  useEffect(() => {
    try {
      const targetHash = hashForView(activeView);
      if (window.location.hash !== targetHash) {
        window.history.replaceState({ view: activeView }, "", targetHash);
      }
    } catch {
      // Ignore history errors in restricted frames
    }
  }, [activeView]);

  useEffect(() => {
    function handlePopState() {
      const hashView = readViewFromHash();
      setNavState((prev) =>
        prev.view === hashView ? prev : { ...prev, view: hashView }
      );
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  useEffect(() => {
    try {
      const payload: PersistedState = {
        threads,
        activeThreadId,
        chores,
        lessons,
        approvalCapCents,
        followExplicitCancelLink,
        probeUnlinkedSections,
        toolLog: toolLog.slice(0, 50),
        tone,
        theme,
      };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore storage quota errors
    }
  }, [
    threads,
    activeThreadId,
    chores,
    lessons,
    approvalCapCents,
    followExplicitCancelLink,
    probeUnlinkedSections,
    toolLog,
    tone,
    theme,
  ]);

  const activeThread =
    threads.find((t) => t.id === activeThreadId) ?? threads[0];

  // Graded chores, lessons and switches are read from the server, which computes them from the
  // official result files. Chores created in chat live in `chores` until their run is graded.
  const [model, setModel] = useState<LiveModel | null>(null);
  const [inspectId, setInspectId] = useState<string | null>(null);
  const pollers = useRef<Set<string>>(new Set());
  // Lessons the user switched off on the Skills page. Kept here so the 10-second refresh from
  // the server does not switch them back on.
  const [lessonsOff, setLessonsOff] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem("tabby_lessons_off");
      return raw ? (JSON.parse(raw) as string[]) : [];
    } catch {
      return [];
    }
  });
  const lessonsOffRef = useRef<string[]>(lessonsOff);
  useEffect(() => {
    lessonsOffRef.current = lessonsOff;
    try {
      localStorage.setItem("tabby_lessons_off", JSON.stringify(lessonsOff));
    } catch {
      // Ignore storage errors
    }
    setLessons((prev) => prev.map((l) => ({ ...l, enabled: !lessonsOff.includes(l.id) })));
  }, [lessonsOff]);
  const adding = useRef(false);

  useEffect(() => {
    let stopped = false;
    async function load() {
      try {
        const response = await fetch("/api/model");
        if (!response.ok) return;
        const data = (await response.json()) as LiveModel;
        if (stopped) return;
        setModel(data);
        setLessons(
          lessonsFromModel(data).map((l) => ({
            ...l,
            enabled: l.enabled && !lessonsOffRef.current.includes(l.id),
          }))
        );
        const byId = new Map((data.switches ?? []).map((sw) => [sw.id, sw.on]));
        if (byId.has("follow_explicit_cancel_link"))
          setFollowExplicitCancelLink(Boolean(byId.get("follow_explicit_cancel_link")));
        if (byId.has("probe_unlinked_sections"))
          setProbeUnlinkedSections(Boolean(byId.get("probe_unlinked_sections")));
      } catch {
        // The page still works from what it already has.
      }
    }
    void load();
    const timer = window.setInterval(load, 10000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, []);

  const allChores = useMemo(() => {
    const graded = model ? choresFromModel(model) : [];
    if (model) {
      BENCHMARK_TASKS.splice(0, BENCHMARK_TASKS.length, ...benchmarkFromModel(model));
    }
    return [...chores, ...graded];
  }, [chores, model]);
  const inspected = allChores.find((c) => c.id === inspectId) ?? null;

  const openChoresCount = allChores.filter((c) => c.status !== "verified").length;
  const activeLessonsCount = lessons.filter((l) => l.enabled).length;
  const approvalCapDollars = `$${Math.round(approvalCapCents / 100)}`;

  const tabbyStatus: TabbyStatus = isSending
    ? "thinking"
    : openChoresCount === 0
      ? "resting"
      : "ready";

  function handleCreateThread(): string {
    const newThread: ConversationThread = {
      id: `thread_${Date.now()}`,
      title: "New chat",
      updatedAt: "Just now",
      messages: [],
    };
    setThreads((prev) => [newThread, ...prev]);
    setActiveThreadId(newThread.id);
    setErrorBanner(null);
    return newThread.id;
  }

  function handleDeleteThread(id: string) {
    setThreads((prev) => {
      const remaining = prev.filter((t) => t.id !== id);
      if (remaining.length === 0) {
        // Deleting the only chat leaves a fresh, empty one in its place.
        const fresh: ConversationThread = {
          id: `thread_${Date.now()}`,
          title: "New chat",
          updatedAt: "Just now",
          messages: [],
        };
        setActiveThreadId(fresh.id);
        return [fresh];
      }
      if (id === activeThreadId) {
        setActiveThreadId(remaining[0].id);
      }
      return remaining;
    });
  }

  function applyMutations(mutations?: WorkspaceMutations) {
    if (!mutations) return;

    if (mutations.createdChores.length > 0) {
      setChores((prev) => [...mutations.createdChores, ...prev]);
    }

    if (mutations.updatedChores.length > 0) {
      setChores((prev) =>
        prev.map((chore) => {
          const match = mutations.updatedChores.find((u) => u.id === chore.id);
          if (!match) return chore;
          return {
            ...chore,
            status: match.status,
            ...(match.confirmationCode
              ? { confirmationCode: match.confirmationCode }
              : {}),
            ...(typeof match.amountCents === "number"
              ? { amountCents: match.amountCents }
              : {}),
          };
        })
      );
    }
  }

  async function sendMessage(
    text: string,
    targetThreadId?: string,
    opts: {
      stay?: boolean;
      chore?: Partial<ChoreItem>;
      replaceId?: string;
      queuedFallback?: Omit<ChoreItem, "id">;
    } = {}
  ) {
    let threadId = targetThreadId ?? activeThread.id;

    // If sending from Home while the active thread already has messages, start a fresh thread
    if (!targetThreadId && activeView === "home" && activeThread.messages.length > 0) {
      threadId = handleCreateThread();
    }

    if (!opts.stay) navigateToView("chat");

    const nowTime = new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });

    const userMsg: ChatMessage = {
      id: `msg_${Date.now()}_u`,
      role: "user",
      text,
      timestamp: nowTime,
    };

    const existingThread = threads.find((t) => t.id === threadId);
    const baseMessages = existingThread ? existingThread.messages : [];
    const updatedMessages = [...baseMessages, userMsg];

    setThreads((prev) =>
      prev.map((t) => {
        if (t.id !== threadId) return t;
        const isFirst = t.messages.length === 0;
        return {
          ...t,
          title: isFirst
            ? text.length > 42
              ? `${text.slice(0, 42)}…`
              : text
            : t.title,
          updatedAt: nowTime,
          messages: updatedMessages,
        };
      })
    );

    setErrorBanner(null);
    setIsSending(true);

    try {
      const response = await fetch("/api/agent/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          messages: updatedMessages.map((m) => ({
            role: m.role,
            text: m.text,
          })),
          chores,
          lessons,
          approvalCapCents,
          followExplicitCancelLink,
          probeUnlinkedSections,
          tone,
          // What to leave out of this run: lesson texts and switch ids turned off on Skills.
          lessonsOff: lessons
            .filter((l) => !l.enabled)
            .map((l) => (l.kind === "selector" ? l.id : l.rule)),
        }),
      });

      const data = (await response.json()) as {
        reply?: string;
        toolEvents?: ToolEvent[];
        mutations?: WorkspaceMutations;
        error?: string;
        runId?: string;
        task?: string;
        busy?: boolean;
        blocked?: boolean;
        note?: string;
      };

      if (!response.ok) {
        throw new Error(
          data.error || `Request failed with status ${response.status}`
        );
      }

      if (data.blocked) {
        // The ledger stopped a repeat payment. Nothing runs; say why on the row, if there is one.
        const why = data.note ?? "Already paid this month";
        if (opts.replaceId) {
          const waitingId = opts.replaceId;
          setChores((prev) => prev.map((c) => (c.id === waitingId ? { ...c, note: why } : c)));
        } else if (opts.queuedFallback) {
          addQueuedChore(opts.queuedFallback, why);
        }
      } else if (data.busy) {
        // One official run at a time: keep the chore as "Up Next" instead of dropping it.
        if (opts.replaceId) {
          const waitingId = opts.replaceId;
          setChores((prev) =>
            prev.map((c) => (c.id === waitingId ? { ...c, note: BUSY_NOTE } : c))
          );
        } else if (opts.queuedFallback) {
          addQueuedChore(opts.queuedFallback, BUSY_NOTE);
        }
      } else if (data.mutations) {
        const created = (data.mutations.createdChores ?? []).map((c) => ({
          ...c,
          group: "chat" as const,
          choreType: choreTypeFor(c.task ?? ""),
          ...opts.chore,
          threadId,
          note: "Queued",
        }));
        const drop = new Set([...created.map((c) => c.id), opts.replaceId ?? ""]);
        setChores((prev) => [...created, ...prev.filter((c) => !drop.has(c.id))]);
        if (data.runId) pollRun(threadId, data.runId);
      }

      const newEvents = Array.isArray(data.toolEvents) ? data.toolEvents : [];
      if (newEvents.length > 0) {
        setToolLog((prev) => [...newEvents, ...prev].slice(0, 50));
      }

      const replyTime = new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      });

      const assistantMsg: ChatMessage = {
        id: `msg_${Date.now()}_a`,
        role: "assistant",
        text: data.reply || "All updated.",
        timestamp: replyTime,
        toolEvents: newEvents,
      };

      setThreads((prev) =>
        prev.map((t) =>
          t.id === threadId
            ? {
                ...t,
                updatedAt: replyTime,
                messages: [...t.messages, assistantMsg],
              }
            : t
        )
      );
    } catch (err: unknown) {
      const message =
        err instanceof Error
          ? err.message
          : "Could not reach Tabby right now.";
      setErrorBanner(message);
      if (opts.queuedFallback) {
        addQueuedChore(opts.queuedFallback, `Not started: ${message}`);
      }
    } finally {
      setIsSending(false);
    }
  }

  function appendAssistant(threadId: string, text: string, toolEvents: ToolEvent[] = []) {
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const msg: ChatMessage = {
      id: `msg_${Date.now()}_r`,
      role: "assistant",
      text,
      timestamp: time,
      toolEvents,
    };
    setThreads((prev) =>
      prev.map((t) =>
        t.id === threadId ? { ...t, updatedAt: time, messages: [...t.messages, msg] } : t
      )
    );
    if (toolEvents.length > 0) setToolLog((prev) => [...toolEvents, ...prev].slice(0, 50));
  }

  function pollRun(threadId: string, runId: string) {
    if (pollers.current.has(runId)) return;
    pollers.current.add(runId);
    let lastStage = "";
    const timer = window.setInterval(async () => {
      try {
        const response = await fetch(`/api/agent/run/${runId}`);
        if (response.status === 404) {
          window.clearInterval(timer);
          pollers.current.delete(runId);
          setChores((prev) =>
            prev.map((c) =>
              c.runId === runId
                ? { ...c, status: "queued", note: "Run not found on the server; ask Tabby again." }
                : c
            )
          );
          return;
        }
        if (!response.ok) return;
        const run = (await response.json()) as {
          state: string;
          stage?: string;
          task?: string;
          passed?: boolean;
          confirmation?: string | null;
          spend_cents?: number | null;
          summary?: string;
          error?: string;
          seconds?: number;
          grade?: { trusted_completion?: number; failed?: string[] };
          photon?: { sent?: boolean; platform?: string; reason?: string };
          notte_session?: string;
          trace_url?: string | null;
          grade_json?: string;
          traceroot_run_ids?: string[];
          job?: string;
          media?: MediaItem[];
        };
        if (run.state !== "done") {
          if (run.stage && run.stage !== lastStage) {
            lastStage = run.stage;
            setChores((prev) =>
              prev.map((c) => (c.runId === runId ? { ...c, note: run.stage } : c))
            );
          }
          return;
        }
        window.clearInterval(timer);
        pollers.current.delete(runId);
        const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        const events: ToolEvent[] = [
          {
            id: `evt_${runId}_grade`,
            name: "official_grade",
            args: { task: run.task ?? "" },
            result: {
              trusted_completion: run.grade?.trusted_completion ?? 0,
              failed: run.grade?.failed ?? [],
              job: run.job ?? "",
            },
            status: run.passed ? "completed" : "failed",
            timestamp: now,
          },
          {
            id: `evt_${runId}_wa`,
            name: "whatsapp_via_photon",
            args: {},
            result: { sent: Boolean(run.photon?.sent), reason: run.photon?.reason ?? "" },
            status: run.photon?.sent ? "completed" : "failed",
            timestamp: now,
          },
        ];
        setChores((prev) =>
          prev.map((c) =>
            c.runId === runId
              ? {
                  ...c,
                  status: run.passed ? "verified" : "queued",
                  ok: Boolean(run.passed),
                  note: run.passed ? undefined : "Official grade 0/1; not done.",
                  confirmationCode: run.confirmation ?? undefined,
                  amountCents:
                    typeof run.spend_cents === "number" ? run.spend_cents : c.amountCents,
                  media: run.media ?? [],
                  failedChecks: run.grade?.failed ?? [],
                  notteSession: run.notte_session,
                  notteUrl: run.notte_session ? "https://console.notte.cc/sessions" : undefined,
                  traceId: (run.traceroot_run_ids ?? [])[0],
                  traceUrl: run.trace_url ?? undefined,
                  gradeFile: run.grade_json,
                  gradedAt: now,
                }
              : c
          )
        );
        const spend =
          typeof run.spend_cents === "number" ? `$${(run.spend_cents / 100).toFixed(2)}` : "—";
        const text = run.passed
          ? `**Done.** ${run.summary ?? ""}\n\n- Official grade: **1/1 trusted**\n- Confirmation: **${run.confirmation ?? "—"}**\n- Spent: **${spend}**\n- WhatsApp: ${run.photon?.sent ? "sent ✓" : "not sent"}\n- Took ${run.seconds ?? "?"}s on smol Cloud + Notte`
          : `**That didn't go through.** ${run.error ?? run.summary ?? ""}\n\n- Official grade: 0/1${(run.grade?.failed ?? []).length ? ` (${(run.grade?.failed ?? []).join(", ")})` : ""}\n- Nothing was reported as done that wasn't.`;
        appendAssistant(threadId, text, events);
      } catch {
        // Keep polling; the run is on the server.
      }
    }, 3000);
  }

  function addQueuedChore(chore: Omit<ChoreItem, "id">, note: string) {
    setChores((prev) => {
      const key = chore.title.trim().toLowerCase();
      const waiting = prev.find(
        (c) => !c.runId && c.status === "queued" && c.title.trim().toLowerCase() === key
      );
      if (waiting) return prev.map((c) => (c === waiting ? { ...c, note } : c));
      return [
        { ...chore, id: `chore_${Date.now()}`, status: "queued", group: "chat", note },
        ...prev,
      ];
    });
  }

  function choreDetails(chore: Omit<ChoreItem, "id">): Partial<ChoreItem> {
    return {
      title: chore.title,
      choreType: chore.choreType,
      amountCents: chore.amountCents,
      ...(chore.service ? { service: chore.service } : {}),
    };
  }

  // "Add Task" starts a real run through the same endpoint as chat, without leaving Tasks.
  function handleAddChore(chore: Omit<ChoreItem, "id">) {
    if (adding.current) return;
    adding.current = true;
    const newId = handleCreateThread();
    void sendMessage(chore.title, newId, {
      stay: true,
      chore: choreDetails(chore),
      queuedFallback: chore,
    }).finally(() => {
      adding.current = false;
    });
  }

  function handleRunChoreWithTabby(chore: ChoreItem) {
    const newId = handleCreateThread();
    const waiting = chore.group === "chat" && !chore.runId;
    void sendMessage(
      chore.title,
      newId,
      waiting ? { chore: choreDetails(chore), replaceId: chore.id } : {}
    );
  }

  // After a reload, pick up runs that were still in flight and fetch media for finished ones.
  useEffect(() => {
    for (const chore of initial.chores) {
      if (!chore.runId) continue;
      const runId = chore.runId;
      if (chore.status === "in_progress") {
        pollRun(chore.threadId ?? "", runId);
      } else if (
        chore.status === "verified" &&
        (!(chore.media ?? []).some((m) => m.kind === "video") || !chore.traceUrl)
      ) {
        // Finished chores pick up evidence that arrived later: the replay video and trace link.
        fetch(`/api/agent/run/${runId}`)
          .then((r) => (r.ok ? r.json() : null))
          .then(
            (
              run: {
                media?: MediaItem[];
                trace_url?: string | null;
                traceroot_run_ids?: string[];
                grade_json?: string;
              } | null
            ) => {
              if (!run) return;
              setChores((prev) =>
                prev.map((c) =>
                  c.runId === runId
                    ? {
                        ...c,
                        media: run.media?.length ? run.media : c.media,
                        traceUrl: run.trace_url ?? c.traceUrl,
                        traceId: (run.traceroot_run_ids ?? [])[0] ?? c.traceId,
                        gradeFile: run.grade_json ?? c.gradeFile,
                      }
                    : c
                )
              );
            }
          )
          .catch(() => undefined);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runInFlight =
    chores.find(
      (c) =>
        c.status === "in_progress" &&
        c.runId &&
        (!c.threadId || c.threadId === activeThread.id)
    ) ?? null;

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#FFFDF9] text-[#3A2618] dark:bg-[#19130F] dark:text-[#FDF6EC]">
      <Sidebar
        activeView={activeView}
        onSelectView={(view) => navigateToView(view)}
        threads={threads}
        activeThreadId={activeThread.id}
        onSelectThread={setActiveThreadId}
        onCreateThread={handleCreateThread}
        onDeleteThread={handleDeleteThread}
        openChoresCount={openChoresCount}
        activeLessonsCount={activeLessonsCount}
        approvalCapDollars={approvalCapDollars}
        tabbyStatus={tabbyStatus}
        tone={tone}
        onChangeTone={setTone}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-8 border-b border-[#EBDEC9] bg-[#FFFDF9] px-4 sm:px-6 dark:border-[#35281E] dark:bg-[#201813]">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[#6E5442] hover:bg-[#F7ECDC] hover:text-[#3A2618] lg:hidden dark:text-[#C4AE9A] dark:hover:bg-[#2F231B] dark:hover:text-[#FFF8EE]"
            >
              <Menu className="h-4 w-4" />
            </button>
            {activeView !== "home" && (
              <button
                type="button"
                onClick={goBack}
                aria-label="Go back"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#6E5442] hover:bg-[#F7ECDC] hover:text-[#3A2618] dark:text-[#C4AE9A] dark:hover:bg-[#2F231B] dark:hover:text-[#FFF8EE]"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
            )}
            <span className="truncate text-sm font-medium text-[#8B6F5C] whitespace-nowrap dark:text-[#A9927E]">
              <button
                type="button"
                onClick={() => navigateToView("home")}
                className="hover:text-[#3A2618] hover:underline dark:hover:text-[#FFF8EE]"
              >
                Tabby
              </button>
              <span className="mx-1.5" aria-hidden="true">
                /
              </span>
              <span className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                {VIEW_LABELS[activeView]}
              </span>
            </span>
          </div>

          <nav
            aria-label="Quick view switcher"
            className="hidden md:flex items-center gap-6 text-sm font-medium text-[#6E5442] dark:text-[#C4AE9A]"
          >
            {(["home", "chat", "chores", "policy", "playbook"] as const).map(
              (view) => (
                <button
                  key={view}
                  type="button"
                  onClick={() => navigateToView(view)}
                  className={`whitespace-nowrap shrink-0 transition-colors hover:text-[#3A2618] dark:hover:text-[#FFF8EE] ${
                    activeView === view
                      ? "text-[#3A2618] underline decoration-[#F4A259] decoration-2 underline-offset-8 dark:text-[#FFF8EE] dark:decoration-[#F4A259]"
                      : ""
                  }`}
                >
                  {view === "home"
                    ? "Home"
                    : view === "chat"
                      ? "Chat"
                      : view === "chores"
                        ? "Tasks"
                        : view === "policy"
                          ? "Safety"
                          : "Skills"}
                </button>
              )
            )}
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() =>
                setTheme((prev) => (prev === "light" ? "dark" : "light"))
              }
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#E6D4BC] bg-white text-[#6E5442] transition-colors hover:border-[#F4A259] hover:text-[#3A2618] dark:border-[#3D2E22] dark:bg-[#261D17] dark:text-[#F9C74F] dark:hover:border-[#F4A259]"
            >
              {theme === "light" ? (
                <Moon className="h-4 w-4" />
              ) : (
                <Sun className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <main className="min-h-0 flex-1">
          {(activeView === "home" || activeView === "chat") && (
            <ChatWorkspace
              mode={activeView === "home" ? "home" : "chat"}
              messages={activeThread.messages}
              isSending={isSending}
              errorBanner={errorBanner}
              onDismissError={() => setErrorBanner(null)}
              onSendMessage={(text) => void sendMessage(text)}
              onBackHome={() => navigateToView("home")}
              lessons={lessons}
              approvalCapDollars={approvalCapDollars}
              onNavigateView={(view) => navigateToView(view)}
              runStatus={
                runInFlight
                  ? { title: runInFlight.title, stage: runInFlight.note || "Running" }
                  : null
              }
            />
          )}

          {activeView === "chores" && (
            <ChoresWorkspace
              chores={allChores}
              onInspectChore={(chore) => setInspectId(chore.id)}
              onAddChore={handleAddChore}
              isAdding={isSending}
              onDeleteChore={(id) =>
                setChores((prev) => prev.filter((c) => c.id !== id))
              }
              onRunChoreWithTabby={handleRunChoreWithTabby}
              onBack={goBack}
            />
          )}

          {activeView === "policy" && (
            <PolicyWorkspace
              approvalCapCents={approvalCapCents}
              onChangeApprovalCapCents={setApprovalCapCents}
              followExplicitCancelLink={followExplicitCancelLink}
              onToggleFollowExplicitCancelLink={() =>
                setFollowExplicitCancelLink((prev) => !prev)
              }
              probeUnlinkedSections={probeUnlinkedSections}
              onToggleProbeUnlinkedSections={() =>
                setProbeUnlinkedSections((prev) => !prev)
              }
              onBack={goBack}
            />
          )}

          {activeView === "playbook" && (
            <PlaybookWorkspace
              lessons={lessons}
              onToggleLesson={(id) =>
                setLessonsOff((prev) =>
                  prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
                )
              }
              toolLog={toolLog}
              onClearLog={() => setToolLog([])}
              onBack={goBack}
            />
          )}
        </main>
      </div>
      <ChoreInspector chore={inspected} onClose={() => setInspectId(null)} />
    </div>
  );
}
