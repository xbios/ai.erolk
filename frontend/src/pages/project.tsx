import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  KanbanSquare,
  List,
  Plus,
  Settings2,
  Users,
} from "lucide-react";
import { PageHeader } from "../components/page-header";
import { RoleBadge } from "../components/badges";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { Avatar, Skeleton } from "../components/ui/misc";
import { TaskDialog } from "../components/task-dialog";
import { TaskDrawer } from "../components/task-drawer";
import { BoardView } from "../features/project/board";
import { TaskListView } from "../features/project/task-list";
import { MonitoringTab } from "../features/project/monitoring-tab";
import { TeamTab } from "../features/project/team-tab";
import { ActivityTab } from "../features/project/activity-tab";
import { ProjectSettings } from "../features/project/project-settings";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Task, TaskStatus } from "../lib/types";
import { cn } from "../lib/utils";

type TabKey = "board" | "list" | "monitoring" | "team" | "activity" | "settings";

const TABS: { key: TabKey; label: string; icon: React.ElementType }[] = [
  { key: "board", label: "Pano", icon: KanbanSquare },
  { key: "list", label: "Liste", icon: List },
  { key: "monitoring", label: "İzleme", icon: Activity },
  { key: "team", label: "Ekip", icon: Users },
  { key: "activity", label: "Aktivite", icon: Activity },
  { key: "settings", label: "Ayarlar", icon: Settings2 },
];

export function ProjectPage() {
  const { projectId } = useParams();
  const id = Number(projectId);
  const [tab, setTab] = useState<TabKey>("board");
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  const [dialog, setDialog] = useState<{ open: boolean; task: Task | null; status: TaskStatus }>({
    open: false,
    task: null,
    status: "todo",
  });

  const { data: project, isLoading, isError } = useQuery({
    queryKey: queryKeys.project(id),
    queryFn: () => api.projects.get(id),
    enabled: Number.isFinite(id),
  });

  const { data: members = [] } = useQuery({
    queryKey: queryKeys.members(id),
    queryFn: () => api.members.list(id),
    enabled: Number.isFinite(id) && Boolean(project),
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-10 w-80" />
        <div className="flex gap-4">
          <Skeleton className="h-72 w-72" />
          <Skeleton className="h-72 w-72" />
          <Skeleton className="h-72 w-72" />
        </div>
      </div>
    );
  }

  if (isError || !project) {
    return (
      <Card className="p-10 text-center">
        <p className="text-sm font-semibold text-slate-800">Proje bulunamadı</p>
        <p className="mt-1 text-xs text-slate-500">
          Silinmiş olabilir veya bu projeye erişim yetkiniz yok.
        </p>
        <Link to="/projects" className="mt-4 inline-block">
          <Button variant="secondary">Projelere dön</Button>
        </Link>
      </Card>
    );
  }

  const canWrite = project.my_role !== null && project.my_role !== "viewer";
  const canManage = project.my_role === "admin" || project.my_role === "owner";
  const isOwner = project.my_role === "owner";
  const percent = project.task_count
    ? Math.round((project.done_count / project.task_count) * 100)
    : 0;

  function openCreate(status: TaskStatus = "todo") {
    setDialog({ open: true, task: null, status });
  }

  return (
    <>
      <PageHeader
        breadcrumb={{ label: "Projeler", to: "/projects" }}
        title={
          <span className="flex flex-wrap items-center gap-2.5">
            <span className="rounded-md bg-slate-100 px-2 py-1 font-mono text-xs font-semibold tracking-wide text-slate-600">
              {project.key}
            </span>
            {project.name}
            {project.status === "archived" ? (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
                arşivde
              </span>
            ) : null}
          </span>
        }
        description={project.description || "Açıklama eklenmedi."}
        actions={
          canWrite ? (
            <Button onClick={() => openCreate()} icon={<Plus className="h-4 w-4" />}>
              Yeni görev
            </Button>
          ) : null
        }
      />

      <div className="mb-5 flex flex-wrap items-center gap-4 rounded-xl border border-slate-200/80 bg-white px-4 py-3 shadow-sm">
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-medium text-slate-500">İlerleme</span>
          <div className="h-1.5 w-28 overflow-hidden rounded-full bg-slate-100">
            <div
              className={cn("h-full rounded-full", percent === 100 ? "bg-emerald-500" : "bg-indigo-500")}
              style={{ width: `${percent}%` }}
            />
          </div>
          <span className="text-[11px] font-semibold text-slate-700">
            {project.done_count}/{project.task_count}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex -space-x-1.5">
            {members.slice(0, 5).map((member) => (
              <Avatar key={member.user.id} name={member.user.full_name} size="xs" />
            ))}
          </div>
          <span className="text-[11px] text-slate-500">{project.member_count} üye</span>
        </div>

        {project.my_role ? <RoleBadge role={project.my_role} /> : null}

        <span className="ml-auto text-[11px] text-slate-400">
          {project.task_count} görev · %{percent} tamamlandı
        </span>
      </div>

      <div className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={cn(
              "-mb-px flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition-colors",
              tab === key
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700",
            )}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {tab === "board" ? (
        <BoardView
          projectId={project.id}
          onOpenTask={(task) => setSelectedTaskId(task.id)}
          onCreateTask={openCreate}
        />
      ) : null}

      {tab === "list" ? (
        <TaskListView projectId={project.id} onOpenTask={(task) => setSelectedTaskId(task.id)} />
      ) : null}

      {tab === "monitoring" ? (
        <MonitoringTab projectId={project.id} canManage={canWrite} />
      ) : null}

      {tab === "team" ? <TeamTab project={project} canManage={canManage} /> : null}

      {tab === "activity" ? <ActivityTab projectId={project.id} /> : null}

      {tab === "settings" ? (
        <ProjectSettings project={project} canManage={canManage} isOwner={isOwner} />
      ) : null}

      <TaskDrawer
        taskId={selectedTaskId}
        projectId={project.id}
        onClose={() => setSelectedTaskId(null)}
        onEdit={(task) => {
          setSelectedTaskId(null);
          setDialog({ open: true, task, status: task.status });
        }}
      />

      <TaskDialog
        open={dialog.open}
        onClose={() => setDialog((current) => ({ ...current, open: false }))}
        projectId={project.id}
        task={dialog.task}
        defaultStatus={dialog.status}
      />
    </>
  );
}
