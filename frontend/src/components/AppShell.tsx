import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CheckCheck,
  FileSpreadsheet,
  FileUp,
  GitCompare,
  LayoutDashboard,
  LogOut,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCheck,
  X,
} from "lucide-react";
import { Button, Modal } from "@/components/ui";
import { AgentChatDrawer } from "@/features/agent/AgentChatDrawer";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { apiClient } from "@/lib/apiClient";
import { cn, formatDateTime } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUIStore } from "@/stores/uiStore";

interface NotificationDTO {
  id: string;
  type: "CONNECTION_REQUEST" | "CONNECTION_ACCEPTED" | "CONNECTION_REJECTED" | "SYSTEM";
  title: string;
  body: string;
  link_path: string | null;
  is_read: boolean;
  created_at: string | null;
}

interface NotificationsResponseDTO {
  unread_count: number;
  items: NotificationDTO[];
}

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/documents", label: "Documents & Upload", icon: FileUp },
  { to: "/matching", label: "College-First Match", icon: GitCompare },
  { to: "/connections", label: "Connections", icon: UserCheck },
  { to: "/search", label: "Search Students", icon: Search },
  { to: "/reports", label: "Excel Reports", icon: FileSpreadsheet },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppShell() {
  useRealtimeEvents();
  const { user, signOut } = useAuthStore();
  const { toast, clearToast, activeModal, openModal, closeModal } = useUIStore();
  const wsConnected = useRealtimeStore((s) => s.connected);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [agentOpen, setAgentOpen] = useState(false);
  const signOutConfirmOpen = activeModal === "sign_out_confirm";
  const notificationsOpen = activeModal === "notifications-modal";

  const notificationsQ = useQuery({
    queryKey: ["notifications"],
    queryFn: async () => (await apiClient.get<NotificationsResponseDTO>("/notifications?limit=30")).data,
    enabled: Boolean(user),
    // Fallback poll ONLY when WebSocket is disconnected (e.g. Render waking from sleep)
    refetchInterval: wsConnected ? false : 30000,
  });

  const markReadMut = useMutation({
    mutationFn: async (id: string) => (await apiClient.post(`/notifications/${id}/read`)).data,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAllReadMut = useMutation({
    mutationFn: async () => (await apiClient.post("/notifications/read-all")).data,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const unreadCount = notificationsQ.data?.unread_count ?? 0;
  const notifItems = notificationsQ.data?.items ?? [];

  const handleConfirmSignOut = async () => {
    closeModal();
    await signOut();
    navigate("/login");
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Column 1: Compact Icon-Only Sidebar (expands smoothly on hover) */}
      <aside
        className={cn(
          "group hidden h-full w-16 shrink-0 flex-col overflow-hidden border-r border-slate-800 bg-slate-950 text-slate-100",
          "transition-all duration-200 ease-out hover:w-60 md:flex"
        )}
      >
        {/* Brand */}
        <div className="flex h-16 shrink-0 items-center gap-3 border-b border-slate-800 px-3.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white shadow">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="whitespace-nowrap opacity-0 transition-opacity duration-150 group-hover:opacity-100">
            <p className="text-sm font-bold leading-tight text-white">RVCE Connect AI</p>
            <p className="text-[11px] text-slate-400">College-First Networking</p>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={label}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition whitespace-nowrap",
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="opacity-0 transition-opacity duration-150 group-hover:opacity-100">
                {label}
              </span>
            </NavLink>
          ))}
        </nav>

        {/* AI Assistant Toggle Button */}
        <button
          onClick={() => setAgentOpen((prev) => !prev)}
          title="AI Assistant"
          className={cn(
            "mx-2.5 mb-2.5 flex items-center gap-3 rounded-xl border px-3 py-2.5 text-left text-xs transition whitespace-nowrap",
            agentOpen
              ? "border-indigo-400 bg-indigo-600 text-white"
              : "border-indigo-500/40 bg-indigo-950/60 text-indigo-200 hover:border-indigo-400 hover:bg-indigo-950"
          )}
        >
          <Sparkles className="h-4 w-4 shrink-0" />
          <div className="overflow-hidden opacity-0 transition-opacity duration-150 group-hover:opacity-100">
            <p className="font-semibold leading-tight">AI Assistant</p>
            <p className="text-[10px] opacity-80">{agentOpen ? "Panel open" : "Agent & Ask modes"}</p>
          </div>
        </button>

        {/* User Info & Sign Out */}
        <div className="border-t border-slate-800 px-2.5 py-3">
          <p className="mb-1.5 truncate px-2 text-[11px] font-medium text-slate-300 opacity-0 transition-opacity duration-150 group-hover:opacity-100">
            {user?.email}
          </p>
          <button
            onClick={() => openModal("sign_out_confirm")}
            title="Sign out"
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium text-slate-400 transition hover:bg-slate-800 hover:text-white whitespace-nowrap"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            <span className="opacity-0 transition-opacity duration-150 group-hover:opacity-100">
              Sign out
            </span>
          </button>
        </div>
      </aside>

      {/* Column 2: Main Web Page (resizes cleanly when AI panel opens — zero overlap!) */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5">
          <div className="flex items-center gap-2.5 md:hidden">
            <ShieldCheck className="h-5 w-5 text-blue-600" />
            <span className="text-sm font-bold text-slate-900">RVCE Connect AI</span>
          </div>
          <p className="hidden truncate text-xs font-medium text-slate-500 md:block">
            Mandatory Priority-1 college verification • Human-in-the-loop LinkedIn safety
          </p>
          <div className="flex shrink-0 items-center gap-2">
            <button
              onClick={() => openModal("notifications-modal")}
              title="Notifications"
              className="relative inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
              aria-label="Open notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
                  {unreadCount > 9 ? "9+" : unreadCount}
                </span>
              )}
            </button>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
              Phase 2 Live
            </span>
            {!agentOpen && (
              <button
                onClick={() => setAgentOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700"
              >
                <Sparkles className="h-3.5 w-3.5" />
                AI Assistant
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl p-5 md:p-6">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Column 3: Docked Side-by-Side AI Assistant Panel (fits inside screen, never overlaps!) */}
      {agentOpen && <AgentChatDrawer open={agentOpen} onOpenChange={setAgentOpen} />}

      {/* Global Notifications Modal (Header Bell, Settings button, & AI Agent) */}
      <Modal
        open={notificationsOpen}
        title="Notifications"
        subtitle={
          wsConnected
            ? "Live updates connected"
            : "Reconnecting live stream — persisted alerts still loaded"
        }
        onClose={closeModal}
      >
        <div className="mb-3 flex items-center justify-between gap-2">
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
              wsConnected
                ? "border border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border border-amber-200 bg-amber-50 text-amber-700"
            )}
          >
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                wsConnected ? "bg-emerald-500" : "bg-amber-500"
              )}
            />
            {wsConnected ? "Live" : "Offline / Polling"}
          </span>
          {unreadCount > 0 && (
            <Button
              variant="outline"
              size="sm"
              disabled={markAllReadMut.isPending}
              onClick={() => markAllReadMut.mutate()}
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Mark all read
            </Button>
          )}
        </div>

        <div className="max-h-80 space-y-2 overflow-y-auto">
          {notifItems.length === 0 ? (
            <p className="rounded-lg bg-slate-50 p-4 text-center text-xs text-slate-500">
              No notifications yet. Connection requests and accepted alerts will appear here live.
            </p>
          ) : (
            notifItems.map((n) => (
              <button
                key={n.id}
                type="button"
                onClick={() => {
                  if (!n.is_read) markReadMut.mutate(n.id);
                  if (n.link_path) {
                    closeModal();
                    navigate(n.link_path);
                  }
                }}
                className={cn(
                  "w-full rounded-xl border p-3 text-left transition hover:border-blue-300",
                  n.is_read
                    ? "border-slate-200 bg-white"
                    : "border-blue-200 bg-blue-50/60"
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-xs font-bold text-slate-900">{n.title}</p>
                  {!n.is_read && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-blue-600" />}
                </div>
                <p className="mt-0.5 text-xs text-slate-600">{n.body}</p>
                {n.created_at && (
                  <p className="mt-1 text-[10px] text-slate-400">{formatDateTime(n.created_at)}</p>
                )}
              </button>
            ))
          )}
        </div>
      </Modal>

      {/* Sign Out Confirmation Modal */}
      <Modal
        open={signOutConfirmOpen}
        title="Sign out of RVCE Connect AI?"
        subtitle={user?.email ? `Signed in as ${user.email}` : undefined}
        onClose={closeModal}
      >
        <p className="text-xs text-slate-600">
          Are you sure you want to sign out? You will need to log in again to access your uploaded placement documents, matches, and AI chat history.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="outline" size="sm" onClick={closeModal}>
            Cancel
          </Button>
          <Button variant="danger" size="sm" onClick={handleConfirmSignOut}>
            <LogOut className="h-3.5 w-3.5" />
            Yes, Sign out
          </Button>
        </div>
      </Modal>

      {/* Global Toast */}
      {toast && (
        <div
          className={cn(
            "fixed bottom-5 left-20 z-50 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm font-medium shadow-lg",
            toast.type === "success" && "border-emerald-200 bg-emerald-50 text-emerald-800",
            toast.type === "error" && "border-rose-200 bg-rose-50 text-rose-800",
            toast.type === "info" && "border-blue-200 bg-blue-50 text-blue-800"
          )}
        >
          <span>{toast.message}</span>
          <button onClick={clearToast} className="opacity-70 hover:opacity-100">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
