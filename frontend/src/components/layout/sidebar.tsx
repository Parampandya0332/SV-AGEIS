"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, ChartNoAxesCombined, LayoutGrid, ScanFace, SlidersHorizontal, Video } from "lucide-react";
import { useUIStore } from "@/stores/ui-store";
import { cn } from "@/lib/utils";
import { Brand } from "./brand";

const navItems = [
  { href: "/dashboard", label: "Overview", icon: LayoutGrid },
  { href: "/cameras", label: "Cameras", icon: Video },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/analytics", label: "Analytics", icon: ChartNoAxesCombined },
  { href: "/faces", label: "Known Faces", icon: ScanFace },
  { href: "/thresholds", label: "Thresholds", icon: SlidersHorizontal },
];

export function Sidebar() {
  const pathname = usePathname();
  const sidebarOpen = useUIStore((state) => state.sidebarOpen);

  return (
    <aside className={cn("workspace-sidebar", !sidebarOpen && "workspace-sidebar-compact")}>
      <div className="workspace-brand workspace-brand-wide"><Brand /></div>
      <div className="workspace-brand workspace-brand-small"><Brand compact /></div>
      <nav aria-label="Workspace" className="workspace-nav">
        {navItems.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          return (
            <Link key={href} href={href} aria-current={active ? "page" : undefined} aria-label={label} title={label}>
              <Icon size={19} strokeWidth={1.8} aria-hidden="true" />
              <span>{label}</span>
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
