import { create } from "zustand";
import type { UIActionInstructionDTO } from "@/types/agent";

/**
 * Global UI & Dynamic UI Automation store (Zustand).
 * Tracks modals, tabs, route-readiness signals, and queued cross-route actions
 * so destination pages execute actions immediately upon mounting (zero setTimeout guessing!).
 */
interface UIState {
  activeModal: string | null;
  modalPayload: Record<string, unknown>;
  activeSettingsTab: string;
  selectedDocumentId: string | null;
  sidebarOpen: boolean;
  readyRoutes: Record<string, boolean>;
  pendingActions: UIActionInstructionDTO[];
  toast: { type: "success" | "error" | "info"; message: string } | null;
  openModal: (modalId: string, payload?: Record<string, unknown>) => void;
  closeModal: () => void;
  setSettingsTab: (tab: string) => void;
  setSelectedDocumentId: (id: string | null) => void;
  setSidebarOpen: (open: boolean) => void;
  markRouteReady: (routePath: string) => void;
  markRouteUnmounted: (routePath: string) => void;
  enqueuePendingAction: (action: UIActionInstructionDTO) => void;
  consumePendingActionsForRoute: (routePath: string) => UIActionInstructionDTO[];
  showToast: (type: "success" | "error" | "info", message: string) => void;
  clearToast: () => void;
}

  export const useUIStore = create<UIState>((set, get) => ({
    activeModal: null,
    modalPayload: {},
    activeSettingsTab: "profile",
    selectedDocumentId: null,
    sidebarOpen: true,
    readyRoutes: {},
    pendingActions: [],
    toast: null,
    openModal: (modalId, payload = {}) => set({ activeModal: modalId, modalPayload: payload }),
    closeModal: () => set({ activeModal: null, modalPayload: {} }),
    setSettingsTab: (tab) => set({ activeSettingsTab: tab }),
    setSelectedDocumentId: (id) => set({ selectedDocumentId: id }),
    setSidebarOpen: (open) => set({ sidebarOpen: open }),
    markRouteReady: (routePath) =>
      set((state) => ({
        readyRoutes: { ...state.readyRoutes, [routePath]: true },
      })),
    markRouteUnmounted: (routePath) =>
      set((state) => ({
        readyRoutes: { ...state.readyRoutes, [routePath]: false },
      })),
    enqueuePendingAction: (action) =>
      set((state) => ({
        pendingActions: [...state.pendingActions, action],
      })),
    consumePendingActionsForRoute: (routePath) => {
      const all = get().pendingActions;
      const matched = all.filter((a) => a.route_path === routePath);
      if (matched.length > 0) {
        set({ pendingActions: all.filter((a) => a.route_path !== routePath) });
      }
      return matched;
    },
    showToast: (type, message) => {
      set({ toast: { type, message } });
      window.setTimeout(() => {
        set((state) => (state.toast?.message === message ? { toast: null } : state));
      }, 4500);
    },
    clearToast: () => set({ toast: null }),
  }));
