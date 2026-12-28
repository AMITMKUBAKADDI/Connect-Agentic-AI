import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CheckCircle2, Clock, ExternalLink, History, UserCheck, Users, X } from "lucide-react";
import { Button, Card, EmptyState, Input, Label, Modal, Select } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient } from "@/lib/apiClient";
import { formatDateTime } from "@/lib/utils";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUIStore } from "@/stores/uiStore";
import { ALL_CONNECTION_STATUSES, type ConnectionHistoryDTO, type ConnectionRequestDTO, type PaginatedResponse } from "@/types/domain";

interface UserConnectionItem {
  id: string;
  peer_id: string;
  peer_name: string;
  peer_email: string | null;
  peer_college: string | null;
  peer_department: string | null;
  peer_graduation_year: number | null;
  peer_linkedin_url: string | null;
  direction: "incoming" | "outgoing";
  status: "PENDING" | "ACCEPTED" | "REJECTED";
  college_match_status: string;
  message: string | null;
  created_at: string | null;
}

interface UserConnectionsGrouped {
  incoming: UserConnectionItem[];
  outgoing: UserConnectionItem[];
  connected: UserConnectionItem[];
  rejected: UserConnectionItem[];
}

export function ConnectionsPage() {
  const queryClient = useQueryClient();
  const { showToast } = useUIStore();
  const onlineUserIds = useRealtimeStore((s) => s.onlineUserIds);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [confirming, setConfirming] = useState<ConnectionRequestDTO | null>(null);
  const [historyId, setHistoryId] = useState<string | null>(null);

  const userConnsQ = useQuery({
    queryKey: ["user-connections"],
    queryFn: async () => (await apiClient.get<UserConnectionsGrouped>("/user-connections")).data,
  });

  const respondMut = useMutation({
    mutationFn: async (payload: { id: string; decision: "ACCEPTED" | "REJECTED" }) =>
      (await apiClient.post(`/user-connections/${payload.id}/respond`, { decision: payload.decision })).data,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["user-connections"] });
      queryClient.invalidateQueries({ queryKey: ["student-search"] });
      showToast("success", res.status === "ACCEPTED" ? "Connection accepted!" : "Request declined.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const connsQ = useQuery({
    queryKey: ["connections", statusFilter],
    queryFn: async () => {
      const qs = statusFilter ? `?connection_status=${encodeURIComponent(statusFilter)}&limit=100` : "?limit=100";
      return (await apiClient.get<PaginatedResponse<ConnectionRequestDTO>>(`/connections${qs}`)).data;
    },
  });

  const historyQ = useQuery({
    queryKey: ["connection-history", historyId],
    queryFn: async () => (await apiClient.get<ConnectionHistoryDTO[]>(`/connections/${historyId}/history`)).data,
    enabled: Boolean(historyId),
  });

  const confirmMut = useMutation({
    mutationFn: async (payload: { id: string; body: Record<string, unknown> }) =>
      (await apiClient.post(`/connections/${payload.id}/confirm`, payload.body)).data,
    onSuccess: (res) => {
      setConfirming(null);
      queryClient.invalidateQueries({ queryKey: ["connections"] });
      showToast("success", `Updated connection status to ${res.connection_status}.`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const rows = connsQ.data?.items ?? [];
  const incoming = userConnsQ.data?.incoming ?? [];
  const outgoing = userConnsQ.data?.outgoing ?? [];
  const connected = userConnsQ.data?.connected ?? [];

  return (
    <div className="space-y-8">
      {/* In-App Peer Connections (between Registered Users) */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Connections</h1>
            <p className="text-sm text-slate-500">
              Manage incoming/outgoing in-app requests between registered users and placement sheet workflows.
            </p>
          </div>
          <div className="flex gap-2 text-xs font-semibold">
            <span className="rounded-full bg-amber-50 px-2.5 py-1 text-amber-800 border border-amber-200">
              {incoming.length} Incoming
            </span>
            <span className="rounded-full bg-sky-50 px-2.5 py-1 text-sky-800 border border-sky-200">
              {outgoing.length} Sent
            </span>
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-800 border border-emerald-200">
              {connected.length} Connected
            </span>
          </div>
        </div>

        {incoming.length === 0 && outgoing.length === 0 && connected.length === 0 ? (
          <Card className="p-4 text-xs text-slate-500 flex items-center gap-2">
            <Users className="h-4 w-4 text-slate-400" />
            No in-app connections yet. Go to <strong>Search</strong> to connect with registered users!
          </Card>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {[...incoming, ...outgoing, ...connected].map((uc) => (
              <Card key={uc.id} className="p-4 flex flex-col gap-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-bold text-slate-900">{uc.peer_name}</p>
                      <span
                        className={
                          onlineUserIds.includes(uc.peer_id)
                            ? "inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700"
                            : "inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-500"
                        }
                      >
                        <span
                          className={
                            onlineUserIds.includes(uc.peer_id)
                              ? "h-1.5 w-1.5 rounded-full bg-emerald-500"
                              : "h-1.5 w-1.5 rounded-full bg-slate-400"
                          }
                        />
                        {onlineUserIds.includes(uc.peer_id) ? "Online" : "Offline"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">
                      {uc.peer_email}
                      {uc.peer_college ? ` • ${uc.peer_college}` : ""}
                    </p>
                  </div>
                  <StatusBadge status={uc.college_match_status} />
                </div>
                {uc.message && (
                  <p className="rounded bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600 italic">
                    &ldquo;{uc.message}&rdquo;
                  </p>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex items-center gap-2">
                    {uc.status === "ACCEPTED" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 border border-emerald-200">
                        <UserCheck className="h-3 w-3" /> Connected
                      </span>
                    )}
                    {uc.status === "PENDING" && uc.direction === "outgoing" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 border border-amber-200">
                        <Clock className="h-3 w-3" /> Sent • Pending
                      </span>
                    )}
                    {uc.status === "PENDING" && uc.direction === "incoming" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-800 border border-sky-200">
                        Incoming Request
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    {uc.peer_linkedin_url && (
                      <a
                        href={uc.peer_linkedin_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <ExternalLink className="h-3 w-3" /> LinkedIn
                      </a>
                    )}
                    {uc.status === "PENDING" && uc.direction === "incoming" && (
                      <>
                        <Button
                          size="sm"
                          disabled={respondMut.isPending}
                          onClick={() => respondMut.mutate({ id: uc.id, decision: "ACCEPTED" })}
                        >
                          <Check className="h-3.5 w-3.5" /> Accept
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={respondMut.isPending}
                          onClick={() => respondMut.mutate({ id: uc.id, decision: "REJECTED" })}
                        >
                          <X className="h-3.5 w-3.5" /> Decline
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Placement Sheet Workflows */}
      <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Placement Sheet Workflows</h2>
          <p className="text-sm text-slate-500">
            Status becomes <strong>REQUEST_SENT</strong> only after explicit confirmation or a verified provider reference.
          </p>
        </div>

        <div className="w-64">
          <Label>Filter by Status</Label>
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All 12 Statuses</option>
            {ALL_CONNECTION_STATUSES.map((st) => (
              <option key={st} value={st}>{st}</option>
            ))}
          </Select>
        </div>
      </div>

      {rows.length === 0 ? (
        <EmptyState
          icon={<UserCheck className="h-5 w-5" />}
          title="No connection workflows yet"
          description="Prepare a workflow from an eligible, college-verified match on the College-First Match page."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <tr>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Existing Check</th>
                  <th className="px-4 py-3">Mode</th>
                  <th className="px-4 py-3">Reason / Draft</th>
                  <th className="px-4 py-3">Updated</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3"><StatusBadge status={c.connection_status} /></td>
                    <td className="px-4 py-3 text-xs text-slate-600">{c.existing_connection_status}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{c.action_mode}</td>
                    <td className="px-4 py-3 max-w-xs truncate text-xs text-slate-600">
                      {c.skip_or_failure_reason || c.message_draft || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(c.updated_at)}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex gap-1.5">
                        {c.connection_status === "REQUEST_PENDING" && (
                          <Button size="sm" onClick={() => setConfirming(c)}>
                            <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Action
                          </Button>
                        )}
                        <Button variant="outline" size="sm" onClick={() => setHistoryId(c.id)}>
                          <History className="h-3.5 w-3.5" /> History
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Confirm Action Modal */}
      <Modal
        open={Boolean(confirming)}
        title="Confirm Actual Connection Outcome"
        subtitle="Never mark REQUEST_SENT unless you actually sent the invitation on LinkedIn."
        onClose={() => setConfirming(null)}
      >
        {confirming && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              confirmMut.mutate({
                id: confirming.id,
                body: {
                  action: String(fd.get("action")),
                  confirmed_by_user: fd.get("confirmed_by_user") === "on",
                  reason: String(fd.get("reason") || "") || null,
                },
              });
            }}
          >
            <div>
              <Label>Verified Outcome</Label>
              <Select name="action" defaultValue="REQUEST_SENT">
                <option value="REQUEST_SENT">REQUEST_SENT (I sent it manually)</option>
                <option value="ALREADY_CONNECTED">ALREADY_CONNECTED</option>
                <option value="SKIPPED">SKIPPED</option>
                <option value="REQUEST_FAILED">REQUEST_FAILED</option>
              </Select>
            </div>
            <label className="flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
              <input type="checkbox" name="confirmed_by_user" className="mt-0.5" defaultChecked />
              <span>I confirm this status reflects the actual outcome I observed on LinkedIn.</span>
            </label>
            <div>
              <Label>Note / Reason (optional)</Label>
              <Input name="reason" placeholder="Required if skipped or failed" />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setConfirming(null)}>Cancel</Button>
              <Button type="submit" disabled={confirmMut.isPending}>Save Outcome</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Immutable Status History Modal */}
      <Modal open={Boolean(historyId)} title="Status Transition History" onClose={() => setHistoryId(null)}>
        <div className="space-y-3">
          {(historyQ.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No history entries yet.</p>
          ) : (
            historyQ.data?.map((h) => (
              <div key={h.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {h.previous_status && <span className="text-slate-400">{h.previous_status} →</span>}
                    <StatusBadge status={h.new_status} />
                  </div>
                  <span className="text-slate-400">{formatDateTime(h.created_at)}</span>
                </div>
                {h.reason && <p className="mt-1.5 text-slate-600">{h.reason}</p>}
              </div>
            ))
          )}
        </div>
      </Modal>
      </div>
    </div>
  );
}
