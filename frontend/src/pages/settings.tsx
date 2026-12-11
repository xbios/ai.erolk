import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { BookOpen, LogOut, Server, ShieldCheck } from "lucide-react";
import { PageHeader } from "../components/page-header";
import { TelegramCard } from "../components/telegram-card";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import { Avatar } from "../components/ui/misc";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { queryKeys } from "../lib/query";
import { formatDate } from "../lib/utils";

export function SettingsPage() {
  const { user, logout } = useAuth();
  const { data: health } = useQuery({ queryKey: ["health"], queryFn: () => api.health() });

  return (
    <>
      <PageHeader title="Ayarlar" description="Hesabınız ve çalışma ortamı bilgileri." />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Profil" description="Hesabınızla ilişkili temel bilgiler." />
          <CardContent className="space-y-4">
            <div className="flex items-center gap-4">
              <Avatar name={user?.full_name ?? "?"} size="lg" />
              <div>
                <p className="text-sm font-semibold text-slate-900">{user?.full_name}</p>
                <p className="text-xs text-slate-500">{user?.email}</p>
              </div>
            </div>

            <dl className="grid gap-3 rounded-lg bg-slate-50 p-4 text-xs sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Üyelik tarihi</dt>
                <dd className="mt-0.5 font-medium text-slate-800">{formatDate(user?.created_at)}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Hesap durumu</dt>
                <dd className="mt-0.5 font-medium text-emerald-700">
                  {user?.is_active ? "Aktif" : "Pasif"}
                </dd>
              </div>
            </dl>

            <p className="text-[11px] text-slate-400">
              Profil düzenleme ve parola değiştirme Faz 2 kapsamındadır.
            </p>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Oturum" />
            <CardContent className="space-y-3">
              <div className="flex items-start gap-2 text-[11px] leading-relaxed text-slate-500">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                JWT tabanlı oturum. Token tarayıcıda saklanır ve 12 saat geçerlidir.
              </div>
              <Button variant="secondary" size="sm" className="w-full" onClick={logout} icon={<LogOut className="h-3.5 w-3.5" />}>
                Çıkış yap
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="API durumu" />
            <CardContent className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Durum</span>
                <span className="flex items-center gap-1.5 font-medium text-emerald-700">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  {health?.status === "ok" ? "çalışıyor" : "bilinmiyor"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Sürüm</span>
                <span className="font-mono text-slate-700">{health?.version ?? "—"}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Ortam</span>
                <span className="font-mono text-slate-700">{health?.environment ?? "—"}</span>
              </div>

              <a
                href="/api/docs"
                target="_blank"
                rel="noreferrer"
                className="mt-1 flex items-center gap-1.5 text-indigo-600 hover:text-indigo-700"
              >
                <BookOpen className="h-3.5 w-3.5" />
                Swagger dokümanını aç
              </a>
            </CardContent>
          </Card>
        </div>

        <TelegramCard />

        <Card className="lg:col-span-3">
          <CardHeader
            title="Geliştirme ortamı"
            description="Bu iskelet demo veriyle çalışır; üretimde bu bölümü kaldırın."
          />
          <CardContent className="grid gap-4 text-xs sm:grid-cols-3">
            <div className="flex items-start gap-2">
              <Server className="mt-0.5 h-4 w-4 text-slate-400" />
              <div>
                <p className="font-medium text-slate-800">Backend</p>
                <p className="mt-0.5 text-slate-500">FastAPI · SQLModel · SQLite</p>
                <p className="mt-1 font-mono text-[11px] text-slate-400">http://localhost:8000</p>
              </div>
            </div>
            <div className="flex items-start gap-2">
              <Server className="mt-0.5 h-4 w-4 text-slate-400" />
              <div>
                <p className="font-medium text-slate-800">Frontend</p>
                <p className="mt-0.5 text-slate-500">Vite · React 19 · Tailwind 4</p>
                <p className="mt-1 font-mono text-[11px] text-slate-400">http://localhost:3000</p>
              </div>
            </div>
            <div>
              <p className="font-medium text-slate-800">Demo hesabı</p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">demo@devtrack.dev</p>
              <p className="font-mono text-[11px] text-slate-500">demo1234</p>
              <Link to="/projects" className="mt-2 inline-block text-indigo-600 hover:text-indigo-700">
                Projelere git →
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
