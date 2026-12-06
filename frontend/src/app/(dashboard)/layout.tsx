import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="workspace">
      <Sidebar />
      <div className="workspace-content">
        <Header />
        <main className="workspace-main">
          <div className="workspace-inner">{children}</div>
        </main>
      </div>
    </div>
  );
}
