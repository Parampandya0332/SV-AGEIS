import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "SV-AGEIS | AI Video Monitoring",
  description: "Monitor CCTV, webcams and video uploads, and review safety alerts with SV-AGEIS.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="antialiased">
      <body className="min-h-screen flex flex-col bg-background text-foreground transition-all duration-700 selection:bg-cyan-500/30">
        <Providers>
          {children}
        </Providers>
      </body>
    </html>
  );
}
