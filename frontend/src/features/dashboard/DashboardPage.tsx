import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, FileSpreadsheet, FileUp, GitCompare, ShieldAlert, UserCheck } from "lucide-react";
import { Button, Card, EmptyState } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient, pingBackendHealth } from "@/lib/apiClient";
import { formatDateTime } from "@/lib/utils";
import type { ConnectionRequestDTO, DocumentDTO, NetworkingSettingsDTO, PaginatedResponse } from "@/types/domain";

export function DashboardPage() {
  const healthQ = useQuery({ queryKey: ["health"], queryFn: pingBackendHealth, retry: 1 });
  const docsQ = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<DocumentDTO>>("/documents?limit=5")).data,
  });
  const connsQ = useQuery({
    queryKey: ["connections"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<ConnectionRequestDTO>>("/connections?limit=200")).data,
  });
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await apiClient.get<NetworkingSettingsDTO>("/me/settings")).data,
  });

  const conns = connsQ.data?.items ?? [];
  const sentCount = conns.filter((c) => c.connection_status === "REQUEST_SENT").length;
  const alreadyCount = conns.filter((c) => c.connection_status === "ALREADY_CONNECTED").length;
  const pendingCount = conns.filter((c) => c.connection_status === "REQUEST_PENDING").length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="text-sm text-slate-500">
            Track placement uploads, college-first identity verification, and connection workflows.
          </p>
        </div>
        <Link to="/documents">
          <Button>
            <FileUp className="h-4 w-4" />
            Upload Placement File
          </Button>
        </Link>
      </div>

      {healthQ.isError && (
        <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          Backend API is unreachable or waking up from sleep. Ensure FastAPI is running on your configured API URL.
        </div>
      )}

      {settingsQ.data?.mutual_rule_type === "UNCONFIGURED" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4">
          <div className="text-xs text-blue-900">
            <span className="font-semibold">Configure your mutual-connection rule:</span> No default threshold is assumed. Choose your rule before running matching.
          </div>
          <Link to="/settings">
            <Button variant="outline" size="sm">
              Open Settings <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Uploaded Documents</span>
            <FileUp className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{docsQ.data?.total ?? 0}</p>
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Verified Sent</span>
            <UserCheck className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-700">{sentCount}</p>
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Already Connected</span>
            <GitCompare className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-blue-700">{alreadyCount}</p>
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Awaiting Confirmation</span>
            <FileSpreadsheet className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-indigo-700">{pendingCount}</p>
        </Card>
      </div>

      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Recent Placement Documents</h2>
          <Link to="/documents" className="text-xs font-medium text-blue-600 hover:underline">
            View all
          </Link>
        </div>

        {(docsQ.data?.items ?? []).length === 0 ? (
          <EmptyState
            icon={<FileUp className="h-5 w-5" />}
            title="No placement files uploaded yet"
            description="Upload your real Excel (.xlsx / .xls) or PDF placement sheet to extract student records. No dummy data is preloaded."
            action={
              <Link to="/documents">
                <Button>Upload your first file</Button>
              </Link>
            }
          />
        ) : (
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Filename</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Rows</th>
                    <th className="px-4 py-3">Duplicates</th>
                    <th className="px-4 py-3">Uploaded</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {docsQ.data?.items.map((doc) => (
                    <tr key={doc.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-medium text-slate-900">{doc.original_filename}</td>
                      <td className="px-4 py-3">
                        <StatusBadge status={doc.processing_status} />
                      </td>
                      <td className="px-4 py-3 text-slate-600">{doc.total_rows_detected}</td>
                      <td className="px-4 py-3 text-amber-700">{doc.duplicate_rows_count}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(doc.uploaded_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <Link to={`/documents/${doc.id}`} className="text-xs font-semibold text-blue-600 hover:underline">
                          Review →
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
