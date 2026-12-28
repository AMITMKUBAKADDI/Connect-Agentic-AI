import { useEffect } from "react";
import { runRegisteredAction } from "@/registry/componentRegistry";
import { useUIStore } from "@/stores/uiStore";

/**
 * Signals to the Dynamic UI Executor that a destination page is mounted and ready.
 * Immediately flushes any queued cross-route actions (e.g. OPEN_MODAL / SELECT_TAB)
 * targeting this route — zero setTimeout race conditions!
 */
export function useRegisterPageReady(routePath: string): void {
  const markRouteReady = useUIStore((s) => s.markRouteReady);
  const markRouteUnmounted = useUIStore((s) => s.markRouteUnmounted);
  const consumePendingActionsForRoute = useUIStore((s) => s.consumePendingActionsForRoute);
  const showToast = useUIStore((s) => s.showToast);

  useEffect(() => {
    markRouteReady(routePath);
    const pending = consumePendingActionsForRoute(routePath);
    for (const action of pending) {
      const res = runRegisteredAction(action);
      if (!res.ok && res.error) {
        showToast("error", res.error);
      }
    }
    return () => {
      markRouteUnmounted(routePath);
    };
  }, [routePath, markRouteReady, markRouteUnmounted, consumePendingActionsForRoute, showToast]);
}
