import type { ReactNode } from "react";
import { Activity, KanbanSquare, LineChart, ShieldCheck } from "lucide-react";

const HIGHLIGHTS = [
  {
    icon: KanbanSquare,
    title: "Kanban ve liste görünümü",
    text: "Görevleri sürükle-bırak ile taşıyın, öncelik ve etiketlerle filtreleyin.",
  },
  {
    icon: LineChart,
    title: "Canlı proje metrikleri",
    text: "Tamamlanma oranı, geciken işler ve haftalık akış tek panelde.",
  },
  {
    icon: Activity,
    title: "Servis sağlığı izleme",
    text: "Uç noktaları kaydedin; gecikme ve uptime geçmişini takip edin.",
  },
];

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="flex min-h-screen bg-white">
      <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-slate-950 p-12 lg:flex">
        <div
          className="pointer-events-none absolute inset-0 opacity-70"
          style={{
            background:
              "radial-gradient(1000px 600px at 15% 0%, rgba(99,102,241,0.28), transparent 60%), radial-gradient(700px 500px at 90% 90%, rgba(56,189,248,0.16), transparent 60%)",
          }}
        />
        <div className="relative flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-400 to-indigo-700 text-sm font-bold text-white shadow-lg shadow-indigo-900/40">
            D
          </span>
          <span className="text-sm font-semibold text-white">DevTrack</span>
        </div>

        <div className="relative max-w-md">
          <h1 className="text-3xl font-semibold leading-tight text-white">
            Projeyi, ekibi ve servisleri tek yerden yönetin.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-400">
            Görev panosu, aktivite akışı ve sağlık kontrolleri; dağınık araçlar yerine tek bir
            çalışma alanında.
          </p>

          <ul className="mt-8 space-y-5">
            {HIGHLIGHTS.map(({ icon: Icon, title: itemTitle, text }) => (
              <li key={itemTitle} className="flex gap-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/5 text-indigo-300 ring-1 ring-inset ring-white/10">
                  <Icon className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-medium text-slate-200">{itemTitle}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative flex items-center gap-2 text-[11px] text-slate-600">
          <ShieldCheck className="h-3.5 w-3.5" />
          JWT ile korunan API · Argon2 parola hash'leme
        </p>
      </div>

      <div className="flex w-full items-center justify-center px-5 py-12 lg:w-1/2">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-400 to-indigo-700 text-sm font-bold text-white">
              D
            </span>
            <span className="text-sm font-semibold text-slate-900">DevTrack</span>
          </div>

          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h2>
          <p className="mt-1 text-sm text-slate-500">{subtitle}</p>

          <div className="mt-7">{children}</div>

          <div className="mt-6 text-center text-xs text-slate-500">{footer}</div>
        </div>
      </div>
    </div>
  );
}
