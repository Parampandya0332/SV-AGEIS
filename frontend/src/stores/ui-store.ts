import { create } from "zustand";

export interface UIStore {
  sidebarOpen: boolean;
  theme: "light" | "dark";
  wsStatus: "connecting" | "connected" | "disconnected";
  toggleSidebar: () => void;
  toggleTheme: () => void;
  setSidebarOpen: (open: boolean) => void;
  setWsStatus: (status: "connecting" | "connected" | "disconnected") => void;
}

export const useUIStore = create<UIStore>((set) => ({
  sidebarOpen: true,
  theme: "light",
  wsStatus: "connecting",

  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  toggleTheme: () => set((s) => {
    const nextTheme = s.theme === "light" ? "dark" : "light";
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", nextTheme === "dark");
    }
    return { theme: nextTheme };
  }),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  setWsStatus: (status) => set({ wsStatus: status }),
}));
