import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, GitCompare, ShieldCheck, Users, X } from "lucide-react";
import { Button, Card, EmptyState, Input, Label, Modal, Select } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient } from "@/lib/apiClient";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentDTO, MatchDTO, PaginatedResponse } from "@/types/domain";

export function MatchingPage() {
  const queryClient = useQueryClient();
  const { selectedDocumentId, setSelectedDocumentId, showToast } = useUIStore();
  const [mutualMatch, setMutualMatch] = useState<MatchDTO | null>(null);
  const [prepareMatch, setPrepareMatch] = useState<MatchDTO | null>(null);

  const docsQ = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<DocumentDTO>>("/documents?limit=50")).data,
  });

  const activeDocId = selectedDocumentId || docsQ.data?.items[0]?.id || null;

  const matchesQ = useQuery({
    queryKey: ["matches", activeDocId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<MatchDTO>>(`/documents/${activeDocId}/matches?limit=200`)).data,
    enabled: Boolean(activeDocId),
  });

  const mutualMut = useMutation({
    mutationFn: async (payload: { matchId: string; body: Record<string, unknown> }) =>
      (await apiClient.post(`/matches/${payload.matchId}/mutual-check`, payload.body)).data,
    onSuccess: (res) => {
      setMutualMatch(null);
      queryClient.invalidateQueries({ queryKey: ["matches", activeDocId] });
      showToast("success", `Mutual check recorded: ${res.check_status}`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const reviewMut = useMutation({
    mutationFn: async (payload: { matchId: string; decision: "APPROVED" | "REJECTED"; manual_confirm_college?: boolean }) =>
      (await apiClient.post(`/matches/${payload.matchId}/review`, payload)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["matches", activeDocId] });
      showToast("success", "Match review updated.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const prepareMut = useMutation({
    mutationFn: async (payload: Record<string, unknown>) =>
      (await apiClient.post("/connections/prepare", payload)).data,
    onSuccess: (res) => {
      setPrepareMatch(null);
      queryClient.invalidateQueries({ queryKey: ["connections"] });
      showToast("success", `Prepared workflow: ${res.connection_status}`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const matches = matchesQ.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">College-First Matching</h1>
          <p className="text-sm text-slate-500">
            Priority-1 college verification is mandatory. Mismatches are rejected even when names match.
          </p>
        </div>

        {(docsQ.data?.items ?? []).length > 0 && (
          <div className="w-72">
            <Label>Select Document</Label>
            <Select value={activeDocId ?? ""} onChange={(e) => setSelectedDocumentId(e.target.value)}>
              {docsQ.data?.items.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>

      {matches.length === 0 ? (
        <EmptyState
          icon={<GitCompare className="h-5 w-5" />}
          title="No matches evaluated yet"
          description="Open a document, add candidate LinkedIn profiles manually, and click Run College-First Match."
        />
      ) : (
        <div className="space-y-3">
          {matches.map((m) => (
            <Card key={m.id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-slate-500">College:</span>
                    <StatusBadge status={m.college_match_status} />
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-mono text-slate-600">
                      {m.college_match_method}
                    </span>
                    <span className="text-xs font-semibold text-slate-500 ml-2">Decision:</span>
                    <StatusBadge status={m.matching_decision} />
                  </div>
                  <p className="text-xs text-slate-700">{m.decision_reason || "—"}</p>
                  <div className="flex flex-wrap gap-3 text-[11px] text-slate-500">
                    <span>Student College: <strong>{String(m.college_match_evidence?.student_original ?? "—")}</strong></span>
                    <span>Candidate College: <strong>{String(m.college_match_evidence?.candidate_original ?? "—")}</strong></span>
                    <span>Name Match: <strong>{String(m.secondary_signals?.name_match ?? "—")}</strong></span>
                    <span>Company Match: <strong>{String(m.secondary_signals?.company_match ?? "—")}</strong></span>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  {m.college_match_status === "MATCHED" && m.linkedin_profile_id && (
                    <Button variant="outline" size="sm" onClick={() => setMutualMatch(m)}>
                      <Users className="h-3.5 w-3.5" /> Mutual Check
                    </Button>
                  )}
                  {m.college_match_status === "COLLEGE_UNVERIFIED" && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        reviewMut.mutate({ matchId: m.id, decision: "APPROVED", manual_confirm_college: true })
                      }
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Confirm College
                    </Button>
                  )}
                  {m.college_match_status === "MATCHED" && (
                    <Button size="sm" onClick={() => setPrepareMatch(m)}>
                      <Check className="h-3.5 w-3.5" /> Prepare Connection
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => reviewMut.mutate({ matchId: m.id, decision: "REJECTED" })}
                  >
                    <X className="h-3.5 w-3.5" /> Skip
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Mutual Connection Check Modal */}
      <Modal
        open={Boolean(mutualMatch)}
        title="Record Mutual-Connection Check"
        subtitle="Evaluated against your configured rule in Settings (never faked when unavailable)."
        onClose={() => setMutualMatch(null)}
      >
        {mutualMatch && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              const rawCount = String(fd.get("mutual_count") || "");
              mutualMut.mutate({
                matchId: mutualMatch.id,
                body: {
                  mutual_count: rawCount !== "" ? Number(rawCount) : null,
                  data_source: String(fd.get("data_source")),
                  evidence_note: String(fd.get("evidence_note") || "") || null,
                },
              });
            }}
          >
            <div>
              <Label>Data Source</Label>
              <Select name="data_source" defaultValue="user_declared">
                <option value="user_declared">User Declared (viewed on LinkedIn)</option>
                <option value="manual_verified">Manually Verified</option>
                <option value="unavailable">Unavailable (leave unverified)</option>
              </Select>
            </div>
            <div>
              <Label>Mutual Connection Count (leave blank if unavailable)</Label>
              <Input name="mutual_count" type="number" min={0} placeholder="e.g. 3" />
            </div>
            <div>
              <Label>Evidence Note</Label>
              <Input name="evidence_note" placeholder="Optional note about mutual RVCE seniors" />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setMutualMatch(null)}>Cancel</Button>
              <Button type="submit" disabled={mutualMut.isPending}>Save Check</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Prepare Connection Modal (Scenario 1 check!) */}
      <Modal
        open={Boolean(prepareMatch)}
        title="Prepare Connection Workflow"
        subtitle="Scenario 1: Always verify existing connection status before initiating any request."
        onClose={() => setPrepareMatch(null)}
      >
        {prepareMatch && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              prepareMut.mutate({
                match_id: prepareMatch.id,
                existing_connection_status: String(fd.get("existing_connection_status")),
                message_draft: String(fd.get("message_draft") || "") || null,
              });
            }}
          >
            <div>
              <Label>Existing Connection Status</Label>
              <Select name="existing_connection_status" defaultValue="STATUS_UNVERIFIED">
                <option value="NOT_CONNECTED">Not Connected (prepare REQUEST_PENDING)</option>
                <option value="CONNECTED">Already Connected (mark ALREADY_CONNECTED)</option>
                <option value="STATUS_UNVERIFIED">Cannot Verify (mark STATUS_UNVERIFIED)</option>
              </Select>
            </div>
            <div>
              <Label>Optional Connection Note Draft</Label>
              <textarea
                name="message_draft"
                rows={3}
                className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                placeholder="Hi! Fellow RVCE student reaching out regarding your experience..."
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setPrepareMatch(null)}>Cancel</Button>
              <Button type="submit" disabled={prepareMut.isPending}>Prepare</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
