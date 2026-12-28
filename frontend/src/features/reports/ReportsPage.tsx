import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSpreadsheet, PlusCircle } from "lucide-react";
import { Button, Card, EmptyState, Label, Select } from "@/components/ui";
import { apiClient } from "@/lib/apiClient";
import { formatDateTime } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import { ALL_CONNECTION_STATUSES, type DocumentDTO, type DocumentStatsDTO, type ExcelReportDTO, type PaginatedResponse } from "@/types/domain";

export function ReportsPage() {
  const queryClient = useQueryClient();
  const { selectedDocumentId, setSelectedDocumentId, showToast } = useUIStore();

  const docsQ = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<DocumentDTO>>("/documents?limit=50")).data,
  });

  const activeDocId = selectedDocumentId || docsQ.data?.items[0]?.id || null;

  const statsQ = useQuery({
    queryKey: ["doc-stats", activeDocId],
    queryFn: async () => (await apiClient.get<DocumentStatsDTO>(`/documents/${activeDocId}/stats`)).data,
    enabled: Boolean(activeDocId),
  });

  const reportsQ = useQuery({
    queryKey: ["reports", activeDocId],
    queryFn: async () => (await apiClient.get<ExcelReportDTO[]>(`/documents/${activeDocId}/reports`)).data,
    enabled: Boolean(activeDocId),
  });

  const generateMut = useMutation({
    mutationFn: async () => (await apiClient.post<ExcelReportDTO>(`/documents/${activeDocId}/reports/excel`)).data,
    onSuccess: (rep) => {
      queryClient.invalidateQueries({ queryKey: ["reports", activeDocId] });
      showToast("success", `Report v${rep.report_version} saved privately to Supabase Storage.`);
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const handleDownload = async (reportId: string) => {
    try {
      const res = await apiClient.get<{ signed_url: string }>(`/reports/${reportId}/download`);
      window.open(res.data.signed_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Download failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Auditable Excel Reports</h1>
          <p className="text-sm text-slate-500">
            Preserves all original columns + appends 16 <code>RVCE_AI_*</code> audit columns across 4 formatted sheets.
          </p>
        </div>

        {(docsQ.data?.items ?? []).length > 0 && (
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-64">
              <Label>Document</Label>
              <Select value={activeDocId ?? ""} onChange={(e) => setSelectedDocumentId(e.target.value)}>
                {docsQ.data?.items.map((d) => (
                  <option key={d.id} value={d.id}>{d.original_filename}</option>
                ))}
              </Select>
            </div>
            <Button disabled={!activeDocId || generateMut.isPending} onClick={() => generateMut.mutate()}>
              <PlusCircle className="h-4 w-4" /> Generate New Report
            </Button>
          </div>
        )}
      </div>

      {statsQ.data && (
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">
            Status Breakdown ({statsQ.data.total_students} total students)
          </h2>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {ALL_CONNECTION_STATUSES.map((st) => (
              <div key={st} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <p className="truncate text-[10px] font-semibold text-slate-500">{st}</p>
                <p className="mt-1 text-lg font-bold text-slate-900">{statsQ.data?.status_counts[st] ?? 0}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {(reportsQ.data ?? []).length === 0 ? (
        <EmptyState
          icon={<FileSpreadsheet className="h-5 w-5" />}
          title="No Excel reports generated yet"
          description="Select a document and click Generate New Report to create a downloadable, formula-sanitized .xlsx workbook."
        />
      ) : (
        <Card className="overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <tr>
                <th className="px-4 py-3">Version</th>
                <th className="px-4 py-3">Filename</th>
                <th className="px-4 py-3">Students</th>
                <th className="px-4 py-3">Generated</th>
                <th className="px-4 py-3 text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {reportsQ.data?.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-blue-700">v{r.report_version}</td>
                  <td className="px-4 py-3 font-medium text-slate-900">{r.filename}</td>
                  <td className="px-4 py-3 text-slate-600">{r.total_students}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(r.generated_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="outline" size="sm" onClick={() => handleDownload(r.id)}>
                      <Download className="h-3.5 w-3.5" /> Signed Link
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
