import type { NavigateFunction } from "react-router-dom";
import { runRegisteredAction } from "@/registry/componentRegistry";
import { useUIStore } from "@/stores/uiStore";
import type { UIActionInstructionDTO } from "@/types/agent";

const ALLOWED_ROUTES = new Set([
  "/dashboard",
  "/documents",
  "/matching",
  "/connections",
  "/search",
  "/reports",
  "/settings",
]);

/**
 * Execute an ordered list of backend-validated UIAction instructions.
 * - Same-route modal/tab: executes IMMEDIATELY (zero navigation).
 * - Cross-route modal/tab: navigates and queues the action until the destination
 *   page fires `useRegisterPageReady(routePath)` (zero fragile setTimeout!).
 */
export function dispatchUIActions({
  actions,
  currentPath,
  navigate,
}: {
  actions: UIActionInstructionDTO[];
  currentPath: string;
  navigate: NavigateFunction;
}): { executed: number; queued: number; errors: string[] } {
  const store = useUIStore.getState();
  let executed = 0;
  let queued = 0;
  const errors: string[] = [];

  for (const action of actions) {
    if (action.action_type === "NAVIGATE") {
      if (!ALLOWED_ROUTES.has(action.target)) {
        errors.push(`Blocked unregistered route '${action.target}'.`);
        continue;
      }
      if (action.target !== currentPath) {
        navigate(action.target);
        executed += 1;
      }
      continue;
    }

    const targetRoute = action.route_path;
    const isOnTargetRoute = !targetRoute || targetRoute === currentPath;

    if (isOnTargetRoute) {
      const res = runRegisteredAction(action);
      if (res.ok) executed += 1;
      else if (res.error) errors.push(res.error);
    } else {
      store.enqueuePendingAction(action);
      queued += 1;
    }
  }

  return { executed, queued, errors };
}
