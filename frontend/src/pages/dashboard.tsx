import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity as ActivityIcon,
  AlertTriangle,
  ArrowRight,
  ArrowRightLeft,
  CheckCircle2,
  FolderPlus,
  ListTodo,
  MessageSquare,
  Plus,
  Radio,
  UserPlus,
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { format } from "date-fns";
import { tr } from "date-fns/locale";
import { PageHeader } from "../components/page-header";
import { PriorityBadge, ServiceStatusBadge } from "../components/badges";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import { Avatar, EmptyState, Skeleton, Spinner } from "../components/ui/misc";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { queryKeys } from "../lib/query";
import type { Activity, DashboardOverview, Task } from "../lib/types";
import { formatDueDate, formatRelative, parseDateOnly } from "../lib/utils";

const STATUS_COLORS: Record<string, string> = {
  backlog: "#94a3b8",
  todo: "#f59e0b",
  in_progress: "#3b82f6",
  in_review: "#8b5cf6",
  done: "#10b981",
};

function StatCard({
  label,
  value,
  hint,
  icon,
  tone,
}: {
  label: string;
  value: string;
  hint: string;
  icon: React.ReactNode;
  tone: string;
}) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-slate-500">{label}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
          <p className="mt-1 text-[11px] text-slate-400">{hint}</p>
        </div>
        <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${tone}`}>{icon}</span>
      </div>
    </Card>
  );
}

function ThroughputChart({ data }: { data: DashboardOverview["throughput"] }) {
  const chartData = data.map((point) => {
    const date = parseDateOnly(point.date);
    return {
      label: date ? format(date, "EEE", { locale: tr }) : point.date,
      completed: point.completed,
      created: point.created,
    };
  });

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "#94a3b8" }}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "#94a3b8" }}
            width={40}
          />
          <Tooltip
            contentStyle={{
              borderRadius: 10,
              border: "1px solid #e2e8f0",
              fontSize: 12,
              boxShadow: "0 8px 24px rgba(15,23,42,0.08)",
            }}
          />
          <Bar
            dataKey="created"
            name="Oluşturulan"
            fill="#c7d2fe"
            radius={[6, 6, 0, 0]}
            barSize={22}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="completed"
            name="Tamamlanan"
            stroke="#4f46e5"
            strokeWidth={2.5}
            dot={{ r: 3, fill: "#4f46e5" }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function StatusDonut({ data }: { data: DashboardOverview["status_breakdown"] }) {
  const total = data.reduce((sum, item) => sum + item.count, 0);
  const slices = data.filter((item) => item.count > 0);

  return (
    <div>
      <div className="relative h-44">
        {total === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-slate-400">
            Henüz görev yok
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={slices}
                dataKey="count"
                nameKey="label"
                innerRadius={52}
                outerRadius={76}
                paddingAngle={2}
                strokeWidth={0}
                isAnimationActive={false}
              >
                {slices.map((entry) => (
                  <Cell key={entry.status} fill={STATUS_COLORS[entry.status] ?? "#cbd5e1"} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  borderRadius: 10,
                  border: "1px solid #e2e8f0",
                  fontSize: 12,
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        )}
        {total > 0 ? (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-xl font-semibold text-slate-900">{total}</span>
            <span className="text-[10px] uppercase tracking-wide text-slate-400">görev</span>
          </div>
        ) : null}
      </div>

      <ul className="mt-4 space-y-2">
        {data.map((item) => (
          <li key={item.status} className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 text-slate-600">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: STATUS_COLORS[item.status] }}
              />
              {item.label}
            </span>
            <span className="font-medium text-slate-900">{item.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const ACTIVITY_ICONS: Record<string, React.ReactNode> = {
  "task.created": <Plus className="h-3.5 w-3.5" />,
  "task.status_changed": <ArrowRightLeft className="h-3.5 w-3.5" />,
  "task.deleted": <AlertTriangle className="h-3.5 w-3.5" />,
  "comment.created": <MessageSquare className="h-3.5 w-3.5" />,
  "member.added": <UserPlus className="h-3.5 w-3.5" />,
  "project.created": <FolderPlus className="h-3.5 w-3.5" />,
  "service.created": <Radio className="h-3.5 w-3.5" />,
};

function ActivityFeed({ items }: { items: Activity[] }) {
  if (items.length === 0) {
    return <EmptyState title="Henüz aktivite yok" description="Görev oluşturdukça burada görünecek." />;
  }

  return (
    <ul className="space-y-3">
      {items.map((item) => (
        <li key={item.id} className="flex gap-3">
          <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-500">
            {ACTIVITY_ICONS[item.action] ?? <ActivityIcon className="h-3.5 w-3.5" />}
          </span>
          <div className="min-w-0">
            <p className="text-xs leading-relaxed text-slate-700">{item.message}</p>
            <p className="mt-0.5 text-[11px] text-slate-400">{formatRelative(item.created_at)}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

function UpcomingTasks({ tasks }: { tasks: Task[] }) {
  if (tasks.length === 0) {
    return <EmptyState title="Yaklaşan teslim yok" description="Teslim tarihi olan açık görev bulunmuyor." />;
  }

  return (
    <ul className="divide-y divide-slate-100">
      {tasks.map((task) => {
        const due = formatDueDate(task.due_date);
        return (
          <li key={task.id} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-slate-800">{task.title}</p>
              <div className="mt-1 flex items-center gap-2">
                <PriorityBadge priority={task.priority} />
                {due ? (
                  <span
                    className={
                      due.tone === "overdue"
                        ? "text-[11px] font-medium text-rose-600"
                        : due.tone === "today"
                          ? "text-[11px] font-medium text-amber-600"
                          : "text-[11px] text-slate-400"
                    }
                  >
                    {due.text}
                  </span>
                ) : null}
              </div>
            </div>
            {task.assignee ? <Avatar name={task.assignee.full_name} size="xs" /> : null}
          </li>
        );
      })}
    </ul>
  );
}

function ServiceHealth({ items, summary }: { items: DashboardOverview["service_items"]; summary: DashboardOverview["services"] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        title="İzlenen servis yok"
        description="Bir proje açıp servis ekleyerek sağlık takibine başlayın."
      />
    );
  }

  return (
    <div>
      <div className="mb-3 flex items-center gap-3 text-[11px] text-slate-500">
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          {summary.up} çalışıyor
        </span>
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
          {summary.down} sorunlu
        </span>
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
          {summary.unknown} bilinmiyor
        </span>
      </div>

      <ul className="space-y-2.5">
        {items.map((service) => (
          <li key={service.id} className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-slate-800">{service.name}</p>
              <p className="truncate text-[11px] text-slate-400">{service.url}</p>
            </div>
            <ServiceStatusBadge status={service.last_status} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-9 w-64" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((index) => (
          <Skeleton key={index} className="h-28" />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Skeleton className="h-80 lg:col-span-2" />
        <Skeleton className="h-80" />
      </div>
    </div>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: queryKeys.dashboard(),
    queryFn: () => api.dashboard.overview(),
  });

  if (isLoading) return <DashboardSkeleton />;

  if (isError || !data) {
    return (
      <Card className="p-10 text-center">
        <p className="text-sm font-medium text-slate-800">Panel yüklenemedi</p>
        <p className="mt-1 text-xs text-slate-500">
          {error instanceof Error ? error.message : "Bilinmeyen hata"}
        </p>
        <Button className="mt-4" variant="secondary" onClick={() => void refetch()}>
          Tekrar dene
        </Button>
      </Card>
    );
  }

  const firstName = user?.full_name.split(" ")[0] ?? "";
  const today = format(new Date(), "d MMMM EEEE", { locale: tr });

  return (
    <>
      <PageHeader
        title={`Merhaba, ${firstName}`}
        description={`${today} · Ekipteki güncel durum aşağıda.`}
        actions={
          <>
            <Button variant="secondary" onClick={() => void refetch()} icon={<ArrowRight className="h-4 w-4 rotate-180" />}>
              Yenile
            </Button>
            <Link to="/projects">
              <Button icon={<Plus className="h-4 w-4" />}>Projeler</Button>
            </Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Açık görev"
          value={String(data.stats.open_tasks)}
          hint={`${data.stats.unassigned_tasks} atanmamış`}
          icon={<ListTodo className="h-4 w-4 text-indigo-600" />}
          tone="bg-indigo-50"
        />
        <StatCard
          label="Tamamlanma"
          value={`%${data.stats.completion_rate.toLocaleString("tr-TR")}`}
          hint={`${data.stats.done_tasks}/${data.stats.total_tasks} görev tamamlandı`}
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
          tone="bg-emerald-50"
        />
        <StatCard
          label="Geciken"
          value={String(data.stats.overdue_tasks)}
          hint="teslim tarihi geçmiş görevler"
          icon={<AlertTriangle className="h-4 w-4 text-rose-600" />}
          tone="bg-rose-50"
        />
        <StatCard
          label="İzlenen servis"
          value={`${data.stats.services_up}/${data.stats.services_total}`}
          hint={`${data.stats.services_down} sorunlu`}
          icon={<ActivityIcon className="h-4 w-4 text-sky-600" />}
          tone="bg-sky-50"
        />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Haftalık akış"
            description="Son 7 günde oluşturulan ve tamamlanan görevler"
          />
          <CardContent>
            <ThroughputChart data={data.throughput} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Durum dağılımı" description={`${data.stats.projects} proje genelinde`} />
          <CardContent>
            <StatusDonut data={data.status_breakdown} />
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader
            title="Yaklaşan teslimler"
            action={
              <Link to="/projects" className="text-[11px] font-medium text-indigo-600 hover:text-indigo-700">
                Tümü
              </Link>
            }
          />
          <CardContent>
            <UpcomingTasks tasks={data.upcoming_tasks} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title="Servis sağlığı"
            action={
              <Link to="/monitoring" className="text-[11px] font-medium text-indigo-600 hover:text-indigo-700">
                İzleme
              </Link>
            }
          />
          <CardContent>
            <ServiceHealth items={data.service_items} summary={data.services} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Son aktiviteler" />
          <CardContent>
            <ActivityFeed items={data.recent_activity} />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
