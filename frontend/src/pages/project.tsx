import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  FileText,
  Flag,
  KanbanSquare,
  LayoutDashboard,
  List,
  Plus,
  Rocket,
  Scale,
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
import { OverviewTab } from "../features/project/overview-tab";
import { NotesTab } from "../features/project/notes-tab";
import { DecisionsTab } from "../features/project/decisions-tab";
import { RoadmapTab } from "../features/project/roadmap-tab";
import { ReleasesTab } from "../features/project/releases-tab";
import { MonitoringTab } from "../features/project/monitoring-tab";
import { TeamTab } from "../features/project/team-tab";
import { ActivityTab } from "../features/project/activity-tab";
import { ProjectSettings } from "../features/project/project-settings";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Task, TaskStatus } from "../lib/types";
import { RELEASE_ENV_META, cn } from "../lib/utils";

type TabKey =
  | "overview"
  | "board"
  | "list"
  | "roadmap"
  | "releases"
  | "notes"
  | "decisions"
  | "monitoring"
  | "team"
  | "activity"
  | "settings";

const TABS: { key: TabKey; label: string; icon: React.ElementType }[] = [
  { key: "overview", label: "Genel Bakış", icon: LayoutDashboard },
  { key: "board", label: "Pano", icon: KanbanSquare },
  { key: "list", label: "Liste", icon: List },
  { key: "roadmap", label: "Yol Haritası", icon: Flag },
  { key: "releases", label: "Sürümler", icon: Rocket },
  { key: "notes", label: "Notlar", icon: FileText },
  { key: "decisions", label: "Kararlar", icon: Scale },
  { key: "monitoring", label: "İzleme", icon: Activity },
  { key: "team", label: "Ekip", icon: Users },
  { key: "activity", label: "Aktivite", icon: Activity },
  { key: "settings", label: "Ayarlar", icon: Settings2 },
];

export function ProjectPage() {
  const { projectId } = useParams();
  const id = Number(projectId);
  const [tab, setTab] = useState<TabKey>("overview");
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  // ?note= ile istenen not; notlar sekmesi yüklenince açılır.
  const [openNoteId, setOpenNoteId] = useState<number | null>(null);
  const [dialog, setDialog] = useState<{ open: boolean; task: Task | null; status: TaskStatus }>({
    open: false,
    task: null,
    status: "todo",
  });
  const [searchParams, setSearchParams] = useSearchParams();

  // Komut paleti ve bildirimlerden gelen ?task= / ?new= / ?tab= isteklerini aç.
  useEffect(() => {
    if (!Number.isFinite(id)) return;

    const taskParam = Number(searchParams.get("task"));
    const wantsNew = searchParams.get("new") === "1";
    const openTask = Number.isFinite(taskParam) && taskParam > 0;
    const tabParam = TABS.find((item) => item.key === searchParams.get("tab"))?.key;
    const noteParam = Number(searchParams.get("note"));
    const openNote = Number.isFinite(noteParam) && noteParam > 0;

    if (openTask) setSelectedTaskId(taskParam);
    if (openNote) {
      setOpenNoteId(noteParam);
      setSelectedTaskId(null);
    }
    if (wantsNew) setDialog({ open: true, task: null, status: "todo" });
    if (tabParam) setTab(tabParam);

    if (openTask || wantsNew || openNote || searchParams.has("tab")) {
      const next = new URLSearchParams(searchParams);
      next.delete("task");
      next.delete("new");
      next.delete("tab");
      next.delete("note");
      setSearchParams(next, { replace: true });
    }
  }, [id, searchParams, setSearchParams]);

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

  const { data: services = [] } = useQuery({
    queryKey: queryKeys.services(id),
    queryFn: () => api.services.list(id),
    enabled: Number.isFinite(id) && Boolean(project),
  });

  const { data: releases = [] } = useQuery({
    queryKey: queryKeys.releases(id),
    queryFn: () => api.releases.list(id),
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

  const latestLive =
    releases.find(
      (release) => release.status === "deployed" && release.environment === "production",
    ) ?? releases.find((release) => release.status === "deployed");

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

        {services.length > 0 ? (
          <button
            type="button"
            onClick={() => setTab("monitoring")}
            className="flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100"
            title="Servis izlemeyi aç"
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                services.some((service) => service.last_status === "down")
                  ? "bg-rose-500"
                  : services.some((service) => service.last_status === "degraded")
                    ? "bg-amber-500"
                    : "bg-emerald-500",
              )}
            />
            {services.filter((service) => service.last_status === "up").length}/{services.length}{" "}
            servis
          </button>
        ) : null}

        {latestLive ? (
          <button
            type="button"
            onClick={() => setTab("releases")}
            className="flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100"
            title={`${latestLive.version} · ${RELEASE_ENV_META[latestLive.environment].label}`}
          >
            <Rocket className="h-3 w-3 text-slate-400" />
            <span className="font-mono">{latestLive.version}</span>
            <span className="text-slate-400">
              {RELEASE_ENV_META[latestLive.environment].label}
            </span>
          </button>
        ) : null}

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

      {tab === "overview" ? (
        <OverviewTab
          projectId={project.id}
          canWrite={canWrite}
          onOpenTask={(task) => setSelectedTaskId(task.id)}
          onOpenNotes={() => setTab("notes")}
          onOpenReleases={() => setTab("releases")}
        />
      ) : null}

      {tab === "board" ? (
        <BoardView
          projectId={project.id}
          projectKey={project.key}
          onOpenTask={(task) => setSelectedTaskId(task.id)}
          onCreateTask={openCreate}
        />
      ) : null}

      {tab === "list" ? (
        <TaskListView
          projectId={project.id}
          projectKey={project.key}
          onOpenTask={(task) => setSelectedTaskId(task.id)}
        />
      ) : null}

      {tab === "notes" ? (
        <NotesTab
          projectId={project.id}
          projectKey={project.key}
          canWrite={canWrite}
          canManage={canManage}
          openNoteId={openNoteId}
          onNoteOpened={() => setOpenNoteId(null)}
          onOpenTask={setSelectedTaskId}
        />
      ) : null}

      {tab === "decisions" ? (
        <DecisionsTab projectId={project.id} canWrite={canWrite} canManage={canManage} />
      ) : null}

      {tab === "roadmap" ? (
        <RoadmapTab
          projectId={project.id}
          canWrite={canWrite}
          onOpenTask={(task) => setSelectedTaskId(task.id)}
        />
      ) : null}

      {tab === "releases" ? (
        <ReleasesTab
          projectId={project.id}
          projectKey={project.key}
          canWrite={canWrite}
          onOpenTask={setSelectedTaskId}
        />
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
        projectKey={project.key}
        canManage={canManage}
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
