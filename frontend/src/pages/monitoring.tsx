import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, CircleCheck, CircleHelp, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "../components/page-header";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { EmptyState, Skeleton } from "../components/ui/misc";
import { ServiceCard } from "../components/service-card";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Service } from "../lib/types";

function SummaryCard({
  label,
  value,
  icon,
  tone,
}: {
  label: string;
  value: number;
  icon: React.ReactNode;
  tone: string;
}) {
  return (
    <Card className="flex items-center gap-3 p-4">
      <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${tone}`}>{icon}</span>
      <div>
        <p className="text-lg font-semibold leading-tight text-slate-900">{value}</p>
        <p className="text-[11px] text-slate-500">{label}</p>
      </div>
    </Card>
  );
}

export function MonitoringPage() {
  const { data: services = [], isLoading } = useQuery({
    queryKey: queryKeys.allServices,
    queryFn: () => api.services.listAll(),
  });

  const { data: projects = [] } = useQuery({
    queryKey: queryKeys.projects,
    queryFn: () => api.projects.list(),
  });

  const roleByProject = useMemo(() => {
    const map = new Map<number, string>();
    for (const project of projects) {
      if (project.my_role) map.set(project.id, project.my_role);
    }
    return map;
  }, [projects]);

  const groups = useMemo(() => {
    const map = new Map<string, Service[]>();
    for (const service of services) {
      const key = service.project_key ?? "—";
      map.set(key, [...(map.get(key) ?? []), service]);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [services]);

  const up = services.filter((service) => service.last_status === "up").length;
  const down = services.filter(
    (service) => service.last_status === "down" || service.last_status === "degraded",
  ).length;
  const unknown = services.length - up - down;

  return (
    <>
      <PageHeader
        title="İzleme"
        description="Tüm projelerdeki servislerin sağlık durumu ve son kontroller."
        actions={
          <Link to="/projects">
            <Button variant="secondary" icon={<Plus className="h-4 w-4" />}>
              Projeden servis ekle
            </Button>
          </Link>
        }
      />

      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Toplam servis"
          value={services.length}
          icon={<Activity className="h-4 w-4 text-slate-600" />}
          tone="bg-slate-100"
        />
        <SummaryCard
          label="Çalışıyor"
          value={up}
          icon={<CircleCheck className="h-4 w-4 text-emerald-600" />}
          tone="bg-emerald-50"
        />
        <SummaryCard
          label="Sorunlu"
          value={down}
          icon={<AlertTriangle className="h-4 w-4 text-rose-600" />}
          tone="bg-rose-50"
        />
        <SummaryCard
          label="Bilinmiyor"
          value={unknown}
          icon={<CircleHelp className="h-4 w-4 text-slate-500" />}
          tone="bg-slate-100"
        />
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-48" />
          <Skeleton className="h-48" />
        </div>
      ) : services.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Activity className="h-5 w-5" />}
            title="İzlenen servis yok"
            description="Bir projeye girip İzleme sekmesinden uç nokta ekleyerek başlayın."
            action={
              <Link to="/projects">
                <Button>Projelere git</Button>
              </Link>
            }
          />
        </Card>
      ) : (
        <div className="space-y-8">
          {groups.map(([projectKey, projectServices]) => (
            <section key={projectKey}>
              <div className="mb-3 flex items-center gap-2">
                <h2 className="font-mono text-xs font-semibold tracking-wide text-slate-500">
                  {projectKey}
                </h2>
                <span className="text-[11px] text-slate-400">{projectServices.length} servis</span>
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                {projectServices.map((service) => {
                  const role = roleByProject.get(service.project_id);
                  return (
                    <ServiceCard
                      key={service.id}
                      service={service}
                      canManage={role !== undefined && role !== "viewer"}
                    />
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  );
}
