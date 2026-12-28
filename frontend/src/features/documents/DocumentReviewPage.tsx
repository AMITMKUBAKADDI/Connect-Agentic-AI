import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, FileSpreadsheet, GitCompare, Pencil, UserPlus } from "lucide-react";
import { Button, Card, Input, Label, Modal } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient } from "@/lib/apiClient";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentDTO, PaginatedResponse, StudentDTO } from "@/types/domain";

export function DocumentReviewPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { showToast, setSelectedDocumentId } = useUIStore();

  const [editing, setEditing] = useState<StudentDTO | null>(null);
  const [candStudent, setCandStudent] = useState<StudentDTO | null>(null);

  const docQ = useQuery({
    queryKey: ["document", documentId],
    queryFn: async () => (await apiClient.get<DocumentDTO>(`/documents/${documentId}`)).data,
    enabled: Boolean(documentId),
  });

  const studentsQ = useQuery({
    queryKey: ["students", documentId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<StudentDTO>>(`/documents/${documentId}/students?limit=200`)).data,
    enabled: Boolean(documentId),
  });

  const approveAllMut = useMutation({
    mutationFn: async (ids: string[]) =>
      (await apiClient.post(`/documents/${documentId}/students/approve`, { student_ids: ids, approved: true })).data,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["students", documentId] });
      queryClient.invalidateQueries({ queryKey: ["document", documentId] });
      showToast("success", `Approved ${res.updated_count} student records.`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const matchMut = useMutation({
    mutationFn: async () => (await apiClient.post(`/documents/${documentId}/match`)).data,
    onSuccess: (res) => {
      setSelectedDocumentId(documentId ?? null);
      showToast(
        "success",
        `Matching complete: ${res.eligible_count} eligible, ${res.college_mismatch_count} college mismatch, ${res.college_unverified_count} unverified.`
      );
      navigate("/matching");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const reportMut = useMutation({
    mutationFn: async () => (await apiClient.post(`/documents/${documentId}/reports/excel`)).data,
    onSuccess: (res) => {
      showToast("success", `Generated Excel report v${res.report_version} (${res.filename}).`);
      navigate("/reports");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const updateStudentMut = useMutation({
    mutationFn: async (payload: { id: string; body: Record<string, unknown> }) =>
      (await apiClient.patch(`/students/${payload.id}`, payload.body)).data,
    onSuccess: () => {
      setEditing(null);
      queryClient.invalidateQueries({ queryKey: ["students", documentId] });
      showToast("success", "Student record updated & re-normalized.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const addCandidateMut = useMutation({
    mutationFn: async (payload: { studentId: string; body: Record<string, unknown> }) =>
      (await apiClient.post(`/students/${payload.studentId}/candidates`, payload.body)).data,
    onSuccess: () => {
      setCandStudent(null);
      showToast("success", "Candidate LinkedIn profile added. Run matching to verify college first.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const students = studentsQ.data?.items ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/documents" className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-900">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to documents
          </Link>
          <h1 className="mt-1 text-xl font-bold text-slate-900">
            {docQ.data?.original_filename ?? "Document Review"}
          </h1>
          <p className="text-xs text-slate-500">
            Review extracted students, fix missing colleges, add candidate LinkedIn profiles, then run college-first matching.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={students.length === 0 || approveAllMut.isPending}
            onClick={() => approveAllMut.mutate(students.map((s) => s.id))}
          >
            <CheckCircle2 className="h-4 w-4" /> Approve All
          </Button>
          <Button
            variant="secondary"
            disabled={students.length === 0 || matchMut.isPending}
            onClick={() => matchMut.mutate()}
          >
            <GitCompare className="h-4 w-4" /> Run College-First Match
          </Button>
          <Button disabled={students.length === 0 || reportMut.isPending} onClick={() => reportMut.mutate()}>
            <FileSpreadsheet className="h-4 w-4" /> Export Excel Report
          </Button>
        </div>
      </div>

      {docQ.data && docQ.data.error_summary.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <p className="font-semibold">Extraction notes:</p>
          <ul className="mt-1 list-disc pl-5">
            {docQ.data.error_summary.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <tr>
                <th className="px-3 py-3">Row</th>
                <th className="px-3 py-3">Student Name</th>
                <th className="px-3 py-3">Placement College</th>
                <th className="px-3 py-3">Branch / Year</th>
                <th className="px-3 py-3">Company</th>
                <th className="px-3 py-3">Status & Errors</th>
                <th className="px-3 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50/70">
                  <td className="px-3 py-3 text-xs text-slate-500">#{s.source_row_number}</td>
                  <td className="px-3 py-3">
                    <div className="font-medium text-slate-900">{s.original_name}</div>
                    {s.is_duplicate_flagged && (
                      <span className="mt-0.5 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                        Duplicate name flagged
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-3">
                    <div className="text-slate-800">{s.original_college_name || <span className="text-rose-600 font-medium">Missing</span>}</div>
                    {s.normalized_college_name && (
                      <div className="text-[11px] text-slate-400">norm: {s.normalized_college_name}</div>
                    )}
                  </td>
                  <td className="px-3 py-3 text-xs text-slate-600">
                    {s.branch || "—"} {s.graduation_year ? `• ${s.graduation_year}` : ""}
                  </td>
                  <td className="px-3 py-3 text-slate-700">{s.company_name || "—"}</td>
                  <td className="px-3 py-3">
                    <StatusBadge status={s.validation_status} />
                    {s.validation_errors.length > 0 && (
                      <p className="mt-1 max-w-xs text-[11px] text-rose-600">{s.validation_errors.join(" ")}</p>
                    )}
                  </td>
                  <td className="px-3 py-3 text-right whitespace-nowrap">
                    <div className="inline-flex gap-1.5">
                      <Button variant="outline" size="sm" onClick={() => setEditing(s)}>
                        <Pencil className="h-3.5 w-3.5" /> Edit
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setCandStudent(s)}>
                        <UserPlus className="h-3.5 w-3.5" /> Candidate
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Edit Student Modal */}
      <Modal open={Boolean(editing)} title="Edit Extracted Student Record" onClose={() => setEditing(null)}>
        {editing && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              updateStudentMut.mutate({
                id: editing.id,
                body: {
                  original_name: String(fd.get("original_name") || ""),
                  original_college_name: String(fd.get("original_college_name") || "") || null,
                  branch: String(fd.get("branch") || "") || null,
                  graduation_year: fd.get("graduation_year") ? Number(fd.get("graduation_year")) : null,
                  company_name: String(fd.get("company_name") || "") || null,
                  user_approved: fd.get("user_approved") === "on",
                },
              });
            }}
          >
            <div>
              <Label>Student Name</Label>
              <Input name="original_name" defaultValue={editing.original_name} required />
            </div>
            <div>
              <Label>College Name (Mandatory Priority-1)</Label>
              <Input name="original_college_name" defaultValue={editing.original_college_name ?? ""} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Branch</Label>
                <Input name="branch" defaultValue={editing.branch ?? ""} />
              </div>
              <div>
                <Label>Graduation Year</Label>
                <Input name="graduation_year" type="number" defaultValue={editing.graduation_year ?? ""} />
              </div>
            </div>
            <div>
              <Label>Company</Label>
              <Input name="company_name" defaultValue={editing.company_name ?? ""} />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" name="user_approved" defaultChecked={editing.user_approved} />
              Approve this record for matching
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setEditing(null)}>Cancel</Button>
              <Button type="submit" disabled={updateStudentMut.isPending}>Save Changes</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Add Candidate LinkedIn Profile Modal */}
      <Modal
        open={Boolean(candStudent)}
        title="Add Candidate LinkedIn Profile"
        subtitle={candStudent ? `For student: ${candStudent.original_name} (${candStudent.original_college_name || "No college"})` : undefined}
        onClose={() => setCandStudent(null)}
      >
        {candStudent && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              addCandidateMut.mutate({
                studentId: candStudent.id,
                body: {
                  provider_type: "user_provided",
                  full_name: String(fd.get("full_name") || ""),
                  profile_url: String(fd.get("profile_url") || "") || null,
                  original_college_name: String(fd.get("original_college_name") || "") || null,
                  branch: String(fd.get("branch") || "") || null,
                  graduation_year: fd.get("graduation_year") ? Number(fd.get("graduation_year")) : null,
                  current_company: String(fd.get("current_company") || "") || null,
                },
              });
            }}
          >
            <p className="rounded-lg bg-slate-50 p-2.5 text-[11px] text-slate-600">
              Enter profile details from LinkedIn manually (zero automated scraping). Priority-1 college matching runs next.
            </p>
            <div>
              <Label>Candidate Full Name</Label>
              <Input name="full_name" defaultValue={candStudent.original_name} required />
            </div>
            <div>
              <Label>Candidate College Name</Label>
              <Input name="original_college_name" placeholder="e.g. RV College of Engineering" />
            </div>
            <div>
              <Label>LinkedIn Profile URL</Label>
              <Input name="profile_url" type="url" placeholder="https://www.linkedin.com/in/..." />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Branch</Label>
                <Input name="branch" defaultValue={candStudent.branch ?? ""} />
              </div>
              <div>
                <Label>Graduation Year</Label>
                <Input name="graduation_year" type="number" defaultValue={candStudent.graduation_year ?? ""} />
              </div>
            </div>
            <div>
              <Label>Current Company</Label>
              <Input name="current_company" defaultValue={candStudent.company_name ?? ""} />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setCandStudent(null)}>Cancel</Button>
              <Button type="submit" disabled={addCandidateMut.isPending}>Add Candidate</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
