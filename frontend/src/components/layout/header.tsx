"use client";

import Link from "next/link";
import { Bell, Moon, PanelLeftClose, PanelLeftOpen, Sun } from "lucide-react";
import { useUIStore } from "@/stores/ui-store";
import { useAlertStore } from "@/stores/alert-store";

const statusText = {
  connected: "Live connection",
  connecting: "Connecting",
  disconnected: "Offline",
};

export function Header() {
  const { wsStatus, theme, sidebarOpen, toggleTheme, toggleSidebar } = useUIStore();
  const unreadCount = useAlertStore((state) => state.unreadCount);
  const PanelIcon = sidebarOpen ? PanelLeftClose : PanelLeftOpen;
  const ThemeIcon = theme === "light" ? Moon : Sun;

  return (
    <header className="workspace-header">
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="workspace-icon-button workspace-nav-toggle"
          onClick={toggleSidebar}
          aria-label={sidebarOpen ? "Collapse navigation" : "Expand navigation"}
          aria-expanded={sidebarOpen}
        >
          <PanelIcon size={19} aria-hidden="true" />
        </button>
        <span className="text-sm font-semibold tracking-tight">Operations workspace</span>
      </div>
      <div className="flex items-center gap-2 sm:gap-3">
        <span className="workspace-status" data-status={wsStatus} role="status">
          <span aria-hidden="true" />{statusText[wsStatus]}
        </span>
        <Link className="workspace-icon-button relative" href="/alerts" aria-label={unreadCount ? `${unreadCount} new alerts` : "Alerts"}>
          <Bell size={18} aria-hidden="true" />
          {unreadCount > 0 && <span className="workspace-alert-count" aria-hidden="true">{unreadCount > 99 ? "99+" : unreadCount}</span>}
        </Link>
        <button
          type="button"
          className="workspace-icon-button"
          onClick={toggleTheme}
          aria-label={theme === "light" ? "Use dark theme" : "Use light theme"}
        >
          <ThemeIcon size={18} aria-hidden="true" />
        </button>
      </div>
    </header>
  );
}
