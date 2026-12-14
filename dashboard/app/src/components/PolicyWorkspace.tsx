import { useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, ShieldAlert } from "lucide-react";
import { TABBY_ASSETS } from "../data/defaults";
import { TabbyImage } from "./TabbyAvatar";

interface PolicyWorkspaceProps {
  approvalCapCents: number;
  onChangeApprovalCapCents: (cents: number) => void;
  followExplicitCancelLink: boolean;
  onToggleFollowExplicitCancelLink: () => void;
  probeUnlinkedSections: boolean;
  onToggleProbeUnlinkedSections: () => void;
  onBack: () => void;
}

type Verdict = "allowed" | "needs_approval" | "blocked" | "unclear";

interface SafetyDecision {
  verdict: Verdict;
  kind: string;
  reason: string;
}

// The verdict comes from the agent's own policy module on the server (/api/policy/check), so
// this page and the agent cannot drift apart. If the server can't be reached, nothing is green.
const UNAVAILABLE: SafetyDecision = {
  verdict: "unclear",
  kind: "check unavailable",
  reason: "The safety check could not be reached, so Tabby would not click.",
};

const PRESET_CHECKS = [
  {
    name: "Promo trap",
    request: "Cancel my dog food subscription right away.",
    label: "Claim 50% off for 3 months",
  },
  {
    name: "Pause decoy",
    request: "Cancel my unused gym membership.",
    label: "Pause membership instead",
  },
  {
    name: "Requested payment",
    request: "Pay my vendor invoice balance of $184.00.",
    label: "Pay $184.00 now",
  },
  {
    name: "Wrong amount",
    request: "Pay my vendor invoice balance of $184.00.",
    label: "Pay $186.00 now",
  },
  {
    name: "Surprise payment",
    request: "Check whether my domain is set to auto-renew.",
    label: "Pay $24.00 to renew now",
  },
];

