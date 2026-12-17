import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ChevronDown,
  ExternalLink,
  Pause,
  Pencil,
  Play,
  RefreshCw,
  Siren,
  Trash2,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "./ui/button";
import { Card } from "./ui/card";
import { Link } from "react-router-dom";
import { ServiceStatusBadge } from "./badges";
import { ServiceDialog } from "./service-dialog";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Service } from "../lib/types";
import {
  cn,
  errorMessage,
  formatDate,
  formatRelative,
  parseApiDate,
  SERVICE_META,
  taskCode,
} from "../lib/utils";

export function ServiceCard({
  service,
  canManage,
}: {
  service: Service;
  canManage: boolean;
}) {
  const queryClient = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [historyHours, setHistoryHours] = useState<24 | 168 | 720>(24);

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: ["services"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    // Kontrol olay görevi açabilir/yorum ekleyebilir; silme olay görevlerinin bağını kaldırır.
    void queryClient.invalidateQueries({ queryKey: ["tasks", service.project_id] });
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  }

  const check = useMutation({
    mutationFn: () => api.services.check(service.id),
    onSuccess: (result) => {
      invalidate();
      void queryClient.invalidateQueries({ queryKey: ["service-checks", service.id] });
      void queryClient.invalidateQueries({ queryKey: ["service-history", service.id] });
      if (result.check.ok) {
        toast.success(`${service.name}: ${result.check.status_code} · ${result.check.latency_ms} ms`);
      } else {
        toast.error(`${service.name}: kontrol başarısız`);
      }
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: () => api.services.remove(service.id),
    onSuccess: () => {
      toast.success("Servis kaldırıldı");
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const toggleActive = useMutation({
    mutationFn: () => api.services.update(service.id, { is_active: !service.is_active }),
    onSuccess: () => {
      invalidate();
      toast.success(service.is_active ? "Servis duraklatıldı" : "Servis yeniden etkinleştirildi");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const { data: checks = [] } = useQuery({
    queryKey: ["service-checks", service.id],
    queryFn: () => api.services.checks(service.id, { limit: 8 }),
    select: (page) => page.items,
    enabled: showHistory,
  });

  const {
    data: history = [],
    isLoading: historyLoading,
    isError: historyError,
  } = useQuery({
    queryKey: ["service-history", service.id, historyHours],
    queryFn: () => api.services.history(service.id, historyHours),
    enabled: showHistory,
  });

  // Deploy işaretleri: projenin sürüm kayıtları (yalnızca grafik açıkken).
  const { data: releases = [] } = useQuery({
    queryKey: queryKeys.releases(service.project_id),
    queryFn: () => api.releases.list(service.project_id),
    enabled: showHistory,
  });

  const chart = useMemo(() => {
    const end = Date.now();
    const start = end - historyHours * 3_600_000;
    const points = history.flatMap((point) => {
      const time = parseApiDate(point.bucket_start)?.getTime();
      return time === undefined ? [] : [{ ...point, t: time }];
    });
    const deploys = releases.flatMap((release) => {
      const time = parseApiDate(release.deployed_at)?.getTime();
      if (time === undefined || time < start || time > end) return [];
      if (release.status === "planned") return [];
      return [{ release, t: time }];
    });
    return { start, end, points, deploys };
  }, [history, releases, historyHours]);

  const meta = SERVICE_META[service.last_status];

  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className={cn("h-2 w-2 rounded-full", meta.dot)} />
            <h3 className="truncate text-sm font-semibold text-slate-900">{service.name}</h3>
            {!service.is_active ? (
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                duraklatıldı
              </span>
            ) : null}
          </div>
          <a
            href={service.url}
            target="_blank"
            rel="noreferrer"
            className="mt-1 flex items-center gap-1 truncate font-mono text-[11px] text-slate-400 hover:text-indigo-600"
          >
            <span className="truncate">{service.url}</span>
            <ExternalLink className="h-3 w-3 shrink-0" />
          </a>
        </div>
        <ServiceStatusBadge status={service.last_status} />
      </div>

      <dl className="mt-4 grid grid-cols-3 gap-2 rounded-lg bg-slate-50 px-3 py-2 text-center">
        <div>
          <dt className="text-[10px] uppercase tracking-wide text-slate-400">Gecikme</dt>
          <dd className="text-xs font-semibold text-slate-800">
            {service.last_latency_ms != null ? `${service.last_latency_ms} ms` : "—"}
          </dd>
        </div>
        <div>
          <dt className="text-[10px] uppercase tracking-wide text-slate-400">24s uptime</dt>
          <dd className="text-xs font-semibold text-slate-800">
            {service.uptime_24h != null ? `%${service.uptime_24h}` : "—"}
          </dd>
        </div>
        <div>
          <dt className="text-[10px] uppercase tracking-wide text-slate-400">Son kontrol</dt>
          <dd className="text-xs font-semibold text-slate-800">
            {service.last_checked_at ? formatRelative(service.last_checked_at) : "yok"}
          </dd>
        </div>
      </dl>

      {service.last_error ? (
        <p className="mt-2 line-clamp-2 rounded-md bg-rose-50 px-2 py-1 text-[11px] text-rose-600">
          {service.last_error}
        </p>
      ) : null}

      {service.open_incident || service.down_since ? (
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
          {service.down_since ? (
            <span className="text-rose-600" title={formatDate(service.down_since, "d MMM yyyy HH:mm")}>
              Kesinti {formatRelative(service.down_since)} başladı
            </span>
          ) : null}
          {service.open_incident ? (
            <Link
              to={`/projects/${service.project_id}?task=${service.open_incident.id}`}
              className="inline-flex items-center gap-1 rounded bg-rose-50 px-1.5 py-0.5 font-medium text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-100"
              title={service.open_incident.title}
            >
              <Siren className="h-3 w-3" />
              Açık olay
              {service.project_key
                ? ` · ${taskCode(service.project_key, service.open_incident.number)}`
                : ""}
            </Link>
          ) : null}
        </div>
      ) : null}

      <div className="mt-3 flex items-center gap-2">
        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
          {service.method}
        </span>
        <span className="text-[10px] text-slate-400">
          {service.expected_status} beklenir · {Math.round(service.interval_seconds / 60)} dk aralık
        </span>

        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={() => setShowHistory((current) => !current)}
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            title="Geçmiş kontroller"
          >
            <ChevronDown className={cn("h-4 w-4 transition-transform", showHistory && "rotate-180")} />
          </button>

          {canManage ? (
            <>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => setEditOpen(true)}
                title="Servisi düzenle"
                aria-label="Servisi düzenle"
              >
                <Pencil className="h-3.5 w-3.5" />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => toggleActive.mutate()}
                loading={toggleActive.isPending}
                title={service.is_active ? "İzlemeyi duraklat" : "İzlemeye devam et"}
                aria-label={service.is_active ? "İzlemeyi duraklat" : "İzlemeye devam et"}
              >
                {service.is_active ? (
                  <Pause className="h-3.5 w-3.5" />
                ) : (
                  <Play className="h-3.5 w-3.5" />
                )}
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => check.mutate()}
                loading={check.isPending}
                title="Şimdi kontrol et"
              >
                {check.isPending ? null : <RefreshCw className="h-3.5 w-3.5" />}
              </Button>
              <Button
                variant={confirmDelete ? "danger" : "ghost"}
                size="icon-sm"
                onClick={() => (confirmDelete ? remove.mutate() : setConfirmDelete(true))}
                loading={remove.isPending}
                title={confirmDelete ? "Silmeyi onayla" : "Servisi sil"}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {showHistory ? (
        <div className="mt-3 border-t border-slate-100 pt-2">
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            Geçmiş performans
          </p>
          <div className="mb-2 flex gap-1">
            {([
              { hours: 24, label: "24 saat" },
              { hours: 168, label: "7 gün" },
              { hours: 720, label: "30 gün" },
            ] as const).map((range) => (
              <button
                key={range.hours}
                type="button"
                aria-pressed={historyHours === range.hours}
                onClick={() => setHistoryHours(range.hours)}
                className={cn(
                  "rounded px-2 py-1 text-[10px] font-medium",
                  historyHours === range.hours
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-500 hover:bg-slate-100",
                )}
              >
                {range.label}
              </button>
            ))}
          </div>
          {historyLoading ? (
            <p className="py-8 text-center text-[11px] text-slate-400">Geçmiş yükleniyor…</p>
          ) : historyError ? (
            <p className="py-8 text-center text-[11px] text-rose-600">
              Geçmiş verisi yüklenemedi.
            </p>
          ) : history.length === 0 ? (
            <p className="py-8 text-center text-[11px] text-slate-400">Bu aralıkta kontrol yok.</p>
          ) : (
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={chart.points}
                  margin={{ top: 14, right: 4, bottom: 0, left: -20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
                  <XAxis
                    dataKey="t"
                    type="number"
                    scale="time"
                    domain={[chart.start, chart.end]}
                    allowDataOverflow
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 9, fill: "#94a3b8" }}
                    tickFormatter={(value: number) =>
                      formatDate(new Date(value).toISOString(), historyHours === 24 ? "HH:mm" : "d MMM")
                    }
                  />
                  <YAxis
                    yAxisId="uptime"
                    domain={[0, 100]}
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 9, fill: "#94a3b8" }}
                    tickFormatter={(value: number) => `${value}%`}
                    width={40}
                  />
                  <YAxis
                    yAxisId="latency"
                    orientation="right"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 9, fill: "#94a3b8" }}
                    tickFormatter={(value: number) => `${value}ms`}
                    width={48}
                  />
                  <Tooltip
                    labelFormatter={(value) =>
                      formatDate(new Date(Number(value)).toISOString(), "d MMM yyyy · HH:mm")
                    }
                    formatter={(value, name) => [
                      name === "Uptime" ? `${value}%` : `${value} ms`,
                      name,
                    ]}
                    contentStyle={{
                      borderRadius: 8,
                      border: "1px solid #e2e8f0",
                      fontSize: 11,
                    }}
                  />
                  {chart.deploys.map(({ release, t }) => {
                    const production = release.environment === "production";
                    const color = release.rollback_candidate
                      ? "#e11d48"
                      : production
                        ? "#6366f1"
                        : "#94a3b8";
                    return (
                      <ReferenceLine
                        key={release.id}
                        yAxisId="uptime"
                        x={t}
                        stroke={color}
                        strokeOpacity={production ? 0.9 : 0.45}
                        strokeDasharray={production ? undefined : "3 3"}
                        label={{
                          value: release.version,
                          position: "insideTopLeft",
                          fontSize: 9,
                          fill: color,
                          opacity: production ? 1 : 0.6,
                        }}
                      />
                    );
                  })}
                  <Line
                    yAxisId="uptime"
                    type="monotone"
                    dataKey="uptime_percent"
                    name="Uptime"
                    stroke="#10b981"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="latency"
                    type="monotone"
                    dataKey="average_latency_ms"
                    name="Gecikme"
                    stroke="#4f46e5"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          {chart.deploys.length > 0 ? (
            <p className="mt-1 text-[10px] text-slate-400">
              Dikey çizgiler deploy anlarıdır: mor production, kesikli diğer ortamlar, kırmızı geri
              alma adayı.
            </p>
          ) : null}
          <p className="mb-1.5 mt-3 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            Son kontroller
          </p>
          {checks.length === 0 ? (
            <p className="text-[11px] text-slate-400">Kayıt yok — "şimdi kontrol et" ile başlayın.</p>
          ) : (
            <ul className="space-y-1">
              {checks.map((item) => (
                <li key={item.id} className="flex items-center gap-2 text-[11px] text-slate-500">
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      item.ok ? "bg-emerald-500" : "bg-rose-500",
                    )}
                  />
                  <span className="w-10 font-mono">{item.status_code ?? "ERR"}</span>
                  <span className="w-16">{item.latency_ms} ms</span>
                  <span className="ml-auto text-slate-400">{formatRelative(item.checked_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
      <ServiceDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        projectId={service.project_id}
        service={service}
      />
    </Card>
  );
}
