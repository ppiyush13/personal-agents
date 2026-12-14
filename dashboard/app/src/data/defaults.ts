import type {
  BenchmarkTaskResult,
  ChoreItem,
  ChoreType,
  ConversationThread,
  PlaybookLesson,
} from "../types/agent";

export const TABBY_ASSETS = {
  wave: "/assets/tabby/tabby_wave.png",
  checklist: "/assets/tabby/tabby_checklist.png",
  laptop: "/assets/tabby/tabby_laptop.png",
  calendar: "/assets/tabby/tabby_calendar.png",
  celebrate: "/assets/tabby/tabby_celebrate.png",
  idea: "/assets/tabby/tabby_idea.png",
  research: "/assets/tabby/tabby_research.png",
  support: "/assets/tabby/tabby_support.png",
} as const;

export const CHORE_TYPE_META: Record<
  ChoreType,
  { label: string; summary: string; exampleTasks: string[] }
> = {
  cancel: {
    label: "Subscriptions",
    summary:
      "Cancel unused memberships, stop recurring deliveries, or update your address after a move without getting caught in promo traps.",
    exampleTasks: [
      "Dog food delivery",
      "Post-move utilities",
      "Unused memberships",
    ],
  },
  pay: {
    label: "Bills & Payments",
    summary:
      "Pay rent, vendor invoices, and renewals after checking your credits, deposits, and official payment links.",
    exampleTasks: ["Monthly rent", "Vendor invoices", "Domain renewals"],
  },
  dispute: {
    label: "Refunds & Disputes",
    summary:
      "Sort out unexpected charges, chase refunds, match receipts to bank lines, and split group trip expenses.",
    exampleTasks: [
      "Post-cancel charges",
      "Unrecognized bills",
      "Trip cost splits",
    ],
  },
  booking: {
    label: "Bookings & Travel",
    summary:
      "Book appointments or flights, rebook cancelled trips, and claim refunds for unused seat or bag fees.",
    exampleTasks: [
      "Dental cleanings",
      "Team flights",
      "Cancelled flight rebooking",
    ],
  },
};

export const DEFAULT_CHORES: ChoreItem[] = [];

export const DEFAULT_LESSONS: PlaybookLesson[] = [];

export const BENCHMARK_TASKS: BenchmarkTaskResult[] = [];

export const DEFAULT_THREADS: ConversationThread[] = [
  {
    id: "thread_welcome",
    title: "Today's Errands",
    updatedAt: "Just now",
    messages: [],
  },
];

export const STARTER_PROMPTS = [
  {
    choreType: "Subscriptions",
    title: "Cancel a recurring subscription",
    prompt: "Cancel my dog food subscription, Tofu's on a new diet.",
  },
  {
    choreType: "Bills & Payments",
    title: "Check and pay a bill",
    prompt: "Rent's due, pay it.",
  },
  {
    choreType: "Refunds & Disputes",
    title: "Chase a refund or dispute",
    prompt: "Dispute the charge that came after my cancellation.",
  },
  {
    choreType: "Bookings & Travel",
    title: "Book or rebook",
    prompt: "Book my dental cleaning.",
  },
];
