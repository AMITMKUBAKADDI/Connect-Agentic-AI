import { create } from "zustand";

interface RealtimeState {
  connected: boolean;
  onlineUserIds: string[];
  setConnected: (connected: boolean) => void;
  setOnlineUserIds: (ids: string[]) => void;
}

export const useRealtimeStore = create<RealtimeState>((set) => ({
  connected: false,
  onlineUserIds: [],
  setConnected: (connected) => set({ connected }),
  setOnlineUserIds: (ids) => set({ onlineUserIds: ids }),
}));
