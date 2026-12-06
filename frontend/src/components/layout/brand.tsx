import Link from "next/link";
import { Shield } from "lucide-react";

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="brand" aria-label="SV-AGEIS home">
      <span className="brand-mark"><Shield size={20} strokeWidth={2.3} aria-hidden="true" /></span>
      {!compact && <span>SV-AGEIS</span>}
    </Link>
  );
}
