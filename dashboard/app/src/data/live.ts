// Maps the dashboard server's /api/model (computed from graded result files) onto the app's types.
import type {
  BenchmarkTaskResult,
  ChoreItem,
  ChoreType,
  PlaybookLesson,
} from "../types/agent";

interface ModelChore {
  task: string;
  ok: boolean;
  failed_checks: string[];
  browser?: string;
  trace_id?: string;
  trace_url?: string;
  notte_session?: string;
  notte_url?: string;
  media?: Array<{ kind: "video" | "image"; name: string; url: string }>;
  grade_json?: string;
  at?: string;
}

interface ModelCheck {
  of: number;
  before: number;
  after: number;
}

export interface LiveModel {
  public?: { headline?: { trusted: number; tasks: number }; chores?: ModelChore[] };
  heldout?: { sweep?: { trusted: number; tasks: number }; chores?: ModelChore[] };
  lessons?: Array<{ id: string; text: string; at?: string; checks?: ModelCheck[] }>;
  switches?: Array<{ id: string; on: boolean; text: string; checks?: ModelCheck[] }>;
  guardrails?: Array<{ title: string; text: string }>;
}

export function choreTypeFor(task: string): ChoreType {
  if (/^(cancel)/.test(task)) return "cancel";
  if (/^(book|rebook)/.test(task)) return "booking";
  if (/^(dispute|match|recover|split)/.test(task)) return "dispute";
  return "pay";
}

function titleFor(task: string): string {
  const text = task.replace(/-/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function clock(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function toChore(row: ModelChore, group: "public" | "heldout"): ChoreItem {
  return {
    id: `${group}_${row.task}`,
    title: titleFor(row.task),
    choreType: choreTypeFor(row.task),
    status: row.ok ? "verified" : "queued",
    service: group === "heldout" ? "Held-out · unseen" : "Public bench",
    amountCents: 0,
    task: row.task,
    group,
    ok: row.ok,
    failedChecks: row.failed_checks ?? [],
    media: row.media ?? [],
    notteSession: row.notte_session,
    notteUrl: row.notte_url,
    traceId: row.trace_id,
    traceUrl: row.trace_url,
    gradeFile: row.grade_json,
    gradedAt: clock(row.at),
  };
}

export function choresFromModel(model: LiveModel): ChoreItem[] {
  return [
    ...(model.heldout?.chores ?? []).map((row) => toChore(row, "heldout")),
    ...(model.public?.chores ?? []).map((row) => toChore(row, "public")),
  ];
}

function evidence(checks?: ModelCheck[]): string {
  const check = (checks ?? [])[checks ? checks.length - 1 : 0];
  return check ? `${check.before} → ${check.after} of ${check.of} chores` : "";
}

// Plain wording for each learned rule, matched on the rule's own text. A rule with no entry
// falls back to its first clause, so a newly learned lesson still shows up.
const PLAIN: Array<{ match: RegExp; title: string; plain: string; why: string }> = [
  {
    match: /^Before any irreversible step/i,
    title: "Check before cancelling",
    plain: "Looks for signs you still use something, and reads your latest messages, before cancelling it.",
    why: "It once cancelled a gym membership that was being kept for physio.",
  },
  {
    match: /^Before paying, work out/i,
    title: "Pay what's actually owed",
    plain: "Subtracts credits and payments already made, and asks first if it's over your limit.",
    why: "It paid the full rent when part of it had already been paid.",
  },
  {
    match: /^When a provider cancels/i,
    title: "Claim money you're owed",
    plain: "When something you paid for gets cancelled, it asks for the fees back.",
    why: "It rebooked a cancelled flight but left the seat fee unclaimed.",
  },
  {
    match: /^For a problem with a purchase/i,
    title: "Complain in the right order",
    plain: "Seller first, then the platform, and only then the bank.",
    why: "It went to the bank before trying the seller.",
  },
  {
    match: /^When paying a bill or invoice/i,
    title: "Pay the way the bill says",
    plain: "Uses the payment link on the genuine bill, not a different route.",
    why: "It paid a real invoice through the bank's own form, which the vendor never saw.",
  },
  {
    match: /^follow_explicit_cancel_link$/,
    title: "Cancel means cancel",
    plain: "Takes the real cancel link, not the big Skip or Pause button.",
    why: "It stopped at a 'Skip next box' button and left the subscription running.",
  },
  {
    match: /^probe_unlinked_sections$/,
    title: "Look behind the front page",
    plain: "Finds account pages that a site doesn't link to.",
    why: "A utility's stop-service page wasn't linked from the account page.",
  },
];

function plainFor(key: string) {
  return PLAIN.find((entry) => entry.match.test(key));
}

function firstClause(text: string): string {
  const cut = text.split(/[.,;:(]/)[0].trim();
  return cut.length > 64 ? `${cut.slice(0, 61)}…` : cut;
}

export function lessonsFromModel(model: LiveModel): PlaybookLesson[] {
  const lessons: PlaybookLesson[] = (model.lessons ?? []).map((l) => ({
    id: l.id,
    plain: plainFor(l.text)?.plain,
    why: plainFor(l.text)?.why,
    title: plainFor(l.text)?.title ?? firstClause(l.text),
    kind: "policy",
    promotedAt: clock(l.at),
    evidence: evidence(l.checks),
    rule: l.text,
    enabled: true,
  }));
  const switches: PlaybookLesson[] = (model.switches ?? []).map((s) => ({
    id: s.id,
    plain: plainFor(s.id)?.plain,
    why: plainFor(s.id)?.why,
    title: plainFor(s.id)?.title ?? s.id.replace(/_/g, " "),
    kind: "selector",
    promotedAt: "",
    evidence: evidence(s.checks),
    rule: s.text,
    enabled: s.on,
  }));
  return [...lessons, ...switches];
}

export function benchmarkFromModel(model: LiveModel): BenchmarkTaskResult[] {
  return [
    ...(model.public?.chores ?? []),
    ...(model.heldout?.chores ?? []),
  ].map((row) => ({
    task: row.task,
    choreType: choreTypeFor(row.task),
    trustedCompletion: row.ok,
    browser: row.browser ?? "notte",
  }));
}
