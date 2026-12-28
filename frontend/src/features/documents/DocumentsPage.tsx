import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { FileSpreadsheet, FileUp, Loader2 } from "lucide-react";
import { Button, Card, EmptyState } from "@/components/ui";
import { StatusBadge } from "@/components/StatusBadge";
import { apiClient } from "@/lib/apiClient";
import { formatBytes, formatDateTime } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";
import type { DocumentDTO, PaginatedResponse } from "@/types/domain";

export function DocumentsPage() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const queryClient = useQueryClient();
  const { showToast } = useUIStore();
  const [dragOver, setDragOver] = useState(false);

  const docsQ = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<DocumentDTO>>("/documents?limit=50")).data,
  });

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      const res = await apiClient.post("/documents/upload", form);
      return res.data as { document: DocumentDTO; warnings: string[] };
    },
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      showToast(
        "success",
        `Extracted ${data.document.total_rows_detected} rows (${data.document.duplicate_rows_count} duplicate-flagged, ${data.document.invalid_rows_count} incomplete/invalid).`
      );
    },
    onError: (err: Error) => {
      showToast("error", err.message || "Upload failed.");
    },
  });

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    uploadMut.mutate(files[0]);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Placement Documents</h1>
        <p className="text-sm text-slate-500">
          Upload PDF, `.xlsx`, or `.xls` placement files. Files are validated, stored privately in Supabase Storage, and extracted deterministically.
        </p>
      </div>

      <Card
        className={`cursor-pointer border-2 border-dashed p-10 text-center transition ${
          dragOver ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-white hover:border-blue-400"
        }`}
        onClick={() => fileInputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          handleFiles(e.dataTransfer.files);
        }}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.xlsx,.xls"
          className="hidden"
          onChange={(e) => handleFiles(e.target.files)}
        />
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-blue-50 text-blue-600">
          {uploadMut.isPending ? <Loader2 className="h-6 w-6 animate-spin" /> : <FileUp className="h-6 w-6" />}
        </div>
        <p className="text-sm font-semibold text-slate-900">
          {uploadMut.isPending ? "Uploading & extracting records…" : "Click to upload or drag & drop"}
        </p>
        <p className="mt-1 text-xs text-slate-500">Supports .xlsx, .xls, and .pdf (max 10 MB) • Zero silent drops</p>
      </Card>

      {(docsQ.data?.items ?? []).length === 0 ? (
        <EmptyState
          icon={<FileSpreadsheet className="h-5 w-5" />}
          title="No documents uploaded yet"
          description="Once uploaded, every row—including incomplete or duplicate-name entries—appears for your review before matching."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <tr>
                  <th className="px-4 py-3">File</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Total</th>
                  <th className="px-4 py-3">Valid</th>
                  <th className="px-4 py-3">Incomplete / Invalid</th>
                  <th className="px-4 py-3">Duplicates</th>
                  <th className="px-4 py-3">Uploaded</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docsQ.data?.items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-medium text-slate-900">{doc.original_filename}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatBytes(doc.file_size_bytes)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={doc.processing_status} />
                    </td>
                    <td className="px-4 py-3">{doc.total_rows_detected}</td>
                    <td className="px-4 py-3 text-emerald-700 font-medium">{doc.valid_rows_count}</td>
                    <td className="px-4 py-3 text-rose-700 font-medium">{doc.invalid_rows_count}</td>
                    <td className="px-4 py-3 text-amber-700 font-medium">{doc.duplicate_rows_count}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(doc.uploaded_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/documents/${doc.id}`}>
                        <Button variant="outline" size="sm">Review rows</Button>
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
  );
}
