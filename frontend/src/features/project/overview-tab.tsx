import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  FileText,
  ListTodo,
  Lock,
  MessageSquare,
  Rocket,
  TriangleAlert,
  UserCheck,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { Badge, Avatar, EmptyState, Skeleton } from "../../components/ui/misc";
import { PriorityBadge, ServiceStatusBadge, StatusBadge } from "../../components/badges";
import { OPEN_TASK_STATUSES, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { queryKeys } from "../../lib/query";
import type { Task, TaskPriority } from "../../lib/types";
import {
  RELEASE_ENV_META,
  RELEASE_STATUS_META,
  SERVICE_META,
  cn,
  formatDateTime,
  formatDueDate,
  formatRelative,
} from "../../lib/utils";
import { LinksCard } from "./links-card";

const PRIORITY_RANK: Record<TaskPriority, number> = {
  urgent: 0,
  high: 1,
  medium: 2,
  low: 3,
};

function Metric({
  label,
  value,
  hint,
  icon,
  tone,
  valueTone,
}: {
  label: string;
  value: string;
  hint: string;
  icon: React.ReactNode;
  tone: string;
  valueTone?: string;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[11px] font-medium text-slate-500">{label}</p>
          <p
            className={cn(
              "mt-1.5 text-2xl font-semibold tracking-tight",
              valueTone ?? "text-slate-900",
            )}
          >
            {value}
          </p>
          <p className="mt-0.5 truncate text-[11px] text-slate-400">{hint}</p>
        </div>
        <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", tone)}>
          {icon}
        </span>
      </div>
    </Card>
  );
}

function TaskRow({
  task,
  onOpenTask,
  showStatus = true,
}: {
  task: Task;
  onOpenTask: (task: Task) => void;
  showStatus?: boolean;
}) {
  const due = formatDueDate(task.due_date);
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpenTask(task)}
        className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-3 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-slate-50"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-medium text-slate-800">
            {task.title}
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-1.5">
            {showStatus ? <StatusBadge status={task.status} /> : null}
            <PriorityBadge priority={task.priority} />
            {task.is_blocked ? (
              <span className="flex items-center gap-0.5 text-[10px] font-medium text-amber-600">
                <Lock className="h-3 w-3" />
                engel
              </span>
            ) : null}
            {!showStatus && task.assignee ? (
              <span className="flex items-center gap-1 text-[11px] text-slate-500">
                <Avatar name={task.assignee.full_name} size="xs" />
                {task.assignee.full_name}
              </span>
            ) : null}
          </span>
        </span>

        <span
          className={cn(
            "hidden shrink-0 text-[11px] font-medium sm:block",
            due?.tone === "overdue"
              ? "text-rose-600"
              : due?.tone === "today"
                ? "text-amber-600"
                : "text-slate-500",
          )}
        >
          {due?.text ?? "—"}
        </span>

        <span className="hidden shrink-0 items-center gap-1 text-[11px] text-slate-400 sm:flex">
          <MessageSquare className="h-3.5 w-3.5" />
          {task.comment_count}
        </span>
      </button>
    </li>
  );
}

