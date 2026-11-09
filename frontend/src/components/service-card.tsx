import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ChevronDown, ExternalLink, RefreshCw, Trash2 } from "lucide-react";
import { Button } from "./ui/button";
import { Card } from "./ui/card";
import { ServiceStatusBadge } from "./badges";
import { api } from "../lib/api";
import type { Service } from "../lib/types";
import { cn, errorMessage, formatRelative, SERVICE_META } from "../lib/utils";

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

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: ["services"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  const check = useMutation({
    mutationFn: () => api.services.check(service.id),
    onSuccess: (result) => {
      invalidate();
      void queryClient.invalidateQueries({ queryKey: ["service-checks", service.id] });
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

  const { data: checks = [] } = useQuery({
    queryKey: ["service-checks", service.id],
    queryFn: () => api.services.checks(service.id, 8),
    enabled: showHistory,
  });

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
    </Card>
  );
}
