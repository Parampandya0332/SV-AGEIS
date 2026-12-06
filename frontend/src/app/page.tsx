import Image from "next/image";
import Link from "next/link";
import { Activity, ArrowDown, ArrowUpRight, BellRing, SlidersHorizontal, Video } from "lucide-react";
import { Brand } from "@/components/layout/brand";

const capabilities = [
  {
    icon: Video,
    title: "Connect your feeds",
    description: "Monitor CCTV and webcams, or review recorded footage in the same workspace.",
    href: "/cameras",
  },
  {
    icon: SlidersHorizontal,
    title: "Tune alert thresholds",
    description: "Adjust monitoring thresholds for each camera and location.",
    href: "/thresholds",
  },
  {
    icon: BellRing,
    title: "Review incidents",
    description: "See which camera triggered an alert and validate or dismiss it from the incident feed.",
    href: "/alerts",
  },
];

export default function Home() {
  return (
    <div className="landing">
      <header className="landing-header">
        <Brand />
        <nav aria-label="Main navigation" className="flex items-center gap-5">
          <a href="#capabilities" className="hidden text-sm font-medium text-muted-foreground hover:text-foreground sm:inline">Capabilities</a>
          <Link href="/dashboard" className="landing-nav-action">
            Dashboard <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
        </nav>
      </header>

      <main>
        <section className="landing-hero" aria-labelledby="hero-heading">
          <div className="landing-copy">
            <p className="landing-eyebrow"><Activity size={17} aria-hidden="true" /> AI video monitoring</p>
            <h1 id="hero-heading">Camera monitoring and incident review</h1>
            <p className="landing-description">
              Monitor live cameras and recorded footage. Review safety alerts from one dashboard.
            </p>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-4">
              <Link href="/dashboard" className="landing-primary">
                Open dashboard <ArrowUpRight size={18} aria-hidden="true" />
              </Link>
              <a href="#capabilities" className="inline-flex items-center gap-2 text-sm font-semibold text-muted-foreground hover:text-foreground">
                Explore features <ArrowDown size={15} aria-hidden="true" />
              </a>
            </div>
          </div>
          <figure className="landing-visual">
            <Image
              src="/sv-ageis-concourse.webp"
              alt="Glass transit concourse at blue hour"
              fill
              sizes="(max-width: 860px) 100vw, 53vw"
              className="object-cover"
              preload
              unoptimized
            />
            <figcaption>Illustrative camera view</figcaption>
          </figure>
        </section>

        <section id="capabilities" className="landing-capabilities" aria-label="Capabilities">
          {capabilities.map(({ icon: Icon, title, description, href }) => (
            <Link key={href} href={href} className="landing-capability">
              <Icon size={22} aria-hidden="true" />
              <div>
                <h2>{title}</h2>
                <p>{description}</p>
              </div>
              <ArrowUpRight size={17} className="landing-capability-arrow" aria-hidden="true" />
            </Link>
          ))}
        </section>
      </main>
    </div>
  );
}