export function OverviewTab({
  projectId,
  canWrite,
  onOpenTask,
  onOpenNotes,
  onOpenReleases,
}: {
  projectId: number;
  canWrite: boolean;
  onOpenTask: (task: Task) => void;
  onOpenNotes: () => void;
  onOpenReleases: () => void;
}) {
  const { user } = useAuth();

  const { data: overview, isLoading } = useQuery({
    queryKey: queryKeys.dashboard(projectId),
    queryFn: () => api.dashboard.overview(projectId),
  });

  const { data: notes = [] } = useQuery({
    queryKey: queryKeys.notes(projectId),
    queryFn: () => api.notes.list(projectId),
  });

  const { data: releases = [] } = useQuery({
    queryKey: queryKeys.releases(projectId),
    queryFn: () => api.releases.list(projectId),
  });

  const { data: assigned = [] } = useQuery({
    queryKey: queryKeys.tasks(projectId, { assignee_id: user?.id, view: "overview-mine" }),
    // Açık işler, en fazla 200; öncelik/teslim sıralaması aşağıda istemcide yapılır.
    queryFn: () =>
      api.tasks.list(projectId, {
        assignee_id: user?.id as number,
        status: OPEN_TASK_STATUSES,
        limit: 200,
      }),
    select: (page) => page.items,
    enabled: typeof user?.id === "number",
  });

  if (isLoading || !overview) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-[92px]" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Skeleton className="h-72 lg:col-span-2" />
          <Skeleton className="h-72" />
        </div>
      </div>
    );
  }

  const myTasks = assigned
    .filter((task) => task.status !== "done")
    .sort(
      (a, b) =>
        PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] ||
        (a.due_date ?? "9999-12-31").localeCompare(b.due_date ?? "9999-12-31"),
    );

  const completedThisWeek = overview.throughput.reduce((total, point) => total + point.completed, 0);

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="Açık görev"
          value={String(overview.stats.open_tasks)}
          hint={`${overview.stats.total_tasks} görevden`}
          icon={<ListTodo className="h-4 w-4" />}
          tone="bg-indigo-50 text-indigo-600"
        />
        <Metric
          label="Bana atanan"
          value={String(myTasks.length)}
          hint={user?.full_name ?? "Oturum yok"}
          icon={<UserCheck className="h-4 w-4" />}
          tone="bg-sky-50 text-sky-600"
        />
        <Metric
          label="Geciken"
          value={String(overview.stats.overdue_tasks)}
          hint={
            overview.stats.overdue_tasks > 0 ? "Teslim tarihi geçti" : "Gecikme yok"
          }
          icon={<TriangleAlert className="h-4 w-4" />}
          tone={
            overview.stats.overdue_tasks > 0
              ? "bg-rose-50 text-rose-600"
              : "bg-emerald-50 text-emerald-600"
          }
          valueTone={overview.stats.overdue_tasks > 0 ? "text-rose-600" : undefined}
        />
        <Metric
          label="Bu hafta tamamlanan"
          value={String(completedThisWeek)}
          hint={`%${overview.stats.completion_rate} tamamlanma`}
          icon={<CheckCircle2 className="h-4 w-4" />}
          tone="bg-emerald-50 text-emerald-600"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader
              title="Benim işlerim"
              description="Üzerinde çalışabileceğin açık görevler, öncelik sırasıyla."
              action={
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                  {myTasks.length}
                </span>
              }
            />
            <CardContent className="pt-2">
              {myTasks.length === 0 ? (
                <EmptyState
                  icon={<CheckCircle2 className="h-5 w-5" />}
                  title="Sana atanmış açık görev yok"
                  description="Panodan bir görev alabilir veya yeni bir görev oluşturabilirsin."
                  className="py-8"
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {myTasks.slice(0, 6).map((task) => (
                    <TaskRow key={task.id} task={task} onOpenTask={onOpenTask} />
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader
              title="Yaklaşan teslimler"
              description="Teslim tarihi en yakın açık görevler."
              action={
                <span className="hidden items-center gap-1 text-[11px] text-slate-400 sm:flex">
                  <CalendarClock className="h-3.5 w-3.5" />
                  {overview.upcoming_tasks.length} görev
                </span>
              }
            />
            <CardContent className="pt-2">
              {overview.upcoming_tasks.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  Teslim tarihi olan açık görev yok.
                </p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {overview.upcoming_tasks.map((task) => (
                    <TaskRow key={task.id} task={task} onOpenTask={onOpenTask} showStatus={false} />
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader
              title="Proje notları"
              description="Kurulum, mimari ve karar notları."
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<ArrowRight className="h-3.5 w-3.5" />}
                  onClick={onOpenNotes}
                >
                  Tümü
                </Button>
              }
            />
            <CardContent className="pt-2">
              {notes.length === 0 ? (
                <EmptyState
                  icon={<FileText className="h-5 w-5" />}
                  title="Not yok"
                  description={
                    canWrite
                      ? "Kurulum adımlarını ve mimari kararları ilk not olarak kaydedin."
                      : "Proje yöneticileri not eklediğinde burada görünür."
                  }
                  className="py-6"
                  action={
                    canWrite ? (
                      <Button size="sm" variant="secondary" onClick={onOpenNotes}>
                        Not ekle
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {notes.slice(0, 3).map((note) => (
                    <li key={note.id}>
                      <button
                        type="button"
                        onClick={onOpenNotes}
                        className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-3 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-slate-50"
                      >
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                          <FileText className="h-4 w-4" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13px] font-medium text-slate-800">
                            {note.title}
                          </span>
                          <span className="block truncate text-[11px] text-slate-400">
                            {note.author?.full_name ?? "Bilinmeyen"} · {formatRelative(note.updated_at)}
                          </span>
                        </span>
                        <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-300" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader
              title="Sürümler"
              description="Hangi sürüm nerede yayında."
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<ArrowRight className="h-3.5 w-3.5" />}
                  onClick={onOpenReleases}
                >
                  Tümü
                </Button>
              }
            />
            <CardContent className="pt-2">
              {releases.length === 0 ? (
                <p className="py-5 text-center text-xs text-slate-400">Sürüm kaydı yok.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {releases.slice(0, 3).map((release) => {
                    const env = RELEASE_ENV_META[release.environment];
                    const statusMeta = RELEASE_STATUS_META[release.status];
                    return (
                      <li key={release.id}>
                        <button
                          type="button"
                          onClick={onOpenReleases}
                          className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-2.5 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-slate-50"
                        >
                          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                            <Rocket className="h-4 w-4" />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono text-[12px] font-semibold text-slate-800">
                                {release.version}
                              </span>
                              <Badge className={env.badge}>{env.label}</Badge>
                              <Badge className={statusMeta.badge}>{statusMeta.label}</Badge>
                            </span>
                            <span className="mt-0.5 block truncate text-[11px] text-slate-400">
                              {release.deployed_at
                                ? formatDateTime(release.deployed_at)
                                : "Henüz yayınlanmadı"}
                            </span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-4">
          <LinksCard projectId={projectId} canEdit={canWrite} />

          <Card>
            <CardHeader
              title="Servis sağlığı"
              description={`${overview.services.up}/${overview.services.total} çalışıyor`}
            />
            <CardContent className="pt-2">
              {overview.service_items.length === 0 ? (
                <p className="py-5 text-center text-xs text-slate-400">İzlenen servis yok.</p>
              ) : (
                <ul className="space-y-2">
                  {overview.service_items.slice(0, 5).map((service) => {
                    const meta = SERVICE_META[service.last_status];
                    return (
                      <li key={service.id} className="flex items-center gap-2">
                        <span className={cn("h-2 w-2 shrink-0 rounded-full", meta.dot)} />
                        <span className="min-w-0 flex-1 truncate text-[12px] text-slate-700">
                          {service.name}
                        </span>
                        <span className="shrink-0 text-[11px] text-slate-400">
                          {service.last_latency_ms !== null ? `${service.last_latency_ms} ms` : "—"}
                        </span>
                        <ServiceStatusBadge status={service.last_status} />
                      </li>
                    );
                  })}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Son hareketler" description="Projedeki son değişiklikler." />
            <CardContent className="pt-2">
              {overview.recent_activity.length === 0 ? (
                <p className="py-5 text-center text-xs text-slate-400">Henüz hareket yok.</p>
              ) : (
                <ol className="space-y-3">
                  {overview.recent_activity.slice(0, 5).map((item) => (
                    <li key={item.id} className="flex gap-2.5">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
                      <div className="min-w-0">
                        <p className="text-[12px] leading-relaxed text-slate-600">{item.message}</p>
                        <p className="mt-0.5 text-[10px] text-slate-400">
                          {formatRelative(item.created_at)}
                        </p>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
