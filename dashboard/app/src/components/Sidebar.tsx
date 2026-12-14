import {
  BookOpen,
  CheckSquare,
  Home,
  MessageSquare,
  Plus,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { TABBY_ASSETS } from "../data/defaults";
import type {
  ConversationThread,
  TabbyStatus,
  TabbyTone,
  WorkspaceView,
} from "../types/agent";
import { TabbyImage } from "./TabbyAvatar";

interface SidebarProps {
  activeView: WorkspaceView;
  onSelectView: (view: WorkspaceView) => void;
  threads: ConversationThread[];
  activeThreadId: string;
  onSelectThread: (id: string) => void;
  onCreateThread: () => void;
  onDeleteThread: (id: string) => void;
  openChoresCount: number;
  activeLessonsCount: number;
  approvalCapDollars: string;
  tabbyStatus: TabbyStatus;
  tone: TabbyTone;
  onChangeTone: (tone: TabbyTone) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  activeView,
  onSelectView,
  threads,
  activeThreadId,
  onSelectThread,
  onCreateThread,
  onDeleteThread,
  openChoresCount,
  activeLessonsCount,
  approvalCapDollars,
  tabbyStatus,
  tone,
  onChangeTone,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navItems: Array<{
    id: WorkspaceView;
    label: string;
    badgeText?: string;
    icon: typeof Home;
  }> = [
    { id: "home", label: "Home", icon: Home },
    { id: "chat", label: "Active Chat", icon: MessageSquare },
    {
      id: "chores",
      label: "Tasks",
      badgeText: String(openChoresCount),
      icon: CheckSquare,
    },
    {
      id: "policy",
      label: "Safety Rules",
      badgeText: approvalCapDollars,
      icon: ShieldCheck,
    },
    {
      id: "playbook",
      label: "Skills & History",
      badgeText: String(activeLessonsCount),
      icon: BookOpen,
    },
  ];

  const statusText =
    tabbyStatus === "thinking"
      ? "Checking the details…"
      : tabbyStatus === "resting"
        ? "All caught up!"
        : "Keeping tabs for you";

  const companionPose =
    tabbyStatus === "thinking"
      ? TABBY_ASSETS.idea
      : tabbyStatus === "resting"
        ? TABBY_ASSETS.celebrate
        : TABBY_ASSETS.calendar;

  const sidebarContent = (
    <aside className="flex h-full w-[264px] flex-col border-r border-[#EBDEC9] bg-[#FFFDF9] dark:border-[#35281E] dark:bg-[#201813]">
      <div className="flex items-center justify-between border-b border-[#EBDEC9] px-4 py-3.5 dark:border-[#35281E]">
        <button
          type="button"
          onClick={() => {
            onSelectView("home");
            onCloseMobile();
          }}
          className="flex items-center gap-3 min-w-0 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F] rounded-xl"
        >
          <div className="h-10 w-10 shrink-0 overflow-hidden rounded-xl border border-[#E6D4BC] bg-gradient-to-br from-[#FFF1DA] to-[#FFFDF9] p-0.5 dark:border-[#443326] dark:from-[#30231B] dark:to-[#241A14]">
            <TabbyImage
              src={TABBY_ASSETS.wave}
              alt="Tabby waving hello"
              className={`h-full w-full object-contain ${
                tabbyStatus === "thinking" ? "animate-tabby-bob" : ""
              }`}
            />
          </div>
          <span className="font-display text-lg font-bold tracking-tight text-[#3A2618] whitespace-nowrap shrink-0 dark:text-[#FFF8EE]">
            Tabby
          </span>
        </button>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="flex h-9 w-9 items-center justify-center rounded-xl text-[#6E5442] hover:bg-[#F7ECDC] hover:text-[#3A2618] lg:hidden dark:text-[#C4AE9A] dark:hover:bg-[#2F231B] dark:hover:text-[#FFF8EE]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="px-3.5 pt-4 pb-2">
        <button
          type="button"
          onClick={() => {
            onCreateThread();
            onSelectView("home");
            onCloseMobile();
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#2A9D8F] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_4px_14px_-4px_rgba(42,157,143,0.45)] transition-colors hover:bg-[#238579] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F]"
        >
          <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="whitespace-nowrap">New Chat</span>
        </button>
      </div>

      <nav aria-label="Workspace navigation" className="px-3.5 py-2">
        <ul className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => {
                    onSelectView(item.id);
                    onCloseMobile();
                  }}
                  className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2A9D8F] ${
                    active
                      ? "border border-[#F4A259]/50 bg-gradient-to-r from-[#FFF1DC] to-[#FFF9EE] text-[#3A2618] dark:border-[#F4A259]/40 dark:from-[#36271C] dark:to-[#2A1E16] dark:text-[#FFF8EE]"
                      : "border border-transparent text-[#6E5442] hover:bg-[#F9F0E3] hover:text-[#3A2618] dark:text-[#C4AE9A] dark:hover:bg-[#2C2119] dark:hover:text-[#FFF8EE]"
                  }`}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        active
                          ? "text-[#2A9D8F] dark:text-[#52C4B6]"
                          : "text-[#9A7D67] dark:text-[#8E7663]"
                      }`}
                      aria-hidden="true"
                    />
                    <span className="truncate">{item.label}</span>
                  </span>
                  {item.badgeText !== undefined && (
                    <span className="ml-2 font-mono text-xs tabular-nums text-[#8B6F5C] dark:text-[#A9927E]">
                      {item.badgeText}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="mt-2 flex-1 overflow-y-auto border-t border-[#EBDEC9] px-3.5 py-3 dark:border-[#35281E]">
        <p className="px-2 pb-2 text-xs font-medium text-[#8B6F5C] dark:text-[#A9927E]">
          Recent chats
        </p>
        <ul className="space-y-0.5">
          {threads.map((thread) => {
            const isSelected = activeView === "chat" && thread.id === activeThreadId;
            return (
              <li key={thread.id} className="group flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    onSelectThread(thread.id);
                    onSelectView("chat");
                    onCloseMobile();
                  }}
                  className={`flex min-w-0 flex-1 flex-col rounded-xl px-2.5 py-2 text-left transition-colors ${
                    isSelected
                      ? "bg-[#F5E9D8] text-[#3A2618] dark:bg-[#33261C] dark:text-[#FFF8EE]"
                      : "text-[#6E5442] hover:bg-[#FAF1E4] hover:text-[#3A2618] dark:text-[#C4AE9A] dark:hover:bg-[#2A1F18] dark:hover:text-[#FFF8EE]"
                  }`}
                >
                  <span className="truncate text-[13px] font-medium">
                    {thread.title}
                  </span>
                  <span className="mt-0.5 text-[11px] text-[#8B6F5C] dark:text-[#98806D]">
                    {thread.updatedAt}
                  </span>
                </button>
                {(threads.length > 1 || thread.messages.length > 0) && (
                  <button
                    type="button"
                    onClick={() => onDeleteThread(thread.id)}
                    aria-label={`Delete chat ${thread.title}`}
                    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#9A7D67] opacity-0 transition-opacity hover:bg-[#F5E9D8] hover:text-red-600 group-hover:opacity-100 focus-visible:opacity-100 dark:hover:bg-[#33261C] dark:hover:text-red-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </div>

      <div className="border-t border-[#EBDEC9] p-3.5 dark:border-[#35281E]">
        <div className="rounded-2xl border border-[#E8D8C3] bg-gradient-to-b from-[#FFF6E8] to-[#FFFDF9] p-3 dark:border-[#3D2E22] dark:from-[#2C2119] dark:to-[#221913]">
          <div className="flex items-center gap-2.5">
            <div className="h-11 w-11 shrink-0 overflow-hidden rounded-xl border border-[#E8D8C3] bg-[#FFFDF9] p-0.5 dark:border-[#443326] dark:bg-[#19130F]">
              <TabbyImage
                src={companionPose}
                alt="Tabby companion pose"
                className={`h-full w-full object-contain ${
                  tabbyStatus === "thinking" ? "animate-tabby-bob" : ""
                }`}
              />
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                {statusText}
              </p>
              <p className="mt-0.5 text-[11px] text-[#8B6F5C] dark:text-[#A9927E]">
                Reply style
              </p>
            </div>
          </div>

          <div className="mt-2.5 grid grid-cols-3 gap-1 rounded-xl bg-[#EFE1CE] p-0.5 dark:bg-[#19130F]">
            {(["balanced", "playful", "concise"] as const).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => onChangeTone(option)}
                className={`rounded-lg px-2 py-1 text-[11px] font-medium capitalize transition-colors ${
                  tone === option
                    ? "bg-[#FFFDF9] text-[#3A2618] shadow-xs dark:bg-[#382A20] dark:text-[#FFF8EE]"
                    : "text-[#6E5442] hover:text-[#3A2618] dark:text-[#A9927E] dark:hover:text-[#FFF8EE]"
                }`}
              >
                {option}
              </button>
            ))}
          </div>
        </div>
      </div>
    </aside>
  );

  return (
    <>
      <div className="hidden h-full shrink-0 lg:block">{sidebarContent}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#3A2618]/35"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{sidebarContent}</div>
        </div>
      )}
    </>
  );
}