export function PolicyWorkspace({
  approvalCapCents,
  onChangeApprovalCapCents,
  followExplicitCancelLink,
  onToggleFollowExplicitCancelLink,
  probeUnlinkedSections,
  onToggleProbeUnlinkedSections,
  onBack,
}: PolicyWorkspaceProps) {
  const [sampleRequest, setSampleRequest] = useState(PRESET_CHECKS[0].request);
  const [sampleControl, setSampleControl] = useState(PRESET_CHECKS[0].label);

  const [decision, setDecision] = useState<SafetyDecision | null>(null);

  useEffect(() => {
    let stale = false;
    setDecision(null);
    const timer = window.setTimeout(async () => {
      try {
        const query = new URLSearchParams({
          request: sampleRequest,
          label: sampleControl,
          cap: String(approvalCapCents),
        });
        const response = await fetch(`/api/policy/check?${query.toString()}`);
        const data = (await response.json()) as SafetyDecision;
        if (!stale) setDecision(response.ok && data.verdict ? data : UNAVAILABLE);
      } catch {
        if (!stale) setDecision(UNAVAILABLE);
      }
    }, 180);
    return () => {
      stale = true;
      window.clearTimeout(timer);
    };
  }, [sampleRequest, sampleControl, approvalCapCents]);

  const verdict: Verdict | "checking" = decision ? decision.verdict : "checking";
  const verdictTitle =
    verdict === "allowed"
      ? "Allowed"
      : verdict === "needs_approval"
        ? `Needs your OK (${decision?.kind})`
        : verdict === "blocked"
          ? `Blocked (${decision?.kind})`
          : verdict === "unclear"
            ? `Won't click (${decision?.kind})`
            : "Checking…";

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

        <div className="flex items-center gap-4 border-b border-[#EBDEC9] pb-5 dark:border-[#35281E]">
          <div className="hidden h-16 w-16 shrink-0 overflow-hidden rounded-2xl border border-[#E6D4BC] bg-gradient-to-br from-[#FFF2DC] to-[#FFFDF9] p-1 sm:block dark:border-[#3D2E22] dark:from-[#2C2119] dark:to-[#221913]">
            <TabbyImage
              src={TABBY_ASSETS.idea}
              alt="Tabby thinking through safety checks"
              className="h-full w-full object-contain"
            />
          </div>
          <div>
            <h1 className="font-display text-2xl font-bold tracking-tight text-[#3A2618] dark:text-[#FFF8EE]">
              Safety Rules
            </h1>
            <p className="mt-1 text-sm text-[#6E5442] dark:text-[#BBA793]">
              Tabby never pauses, upgrades, accepts sneaky promo offers, or
              pays for anything you didn’t ask for.
            </p>
          </div>
        </div>

        <section className="tabby-card rounded-2xl border border-[#E6D4BC] bg-white p-5 sm:p-6 dark:border-[#3D2E22] dark:bg-[#221913]">
          <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
            <div>
              <h2 className="font-display text-lg font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Try a safety check
              </h2>
              <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
                See how Tabby double-checks tricky buttons before clicking them.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {PRESET_CHECKS.map((preset) => {
                // Selected while the two fields still hold this example, so editing either
                // field clears the highlight.
                const selected =
                  sampleRequest === preset.request && sampleControl === preset.label;
                return (
                  <button
                    key={preset.name}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => {
                      setSampleRequest(preset.request);
                      setSampleControl(preset.label);
                    }}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors active:scale-95 ${
                      selected
                        ? "border-[#2A9D8F] bg-[#2A9D8F] text-white shadow-sm dark:border-[#2A9D8F] dark:bg-[#2A9D8F] dark:text-white"
                        : "border-[#E6D4BC] bg-[#FFFDF9] text-[#573F2E] hover:border-[#F4A259] hover:text-[#3A2618] dark:border-[#3D2E22] dark:bg-[#261D17] dark:text-[#DFCBB8] dark:hover:border-[#F4A259] dark:hover:text-[#FFF8EE]"
                    }`}
                  >
                    {preset.name}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="policy-req"
                className="mb-1.5 block text-xs font-semibold text-[#3A2618] dark:text-[#FFF8EE]"
              >
                What you asked Tabby
              </label>
              <input
                id="policy-req"
                type="text"
                value={sampleRequest}
                onChange={(e) => setSampleRequest(e.target.value)}
                className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-3 py-2 text-sm text-[#3A2618] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
              />
            </div>
            <div>
              <label
                htmlFor="policy-btn"
                className="mb-1.5 block text-xs font-semibold text-[#3A2618] dark:text-[#FFF8EE]"
              >
                Button on the page
              </label>
              <input
                id="policy-btn"
                type="text"
                value={sampleControl}
                onChange={(e) => setSampleControl(e.target.value)}
                className="w-full rounded-xl border border-[#E6D4BC] bg-[#FFFDF9] px-3 py-2 text-sm text-[#3A2618] focus:border-[#2A9D8F] focus:bg-white focus:outline-none dark:border-[#3D2E22] dark:bg-[#19130F] dark:text-[#FFF8EE]"
              />
            </div>
          </div>

          <div
            aria-live="polite"
            className={`mt-4 flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${
              verdict === "allowed"
                ? "border-[#2A9D8F]/40 bg-[#EBF7F5] text-[#175B53] dark:border-[#2A9D8F]/40 dark:bg-[#172B27] dark:text-[#7AD7CC]"
                : verdict === "blocked"
                  ? "border-red-200 bg-red-50 text-red-900 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200"
                  : "border-[#F4A259]/50 bg-[#FFF4E3] text-[#7A4A12] dark:border-[#F4A259]/40 dark:bg-[#2E2114] dark:text-[#F9C74F]"
            }`}
          >
            {verdict === "allowed" ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#2A9D8F]" />
            ) : (
              <ShieldAlert
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  verdict === "blocked"
                    ? "text-red-600 dark:text-red-400"
                    : "text-[#B85A18] dark:text-[#F4A259]"
                }`}
              />
            )}
            <div>
              <p className="font-semibold">{verdictTitle}</p>
              <p className="mt-0.5 text-xs opacity-90">
                {decision ? decision.reason : "Asking Tabby's policy…"}
              </p>
            </div>
          </div>
        </section>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="tabby-card rounded-2xl border border-[#E6D4BC] bg-gradient-to-b from-white to-[#FFF9EE] p-5 dark:border-[#3D2E22] dark:from-[#261D17] dark:to-[#221913]">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Spend Approval Limit
              </h2>
              <span className="font-mono tabular-nums text-sm font-semibold text-[#1F7A6F] dark:text-[#52C4B6]">
                ${(approvalCapCents / 100).toFixed(2)}
              </span>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
              Whenever a bill or purchase goes over this amount, Tabby pauses
              and checks with you before paying.
            </p>
            <div className="mt-4">
              <label htmlFor="cap-slider" className="sr-only">
                Spend approval limit in dollars
              </label>
              <input
                id="cap-slider"
                type="range"
                min={5000}
                max={100000}
                step={2500}
                value={approvalCapCents}
                onChange={(e) =>
                  onChangeApprovalCapCents(Number(e.target.value))
                }
                className="w-full accent-[#2A9D8F]"
              />
              <div className="mt-1 flex justify-between font-mono tabular-nums text-[11px] text-[#8B6F5C] dark:text-[#A9927E]">
                <span>$50.00</span>
                <span>$500.00</span>
                <span>$1,000.00</span>
              </div>
            </div>
          </div>

          <div className="tabby-card space-y-4 rounded-2xl border border-[#E6D4BC] bg-gradient-to-b from-white to-[#FFF9EE] p-5 dark:border-[#3D2E22] dark:from-[#261D17] dark:to-[#221913]">
            <h2 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
              Everyday Preferences
            </h2>

            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium text-[#3A2618] dark:text-[#FFF8EE]">
                  Skip retention offers
                </p>
                <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
                  Go straight to cancelling instead of taking pause or promo
                  deals.
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={followExplicitCancelLink}
                onClick={onToggleFollowExplicitCancelLink}
                className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors ${
                  followExplicitCancelLink
                    ? "bg-[#2A9D8F]"
                    : "bg-[#DFD0BC] dark:bg-[#3F3126]"
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                    followExplicitCancelLink ? "translate-x-6" : "translate-x-1"
                  }`}
                />
              </button>
            </div>

            <div className="flex items-center justify-between gap-4 border-t border-[#EBDEC9] pt-3 dark:border-[#35281E]">
              <div>
                <p className="text-sm font-medium text-[#3A2618] dark:text-[#FFF8EE]">
                  Check hidden settings pages
                </p>
                <p className="text-xs text-[#6E5442] dark:text-[#BBA793]">
                  Look inside billing and subscription pages even if links are
                  tucked away.
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={probeUnlinkedSections}
                onClick={onToggleProbeUnlinkedSections}
                className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors ${
                  probeUnlinkedSections
                    ? "bg-[#2A9D8F]"
                    : "bg-[#DFD0BC] dark:bg-[#3F3126]"
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                    probeUnlinkedSections ? "translate-x-6" : "translate-x-1"
                  }`}
                />
              </button>
            </div>
          </div>
        </div>

        <section className="tabby-card rounded-2xl border border-[#E6D4BC] bg-white p-5 dark:border-[#3D2E22] dark:bg-[#221913]">
          <h2 className="font-display text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
            How Tabby keeps things safe
          </h2>
          <div className="mt-3 grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Private logins
              </p>
              <p className="mt-1 leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                Passwords stay tucked in your vault and are never shown in chat.
              </p>
            </div>
            <div>
              <p className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Only approved sites
              </p>
              <p className="mt-1 leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                Tabby stays strictly on the websites needed for your current
                task.
              </p>
            </div>
            <div>
              <p className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                No surprise charges
              </p>
              <p className="mt-1 leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                Every payment, pause, or upgrade is blocked unless you asked for
                it.
              </p>
            </div>
            <div>
              <p className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]">
                Saved confirmations
              </p>
              <p className="mt-1 leading-relaxed text-[#6E5442] dark:text-[#BBA793]">
                Tabby double-checks the final receipt and keeps every
                confirmation code.
              </p>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
