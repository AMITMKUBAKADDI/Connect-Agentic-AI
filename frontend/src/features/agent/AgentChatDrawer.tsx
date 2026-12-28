import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  Bot,
  Check,
  Compass,
  Loader2,
  MessageSquarePlus,
  Send,
  ShieldAlert,
  Wrench,
  X,
  Zap,
} from "lucide-react";
import { apiClient } from "@/lib/apiClient";
import { dispatchUIActions } from "@/registry/uiActionExecutor";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type {
  AgentChatResponseDTO,
  AgentMessageDTO,
  AgentMode,
  ConversationDTO,
  DiscoveredCapabilityDTO,
  UIActionInstructionDTO,
} from "@/types/agent";

const QUICK_PROMPTS_AGENT = [
  "Search Rahul Kumar",
  "Connect to Rahul Kumar",
  "Which students matched RVCE?",
  "Generate my Excel report",
];

const QUICK_PROMPTS_ASK = [
  "How do I add a college alias?",
  "Where do I upload a placement Excel file?",
  "How do I configure mutual connections?",
];

function inferModule(pathname: string): string {
  const seg = pathname.split("/").filter(Boolean)[0];
  return seg || "dashboard";
}

export function AgentChatDrawer({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (next: boolean) => void;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { showToast } = useUIStore();

  const [mode, setMode] = useState<AgentMode>("agent"); // Agent mode by default!
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  const runActions = (actions: UIActionInstructionDTO[]) => {
    if (!actions.length) return;
    const outcome = dispatchUIActions({
      actions,
      currentPath: location.pathname,
      navigate,
    });
    if (outcome.errors.length > 0) {
      showToast("error", outcome.errors[0]);
    } else if (outcome.executed > 0 || outcome.queued > 0) {
      showToast(
        "success",
        `Executed ${outcome.executed} UI action(s)${outcome.queued ? `, queued ${outcome.queued}` : ""}.`
      );
    }
  };

  const convsQ = useQuery({
    queryKey: ["agent-conversations"],
    queryFn: async () => (await apiClient.get<ConversationDTO[]>("/agent/conversations?limit=15")).data,
    enabled: open,
  });

  const messagesQ = useQuery({
    queryKey: ["agent-messages", activeConvId],
    queryFn: async () =>
      (await apiClient.get<AgentMessageDTO[]>(`/agent/conversations/${activeConvId}/messages?limit=100`)).data,
    enabled: open && Boolean(activeConvId),
  });

  const chatMut = useMutation({
    mutationFn: async (message: string) =>
      (
        await apiClient.post<AgentChatResponseDTO>("/agent/chat", {
          conversation_id: activeConvId,
          message,
          current_page: location.pathname,
          current_module: inferModule(location.pathname),
          mode,
        })
      ).data,
    onSuccess: (res) => {
      setActiveConvId(res.conversation_id);
      queryClient.invalidateQueries({ queryKey: ["agent-conversations"] });
      queryClient.invalidateQueries({ queryKey: ["agent-messages", res.conversation_id] });
      // Auto-execute UI actions ONLY in Agent mode (Ask mode only shows manual steps!)
      if (res.mode === "agent" && res.ui_actions && res.ui_actions.length > 0) {
        runActions(res.ui_actions);
      }
    },
    onError: (err: Error) => {
      showToast("error", err.message || "Agent chat failed.");
    },
  });

  const approvalMut = useMutation({
    mutationFn: async ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      (
        await apiClient.post<{
          status: string;
          ui_actions: UIActionInstructionDTO[];
          domain_result: Record<string, unknown> | null;
          message: string;
        }>(`/agent/approvals/${id}/decision`, { decision })
      ).data,
    onSuccess: (res) => {
      if (activeConvId) {
        queryClient.invalidateQueries({ queryKey: ["agent-messages", activeConvId] });
      }
      if (res.ui_actions.length > 0) {
        runActions(res.ui_actions);
      }
      if (res.domain_result && res.domain_result.handler === "update_profile" && res.domain_result.status === "UPDATED") {
        queryClient.invalidateQueries({ queryKey: ["profile"] });
        queryClient.invalidateQueries({ queryKey: ["colleges"] });
        queryClient.invalidateQueries({ queryKey: ["student-search"] });
        showToast("success", String(res.domain_result.reason ?? "Profile updated!"));
      } else if (res.domain_result && typeof res.domain_result.download_url === "string") {
        window.open(res.domain_result.download_url, "_blank", "noopener,noreferrer");
        showToast("success", `Report ${String(res.domain_result.filename ?? "")} generated!`);
      } else if (res.ui_actions.length === 0) {
        showToast("info", res.message);
      }
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messagesQ.data, chatMut.isPending]);

  const handleSend = (text?: string) => {
    const trimmed = (text ?? input).trim();
    if (!trimmed || chatMut.isPending) return;
    setInput("");
    chatMut.mutate(trimmed);
  };

  // Manual fallback click on discovered capability cards
  const handleJump = (cap: DiscoveredCapabilityDTO) => {
    const actions: UIActionInstructionDTO[] = [];
    if (cap.route_path && cap.route_path !== location.pathname) {
      actions.push({
        action_id: `jump-nav-${cap.capability_id}`,
        capability_id: cap.capability_id,
        capability_version: cap.version,
        action_type: "NAVIGATE",
        route_path: cap.route_path,
        target: cap.route_path,
        component_id: null,
        payload: {},
      });
    }
    if (cap.action_type !== "NAVIGATE" && cap.action_type !== "API_READ" && cap.action_type !== "API_WRITE") {
      actions.push({
        action_id: `jump-act-${cap.capability_id}`,
        capability_id: cap.capability_id,
        capability_version: cap.version,
        action_type: cap.action_type as UIActionInstructionDTO["action_type"],
        route_path: cap.route_path,
        target: cap.target,
        component_id: cap.component_id,
        payload: {},
        same_route: cap.same_route,
      });
    }
    runActions(actions);
  };

  if (!open) return null;

  const messages = messagesQ.data ?? [];
  const quickPrompts = mode === "agent" ? QUICK_PROMPTS_AGENT : QUICK_PROMPTS_ASK;

  return (
    /* Docked right-hand flex panel (NOT an overlay!) — slim 340px width so web page fits cleanly beside it */
    <aside className="flex h-full w-[340px] shrink-0 flex-col border-l border-slate-200 bg-white">
      {/* Header */}
      <div className="shrink-0 border-b border-slate-200 bg-slate-950 px-3.5 py-3 text-white">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-600">
              <Bot className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-bold leading-tight">RVCE Connect AI</p>
              <p className="truncate text-[10px] text-slate-400">
                Page: <code>{location.pathname}</code>
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-0.5">
            <button
              onClick={() => setActiveConvId(null)}
              title="New conversation"
              className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => onOpenChange(false)}
              title="Close AI panel"
              className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Agent Mode (default) vs Ask Mode Segmented Toggle */}
        <div className="mt-2.5 grid grid-cols-2 gap-1 rounded-lg bg-slate-900 p-0.5">
          <button
            type="button"
            onClick={() => setMode("agent")}
            className={cn(
              "inline-flex items-center justify-center gap-1 rounded-md py-1 text-[11px] font-semibold transition",
              mode === "agent" ? "bg-indigo-600 text-white shadow" : "text-slate-400 hover:text-slate-200"
            )}
          >
            <Zap className="h-3 w-3" />
            Agent
          </button>
          <button
            type="button"
            onClick={() => setMode("ask")}
            className={cn(
              "inline-flex items-center justify-center gap-1 rounded-md py-1 text-[11px] font-semibold transition",
              mode === "ask" ? "bg-sky-600 text-white shadow" : "text-slate-400 hover:text-slate-200"
            )}
          >
            <BookOpen className="h-3 w-3" />
            Ask
          </button>
        </div>
        <p className="mt-1.5 text-[10px] text-slate-400">
          {mode === "agent"
            ? "Auto-navigates pages, opens modals & runs approved tools."
            : "Read-only guide: shows manual steps only, no automation."}
        </p>
      </div>

      {/* Conversation picker */}
      {(convsQ.data ?? []).length > 0 && (
        <div className="flex shrink-0 items-center gap-2 border-b border-slate-100 bg-slate-50 px-3 py-1.5">
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Thread:</span>
          <select
            value={activeConvId ?? ""}
            onChange={(e) => setActiveConvId(e.target.value || null)}
            className="min-w-0 flex-1 truncate rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-700"
          >
            <option value="">+ New conversation</option>
            {convsQ.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>
        </div>
      )}

      {/* Messages area */}
      <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/70 p-3">
        {messages.length === 0 && !chatMut.isPending && (
          <div className="space-y-3 pt-2">
            <div
              className={cn(
                "rounded-xl border p-3 text-[11px]",
                mode === "agent"
                  ? "border-indigo-100 bg-indigo-50/70 text-indigo-900"
                  : "border-sky-100 bg-sky-50/70 text-sky-900"
              )}
            >
              <p className="font-semibold">
                {mode === "agent" ? "Agent Mode active" : "Ask Mode active (manual steps)"}
              </p>
              <p className="mt-1 opacity-85">
                {mode === "agent"
                  ? "Ask to open pages/modals or query your real networking data."
                  : "Ask how to do anything — I will show numbered steps without touching the UI."}
              </p>
            </div>
            <div className="space-y-1.5">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Quick prompts</p>
              {quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => handleSend(prompt)}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-left text-[11px] text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50/40"
                >
                  <span>{prompt}</span>
                  <ArrowRight className="h-3 w-3 shrink-0 text-slate-400" />
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.role === "user";
          const msgMode = msg.structured_payload?.mode;
          const caps = msg.structured_payload?.discovered_capabilities ?? [];
          const selected = msg.structured_payload?.selected_capability ?? null;
          const pendingApproval = msg.structured_payload?.pending_approval ?? null;
          const executedActions = msg.structured_payload?.ui_actions ?? [];
          const domainResults = msg.structured_payload?.domain_results ?? [];
          const tools = msg.structured_payload?.tool_calls ?? [];

          return (
            <div key={msg.id} className={cn("flex flex-col gap-1.5", isUser ? "items-end" : "items-start")}>
              <div
                className={cn(
                  "max-w-[94%] rounded-2xl px-3 py-2 text-[11.5px] leading-relaxed whitespace-pre-wrap",
                  isUser
                    ? "rounded-br-sm bg-blue-600 text-white"
                    : "rounded-bl-sm border border-slate-200 bg-white text-slate-800 shadow-sm"
                )}
              >
                {!isUser && msgMode && (
                  <span
                    className={cn(
                      "mb-1 inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide",
                      msgMode === "ask" ? "bg-sky-100 text-sky-700" : "bg-indigo-100 text-indigo-700"
                    )}
                  >
                    {msgMode === "ask" ? "Ask • Manual Guide" : "Agent"}
                  </span>
                )}
                <div>{msg.content}</div>
              </div>

              {/* Tool trace pills */}
              {!isUser && tools.length > 0 && (
                <div className="flex flex-wrap gap-1 px-0.5">
                  {tools.map((t, idx) => (
                    <span
                      key={idx}
                      className={cn(
                        "inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 font-mono text-[9.5px] font-semibold",
                        t.status === "ok"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                          : "border-rose-200 bg-rose-50 text-rose-700"
                      )}
                    >
                      <Wrench className="h-2.5 w-2.5" />
                      {t.tool}
                      {t.result_count !== undefined ? ` · ${t.result_count}` : ""}
                    </span>
                  ))}
                </div>
              )}

              {/* Live domain handler results */}
              {!isUser &&
                domainResults.map((dr, idx) => (
                  <div
                    key={idx}
                    className="w-full rounded-xl border border-emerald-200 bg-emerald-50/70 p-2 text-[10.5px] text-emerald-950"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-mono font-semibold text-emerald-800">
                        {String(dr.handler ?? "result")}
                      </span>
                      {typeof dr.count === "number" && (
                        <span className="shrink-0 rounded-full border border-emerald-200 bg-white px-2 py-0.5 text-[9.5px] font-semibold text-emerald-700">
                          {dr.count}
                        </span>
                      )}
                    </div>
                    {Array.isArray(dr.updated_fields) && dr.updated_fields.length > 0 && (
                      <p className="mt-1 text-[10px] text-emerald-800">
                        Updated: <code>{(dr.updated_fields as string[]).join(", ")}</code>
                      </p>
                    )}
                    {typeof dr.status === "string" && (
                      <p className="mt-1 font-semibold text-emerald-900">
                        Status: <code>{dr.status}</code>
                      </p>
                    )}
                    {typeof dr.profile_url === "string" && (
                      <a
                        href={String(dr.profile_url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1.5 mr-2 inline-flex items-center gap-1 rounded-md border border-emerald-300 bg-white px-2 py-1 text-[10px] font-semibold text-emerald-800 hover:bg-emerald-50"
                      >
                        Open LinkedIn Profile
                      </a>
                    )}
                    {typeof dr.download_url === "string" && (
                      <button
                        onClick={() => window.open(String(dr.download_url), "_blank", "noopener,noreferrer")}
                        className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-emerald-700 px-2 py-1 text-[10px] font-semibold text-white hover:bg-emerald-800"
                      >
                        Download Report
                      </button>
                    )}
                  </div>
                ))}

              {/* Human Approval Pause Card */}
              {!isUser && pendingApproval && pendingApproval.status === "pending" && (
                <div className="w-full rounded-xl border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-950">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                    Approval: {pendingApproval.name}
                  </div>
                  <p className="mt-1 text-[10px] text-amber-900/80">{pendingApproval.reason}</p>
                  <div className="mt-2 flex gap-1.5">
                    <button
                      disabled={approvalMut.isPending}
                      onClick={() => approvalMut.mutate({ id: pendingApproval.approval_id, decision: "approved" })}
                      className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2 py-1 text-[10px] font-semibold text-white hover:bg-emerald-700"
                    >
                      <Check className="h-3 w-3" /> Approve
                    </button>
                    <button
                      disabled={approvalMut.isPending}
                      onClick={() => approvalMut.mutate({ id: pendingApproval.approval_id, decision: "rejected" })}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-[10px] font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <X className="h-3 w-3" /> Reject
                    </button>
                  </div>
                </div>
              )}

              {/* Executed UI Actions */}
              {!isUser && executedActions.length > 0 && (
                <div className="flex flex-wrap gap-1 px-0.5">
                  {executedActions.map((act) => (
                    <span
                      key={act.action_id}
                      className="rounded-full border border-blue-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-blue-700"
                    >
                      ⚡ {act.action_type}: {act.target}
                    </span>
                  ))}
                </div>
              )}

              {/* Planned Steps Card (especially useful in Ask Mode!) */}
              {!isUser && selected && (
                <div className="w-full rounded-xl border border-indigo-200 bg-indigo-50/60 p-2 text-[10px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold text-indigo-950">{selected.name}</span>
                    <span className="shrink-0 rounded-full bg-white px-1.5 py-0.5 text-[9px] font-semibold text-indigo-700 border border-indigo-200">
                      {selected.needs_navigation ? "Cross route" : "Same route"}
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    {selected.planned_steps.map((step, i) => (
                      <span key={i} className="inline-flex items-center gap-0.5">
                        <span className="rounded border border-indigo-200 bg-white px-1 py-0.5 font-mono text-[9px] text-slate-700">
                          {step}
                        </span>
                        {i < selected.planned_steps.length - 1 && <ArrowRight className="h-2.5 w-2.5 text-indigo-400" />}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Discovered capabilities cards (with manual Go button in Ask mode too!) */}
              {!isUser && caps.length > 0 && msgMode === "ask" && (
                <div className="w-full space-y-1">
                  {caps.slice(0, 2).map((cap) => (
                    <div
                      key={cap.capability_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px]"
                    >
                      <span className="truncate font-medium text-slate-700">{cap.name}</span>
                      {cap.action_type !== "API_READ" && cap.action_type !== "API_WRITE" && (
                        <button
                          onClick={() => handleJump(cap)}
                          className="inline-flex shrink-0 items-center gap-1 rounded bg-slate-900 px-1.5 py-0.5 text-[9.5px] font-semibold text-white hover:bg-slate-800"
                        >
                          <Compass className="h-2.5 w-2.5" /> Go
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}

        {chatMut.isPending && (
          <div className="flex items-center gap-2 text-[11px] text-slate-500">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
            {mode === "agent" ? "Running agent tools…" : "Finding manual steps…"}
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Input composer */}
      <form
        className="shrink-0 border-t border-slate-200 bg-white p-2.5"
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
      >
        <div className="flex items-center gap-1.5">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={mode === "agent" ? "Ask agent to open or query…" : "Ask how to do something…"}
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2.5 py-2 text-[11.5px] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
          <button
            type="submit"
            disabled={!input.trim() || chatMut.isPending}
            className={cn(
              "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white transition disabled:opacity-40",
              mode === "agent" ? "bg-indigo-600 hover:bg-indigo-700" : "bg-sky-600 hover:bg-sky-700"
            )}
            aria-label="Send message"
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </div>
      </form>
    </aside>
  );
}
