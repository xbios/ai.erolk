import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, Plus } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { EmptyState, Skeleton } from "../../components/ui/misc";
import { ServiceCard } from "../../components/service-card";
import { ServiceDialog } from "../../components/service-dialog";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";

export function MonitoringTab({
  projectId,
  canManage,
}: {
  projectId: number;
  canManage: boolean;
}) {
  const [dialogOpen, setDialogOpen] = useState(false);

  const { data: services = [], isLoading } = useQuery({
    queryKey: queryKeys.services(projectId),
    queryFn: () => api.services.list(projectId),
  });

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <p className="text-xs text-slate-500">
          {services.length > 0 ? `${services.length} servis izleniyor` : "Henüz servis eklenmedi"}
        </p>
        {canManage ? (
          <Button size="sm" onClick={() => setDialogOpen(true)} icon={<Plus className="h-3.5 w-3.5" />}>
            Servis ekle
          </Button>
        ) : null}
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
            description="Üretim veya staging uç noktalarını ekleyerek gecikme ve uptime takibini başlatın."
            action={
              canManage ? (
                <Button onClick={() => setDialogOpen(true)} icon={<Plus className="h-4 w-4" />}>
                  Servis ekle
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {services.map((service) => (
            <ServiceCard key={service.id} service={service} canManage={canManage} />
          ))}
        </div>
      )}

      <ServiceDialog open={dialogOpen} onClose={() => setDialogOpen(false)} projectId={projectId} />
    </div>
  );
}
