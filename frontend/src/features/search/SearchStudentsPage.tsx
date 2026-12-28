import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CheckCircle2, Clock, ExternalLink, Search, Send, UserCheck, X } from "lucide-react";
import { Button, Card, EmptyState, Input, Label, Modal, Select } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient } from "@/lib/apiClient";
import { useRegisterPageReady } from "@/registry/useRegisterPageReady";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUIStore } from "@/stores/uiStore";

interface SearchResultItem {
  source: "placement_record" | "registered_user";
  profile_id: string | null;
  is_self: boolean;
  student_id: string | null;
  document_id: string | null;
  source_row_number: number | null;
  original_name: string;
  normalized_name: string;
  email: string | null;
  college_name: string | null;
  branch: string | null;
  graduation_year: number | null;
  company_name: string | null;
  is_duplicate_flagged: boolean;
  similarity_score: number | null;
  match_id: string | null;
  college_match_status: string | null;
  matching_decision: string | null;
  candidate_name: string | null;
  profile_url: string | null;
  connection_id: string | null;
  connection_status: string | null;
  user_connection_id: string | null;
  user_connection_status: "PENDING" | "ACCEPTED" | "REJECTED" | null;
  user_connection_direction: "incoming" | "outgoing" | null;
}

interface SearchResponseDTO {
  query: string;
  normalized_query: string;
  count: number;
  placement_count: number;
  registered_user_count: number;
  results: SearchResultItem[];
}

