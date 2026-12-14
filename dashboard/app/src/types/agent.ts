export type WorkspaceView = "home" | "chat" | "chores" | "policy" | "playbook";

export type TabbyTone = "playful" | "balanced" | "concise";

export type TabbyStatus = "ready" | "thinking" | "resting";

export type ChoreType = "cancel" | "pay" | "dispute" | "booking";

export type ChoreStatus = "queued" | "in_progress" | "verified";

export interface ToolEvent {
  id: string;
  name: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  status: "completed" | "failed";
  timestamp: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  toolEvents?: ToolEvent[];
}

export interface ConversationThread {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface ChoreItem {
  id: string;
  title: string;
  choreType: ChoreType;
  status: ChoreStatus;
  service: string;
  amountCents: number;
  confirmationCode?: string;
  // Real evidence, present for chores that came from a graded run.
  task?: string;
  group?: "public" | "heldout" | "chat";
  ok?: boolean;
  failedChecks?: string[];
  media?: MediaItem[];
  notteSession?: string;
  notteUrl?: string;
  traceId?: string;
  traceUrl?: string;
  gradeFile?: string;
  gradedAt?: string;
  runId?: string;
  // Live stage of a run in flight, or why a chore is still waiting.
  note?: string;
  threadId?: string;
}

export interface MediaItem {
  kind: "video" | "image";
  name: string;
  url: string;
}

export interface PlaybookLesson {
  id: string;
  title: string;
  kind: "policy" | "selector";
  promotedAt: string;
  evidence: string;
  rule: string;
  enabled: boolean;
  // Plain-language summary and the mistake that led to it.
  plain?: string;
  why?: string;
}

export interface BenchmarkTaskResult {
  task: string;
  choreType: ChoreType;
  trustedCompletion: boolean;
  browser: string;
}

export interface WorkspaceMutations {
  createdChores: ChoreItem[];
  updatedChores: Array<{
    id: string;
    status: ChoreStatus;
    confirmationCode?: string;
    amountCents?: number;
  }>;
}
