import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { supabase } from "@/lib/supabase";
import { useAuthStore } from "@/stores/authStore";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUIStore } from "@/stores/uiStore";

function buildWebSocketUrl(accessToken: string): string {
  const apiBase =
    (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ||
    "http://localhost:8000";
  const wsBase = apiBase.replace(/^http/i, "ws");
  return `${wsBase}/api/v1/ws?token=${encodeURIComponent(accessToken)}`;
}

/**
 * Free-tier-safe WebSocket hook:
 * - Authenticates with the current Supabase JWT.
 * - Sends `ping` every 25s so Render proxies keep the socket open.
 * - Auto-reconnects with exponential backoff (2s → max 30s) on Render sleep/disconnect.
 * - Refreshes persisted notifications from PostgreSQL on every reconnect (zero lost alerts).
 */
export function useRealtimeEvents() {
  const { user } = useAuthStore();
  const queryClient = useQueryClient();
  const setConnected = useRealtimeStore((s) => s.setConnected);
  const setOnlineUserIds = useRealtimeStore((s) => s.setOnlineUserIds);
  const showToast = useUIStore((s) => s.showToast);

  const retryRef = useRef(0);
  const closedByCleanupRef = useRef(false);

  useEffect(() => {
    if (!user) {
      setConnected(false);
      setOnlineUserIds([]);
      return;
    }

    closedByCleanupRef.current = false;
    let socket: WebSocket | null = null;
    let heartbeatTimer: number | null = null;
    let reconnectTimer: number | null = null;

    const cleanupTimers = () => {
      if (heartbeatTimer !== null) {
        window.clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    const connect = async () => {
      if (closedByCleanupRef.current) return;
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token;
      if (!token || closedByCleanupRef.current) return;

      try {
        socket = new WebSocket(buildWebSocketUrl(token));
      } catch {
        scheduleReconnect();
        return;
      }

      socket.onopen = () => {
        if (closedByCleanupRef.current) {
          socket?.close();
          return;
        }
        retryRef.current = 0;
        setConnected(true);
        // Sync any persisted notifications missed while offline / sleeping
        queryClient.invalidateQueries({ queryKey: ["notifications"] });
        queryClient.invalidateQueries({ queryKey: ["user-connections"] });
        heartbeatTimer = window.setInterval(() => {
          if (socket && socket.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 25000);
      };

      socket.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data as string) as {
            type?: string;
            online_user_ids?: string[];
            notification?: {
              type?: string;
              title?: string;
              body?: string;
            };
          };
          if (msg.type === "presence.update" && Array.isArray(msg.online_user_ids)) {
            setOnlineUserIds(msg.online_user_ids);
          } else if (msg.type === "notification.created" && msg.notification) {
            queryClient.invalidateQueries({ queryKey: ["notifications"] });
            queryClient.invalidateQueries({ queryKey: ["user-connections"] });
            queryClient.invalidateQueries({ queryKey: ["student-search"] });
            const isAccepted = msg.notification.type === "CONNECTION_ACCEPTED";
            showToast(
              isAccepted ? "success" : "info",
              msg.notification.body || msg.notification.title || "New notification"
            );
          }
        } catch {
          // Ignore malformed non-JSON messages
        }
      };

      socket.onclose = () => {
        setConnected(false);
        if (heartbeatTimer !== null) {
          window.clearInterval(heartbeatTimer);
          heartbeatTimer = null;
        }
        if (!closedByCleanupRef.current) {
          scheduleReconnect();
        }
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    const scheduleReconnect = () => {
      if (closedByCleanupRef.current) return;
      const delayMs = Math.min(30000, 2000 * 2 ** retryRef.current);
      retryRef.current += 1;
      reconnectTimer = window.setTimeout(connect, delayMs);
    };

    connect();

    return () => {
      closedByCleanupRef.current = true;
      cleanupTimers();
      setConnected(false);
      socket?.close();
    };
  }, [user, queryClient, setConnected, setOnlineUserIds, showToast]);
}
