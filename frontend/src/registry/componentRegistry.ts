/**
 * Approved React Component Registry (Step 2.3/2.4).
 * Maps stable backend capability targets to versioned UI execution handlers.
 * Unregistered targets or mismatched versions are NEVER executed.
 */

import { useUIStore } from "@/stores/uiStore";
import type { UIActionInstructionDTO } from "@/types/agent";

export interface RegisteredUITarget {
  version: number;
  execute: (action: UIActionInstructionDTO) => void;
}

export const COMPONENT_REGISTRY: Record<string, RegisteredUITarget> = {
  // Settings tabs
  "SELECT_TAB:profile": {
    version: 1,
    execute: () => useUIStore.getState().setSettingsTab("profile"),
  },
  "SELECT_TAB:colleges": {
    version: 1,
    execute: () => useUIStore.getState().setSettingsTab("colleges"),
  },
  "SELECT_TAB:networking": {
    version: 1,
    execute: () => useUIStore.getState().setSettingsTab("networking"),
  },
  // Approved Modals
  "OPEN_MODAL:notifications-modal": {
    version: 1,
    execute: (action) => useUIStore.getState().openModal("notifications-modal", action.payload),
  },
  "CLOSE_MODAL:notifications-modal": {
    version: 1,
    execute: () => useUIStore.getState().closeModal(),
  },
  // Global Sign Out confirmation modal (available from any route)
  "OPEN_MODAL:sign_out_confirm": {
    version: 1,
    execute: (action) => useUIStore.getState().openModal("sign_out_confirm", action.payload),
  },
  "CLOSE_MODAL:sign_out_confirm": {
    version: 1,
    execute: () => useUIStore.getState().closeModal(),
  },
};

export function runRegisteredAction(action: UIActionInstructionDTO): { ok: boolean; error?: string } {
  const key = `${action.action_type}:${action.target}`;
  const entry = COMPONENT_REGISTRY[key];
  if (!entry) {
    return { ok: false, error: `Unregistered UI target '${key}'.` };
  }
  if (entry.version !== action.capability_version) {
    return {
      ok: false,
      error: `Version mismatch for '${key}': backend sent v${action.capability_version}, frontend has v${entry.version}. Please refresh.`,
    };
  }
  entry.execute(action);
  return { ok: true };
}