export function SearchStudentsPage() {
  useRegisterPageReady("/search");
  const queryClient = useQueryClient();
  const { showToast } = useUIStore();
  const onlineUserIds = useRealtimeStore((s) => s.onlineUserIds);

  const [draftQuery, setDraftQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [selectedItem, setSelectedItem] = useState<SearchResultItem | null>(null);
  const [connectingUser, setConnectingUser] = useState<SearchResultItem | null>(null);

  const searchQ = useQuery({
    queryKey: ["student-search", submittedQuery],
    queryFn: async () =>
      (
        await apiClient.get<SearchResponseDTO>(
          `/students/search?q=${encodeURIComponent(submittedQuery)}&limit=30`
        )
      ).data,
    enabled: Boolean(submittedQuery.trim()),
  });

  const prepareMut = useMutation({
    mutationFn: async (payload: {
      match_id: string;
      existing_connection_status: string;
      message_draft: string | null;
    }) => (await apiClient.post("/connections/prepare", payload)).data,
    onSuccess: (res) => {
      setSelectedItem(null);
      queryClient.invalidateQueries({ queryKey: ["student-search"] });
      queryClient.invalidateQueries({ queryKey: ["connections"] });
      showToast("success", `Workflow status: ${res.connection_status}.`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const confirmSentMut = useMutation({
    mutationFn: async (connectionId: string) =>
      (
        await apiClient.post(`/connections/${connectionId}/confirm`, {
          action: "REQUEST_SENT",
          confirmed_by_user: true,
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["student-search"] });
      queryClient.invalidateQueries({ queryKey: ["connections"] });
      showToast("success", "Marked REQUEST_SENT (verified by your confirmation).");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const userConnectMut = useMutation({
    mutationFn: async (payload: { recipient_id: string; message: string | null }) =>
      (await apiClient.post("/user-connections", payload)).data,
    onSuccess: (res) => {
      setConnectingUser(null);
      queryClient.invalidateQueries({ queryKey: ["student-search"] });
      queryClient.invalidateQueries({ queryKey: ["user-connections"] });
      showToast("success", res.reason || "Connection request sent!");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const userRespondMut = useMutation({
    mutationFn: async (payload: { id: string; decision: "ACCEPTED" | "REJECTED" }) =>
      (await apiClient.post(`/user-connections/${payload.id}/respond`, { decision: payload.decision })).data,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["student-search"] });
      queryClient.invalidateQueries({ queryKey: ["user-connections"] });
      showToast(
        "success",
        res.status === "ACCEPTED" ? "Connection accepted!" : "Connection request declined."
      );
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = draftQuery.trim();
    if (!trimmed) return;
    setSubmittedQuery(trimmed);
  };

  const results = searchQ.data?.results ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Search Students & Users</h1>
        <p className="text-sm text-slate-500">
          Search both registered app users (by name or email) and your uploaded placement records (supports partial and typo-tolerant matching).
        </p>
      </div>

      {/* Search Controls */}
      <Card className="p-5">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3 md:flex-row md:items-end">
          <div className="flex-1">
            <Label htmlFor="student-search-input">Student Name</Label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                id="student-search-input"
                value={draftQuery}
                onChange={(e) => setDraftQuery(e.target.value)}
                placeholder="Search by student name (e.g. Rahul Kumar)"
                className="pl-9"
              />
            </div>
          </div>

          <Button type="submit" disabled={!draftQuery.trim() || searchQ.isFetching}>
            <Search className="h-4 w-4" />
            Search
          </Button>
        </form>

        {searchQ.data && (
          <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <span>
              <strong>{searchQ.data.count}</strong> match{searchQ.data.count === 1 ? "" : "es"} for{" "}
              <code>&quot;{searchQ.data.normalized_query}&quot;</code>
            </span>
            <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-700">
              {searchQ.data.registered_user_count} registered user{searchQ.data.registered_user_count === 1 ? "" : "s"}
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
              {searchQ.data.placement_count} placement record{searchQ.data.placement_count === 1 ? "" : "s"}
            </span>
          </div>
        )}
      </Card>

      {/* Results */}
      {!submittedQuery ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title="Search your extracted placement students"
          description="Type a name above — or ask the AI Assistant 'Search Rahul Kumar' or 'Connect to Rahul Kumar'."
        />
      ) : results.length === 0 && !searchQ.isFetching ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title={`No students found for "${submittedQuery}"`}
          description="Upload a placement sheet first, or try a shorter search term."
        />
      ) : (
        <div className="space-y-3">
          {results.map((item) => {
            const isRegistered = item.source === "registered_user";
            const rowKey = isRegistered
              ? `profile-${item.profile_id}`
              : `student-${item.student_id}`;
            return (
            <Card key={rowKey} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-bold text-slate-900">{item.original_name}</p>
                    <span
                      className={
                        isRegistered
                          ? "rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-semibold text-sky-800"
                          : "rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-700"
                      }
                    >
                      {isRegistered ? "Registered User" : "Placement Record"}
                    </span>
                    {item.is_self && (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                        You
                      </span>
                    )}
                    {isRegistered && item.profile_id && (
                      <span
                        className={
                          onlineUserIds.includes(item.profile_id)
                            ? "inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700"
                            : "inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-500"
                        }
                      >
                        <span
                          className={
                            onlineUserIds.includes(item.profile_id)
                              ? "h-1.5 w-1.5 rounded-full bg-emerald-500"
                              : "h-1.5 w-1.5 rounded-full bg-slate-400"
                          }
                        />
                        {onlineUserIds.includes(item.profile_id) ? "Online" : "Offline"}
                      </span>
                    )}
                    {!isRegistered && item.source_row_number !== null && (
                      <span className="text-xs text-slate-400">Row #{item.source_row_number}</span>
                    )}
                    {item.is_duplicate_flagged && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                        Duplicate name
                      </span>
                    )}
                    {item.similarity_score !== null && (
                      <span className="rounded bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                        sim: {item.similarity_score}
                      </span>
                    )}
                  </div>

                  <p className="text-xs text-slate-600">
                    {item.email ? (
                      <>
                        <span>{item.email}</span> •{" "}
                      </>
                    ) : null}
                    College: <strong>{item.college_name || "Not added yet"}</strong> •{" "}
                    {item.branch || "—"} {item.graduation_year ? `(${item.graduation_year})` : ""}
                    {item.company_name ? ` • ${item.company_name}` : ""}
                  </p>

                  {!isRegistered && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      {item.college_match_status && <StatusBadge status={item.college_match_status} />}
                      {item.matching_decision && <StatusBadge status={item.matching_decision} />}
                      {item.connection_status && <StatusBadge status={item.connection_status} />}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {item.profile_url && (
                    <a
                      href={item.profile_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      LinkedIn
                    </a>
                  )}

                  {item.connection_id && item.connection_status === "REQUEST_PENDING" && (
                    <Button
                      size="sm"
                      disabled={confirmSentMut.isPending}
                      onClick={() => confirmSentMut.mutate(item.connection_id!)}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Mark Sent
                    </Button>
                  )}

                  {!isRegistered && !item.connection_id && item.match_id && (
                    <Button
                      size="sm"
                      variant={item.college_match_status === "MATCHED" ? "primary" : "outline"}
                      onClick={() => setSelectedItem(item)}
                    >
                      <Send className="h-3.5 w-3.5" />
                      Send / Prepare Request
                    </Button>
                  )}

                  {/* Manual in-app Connect controls for Registered Users */}
                  {isRegistered && !item.is_self && item.profile_id && (
                    <>
                      {!item.user_connection_status && (
                        <Button size="sm" onClick={() => setConnectingUser(item)}>
                          <Send className="h-3.5 w-3.5" />
                          Connect
                        </Button>
                      )}
                      {item.user_connection_status === "PENDING" &&
                        item.user_connection_direction === "outgoing" && (
                          <span className="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">
                            <Clock className="h-3.5 w-3.5" />
                            Pending
                          </span>
                        )}
                      {item.user_connection_status === "PENDING" &&
                        item.user_connection_direction === "incoming" &&
                        item.user_connection_id && (
                          <>
                            <Button
                              size="sm"
                              disabled={userRespondMut.isPending}
                              onClick={() =>
                                userRespondMut.mutate({ id: item.user_connection_id!, decision: "ACCEPTED" })
                              }
                            >
                              <Check className="h-3.5 w-3.5" />
                              Accept
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={userRespondMut.isPending}
                              onClick={() =>
                                userRespondMut.mutate({ id: item.user_connection_id!, decision: "REJECTED" })
                              }
                            >
                              <X className="h-3.5 w-3.5" />
                              Decline
                            </Button>
                          </>
                        )}
                      {item.user_connection_status === "ACCEPTED" && (
                        <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
                          <UserCheck className="h-3.5 w-3.5" />
                          Connected
                        </span>
                      )}
                      {item.user_connection_status === "REJECTED" && (
                        <span className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600">
                          Declined
                        </span>
                      )}
                    </>
                  )}
                </div>
              </div>
            </Card>
            );
          })}
        </div>
      )}

      {/* Manual Safe Request Modal */}
      <Modal
        open={Boolean(selectedItem)}
        title="Prepare Safe Connection Request"
        subtitle={
          selectedItem
            ? `${selectedItem.original_name} — ${selectedItem.college_name || "Unverified college"}`
            : undefined
        }
        onClose={() => setSelectedItem(null)}
      >
        {selectedItem && selectedItem.match_id && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              prepareMut.mutate({
                match_id: selectedItem.match_id!,
                existing_connection_status: String(fd.get("existing_connection_status")),
                message_draft: String(fd.get("message_draft") || "").trim() || null,
              });
            }}
          >
            <p className="rounded-lg bg-slate-50 p-2.5 text-[11px] text-slate-600">
              Priority-1 college verification is enforced on the server & database. Unauthorized auto-clicking on LinkedIn is disabled — eligible requests prepare as <strong>REQUEST_PENDING</strong> with a LinkedIn link for you to send and confirm.
            </p>
            <div>
              <Label>Existing Connection Status</Label>
              <Select name="existing_connection_status" defaultValue="NOT_CONNECTED">
                <option value="NOT_CONNECTED">Not Connected (prepare REQUEST_PENDING)</option>
                <option value="CONNECTED">Already Connected (mark ALREADY_CONNECTED)</option>
                <option value="STATUS_UNVERIFIED">Cannot Verify (mark STATUS_UNVERIFIED)</option>
              </Select>
            </div>
            <div>
              <Label>Message Draft (optional)</Label>
              <textarea
                name="message_draft"
                rows={3}
                className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                placeholder="Hi! Fellow RVCE student reaching out regarding your role..."
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setSelectedItem(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={prepareMut.isPending}>
                Prepare Request
              </Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Manual In-App Connect Modal (Registered Users) */}
      <Modal
        open={Boolean(connectingUser)}
        title={`Connect with ${connectingUser?.original_name ?? ""}`}
        subtitle={connectingUser?.email ?? undefined}
        onClose={() => setConnectingUser(null)}
      >
        {connectingUser && connectingUser.profile_id && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              userConnectMut.mutate({
                recipient_id: connectingUser.profile_id!,
                message: String(fd.get("message") || "").trim() || null,
              });
            }}
          >
            <p className="rounded-lg bg-slate-50 p-2.5 text-[11px] text-slate-600">
              {connectingUser.college_name
                ? `College verification runs automatically on save. Requests between different colleges are blocked.`
                : `This user has not added a college yet — the request will be saved honestly as COLLEGE_UNVERIFIED until both profiles specify a college.`}
            </p>
            <div>
              <Label>Message (optional)</Label>
              <textarea
                name="message"
                rows={3}
                className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                placeholder="Hi! Fellow student connecting on RVCE Connect AI..."
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setConnectingUser(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={userConnectMut.isPending}>
                <Send className="h-3.5 w-3.5" />
                Send Request
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
