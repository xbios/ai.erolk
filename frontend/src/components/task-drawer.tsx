import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { format } from "date-fns";
import { tr } from "date-fns/locale";
import {
  CalendarDays,
  Check,
  Clock3,
  ListChecks,
  Lock,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  Siren,
  Timer,
  Trash2,
  Undo2,
  User,
} from "lucide-react";
import { Drawer } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input, Select, Textarea } from "./ui/form";
import { Avatar, EmptyState, Spinner } from "./ui/misc";
import { IncidentBadge, LabelChip, PriorityBadge, StatusBadge } from "./badges";
import { OPEN_TASK_STATUSES, api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { noteUrl, useCreatePostmortem } from "../lib/postmortem";
import { queryKeys } from "../lib/query";
import type { ChecklistItem, Task, TaskInput, TaskPriority, TaskStatus } from "../lib/types";
import {
  PRIORITY_META,
  STATUS_META,
  TASK_PRIORITIES,
  TASK_STATUSES,
  cn,
  errorMessage,
  formatDateTime,
  RELEASE_ENV_META,
  formatRelative,
  parseDateOnly,
  taskCode,
} from "../lib/utils";

export function TaskDrawer({
  taskId,
  projectId,
  projectKey,
  onClose,
  onEdit,
  canManage = false,
}: {
  taskId: number | null;
  projectId: number;
  projectKey: string;
  onClose: () => void;
  onEdit: (task: Task) => void;
  canManage?: boolean;
}) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { user } = useAuth();
  const postmortem = useCreatePostmortem(projectId);
  const [commentText, setCommentText] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [blockerToAdd, setBlockerToAdd] = useState("");
  const [blockerSearch, setBlockerSearch] = useState("");
  const [blockerQuery, setBlockerQuery] = useState("");
  const [newChecklistItem, setNewChecklistItem] = useState("");
  const [entryHours, setEntryHours] = useState("");
  const [entryNote, setEntryNote] = useState("");
  const [entryDate, setEntryDate] = useState(() => format(new Date(), "yyyy-MM-dd"));

  const { data: task, isLoading } = useQuery({
    queryKey: queryKeys.task(taskId ?? 0),
    queryFn: () => api.tasks.get(taskId as number),
    enabled: taskId !== null,
  });

  const { data: comments = [] } = useQuery({
    queryKey: queryKeys.comments(taskId ?? 0),
    queryFn: () => api.comments.list(taskId as number),
    enabled: taskId !== null,
  });

  const { data: members = [] } = useQuery({
    queryKey: queryKeys.members(projectId),
    queryFn: () => api.members.list(projectId),
    enabled: taskId !== null,
  });

  const { data: releases = [] } = useQuery({
    queryKey: queryKeys.releases(projectId),
    queryFn: () => api.releases.list(projectId),
    enabled: taskId !== null,
  });

  const { data: milestones = [] } = useQuery({
    queryKey: queryKeys.milestones(projectId),
    queryFn: () => api.milestones.list(projectId),
    enabled: taskId !== null,
  });

  useEffect(() => {
    const timer = window.setTimeout(() => setBlockerQuery(blockerSearch.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [blockerSearch]);

  // Engel adayları: açık görevler, sunucuda aranır (başlık, açıklama veya numara).
  const { data: projectTasks = [] } = useQuery({
    queryKey: queryKeys.tasks(projectId, { view: "drawer-blockers", q: blockerQuery }),
    queryFn: () =>
      api.tasks.list(projectId, {
        status: OPEN_TASK_STATUSES,
        q: blockerQuery || undefined,
        limit: 50,
      }),
    select: (page) => page.items,
    placeholderData: keepPreviousData,
    enabled: taskId !== null,
  });

  const { data: timeEntries = [] } = useQuery({
    queryKey: queryKeys.timeEntries(taskId ?? 0),
    queryFn: () => api.tasks.time.list(taskId as number),
    enabled: taskId !== null,
  });

  function invalidate(taskIdToRefresh: number) {
    void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskIdToRefresh) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.milestones(projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.releases(projectId) });
  }

  const update = useMutation({
    mutationFn: (input: Partial<TaskInput>) => api.tasks.update(taskId as number, input),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKeys.task(saved.id), saved);
      invalidate(saved.id);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const addComment = useMutation({
    mutationFn: (text: string) => api.comments.create(taskId as number, text),
    onSuccess: () => {
      setCommentText("");
      void queryClient.invalidateQueries({ queryKey: queryKeys.comments(taskId as number) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskId as number) });
      void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const removeComment = useMutation({
    mutationFn: (commentId: number) => api.comments.remove(commentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.comments(taskId as number) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskId as number) });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const removeTask = useMutation({
    mutationFn: () => api.tasks.remove(taskId as number),
    onSuccess: () => {
      toast.success("Görev silindi");
      invalidate(taskId as number);
      onClose();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const addDependency = useMutation({
    mutationFn: (blockerId: number) => api.tasks.dependencies.add(taskId as number, blockerId),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.task(updated.id), updated);
      setBlockerToAdd("");
      invalidate(updated.id);
      toast.success("Engel eklendi");
    },
    onError: (error) => {
      setBlockerToAdd("");
      toast.error(errorMessage(error));
    },
  });

  const removeDependency = useMutation({
    mutationFn: (blockerId: number) => api.tasks.dependencies.remove(taskId as number, blockerId),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.task(updated.id), updated);
      invalidate(updated.id);
      toast.success("Engel kaldırıldı");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const addChecklist = useMutation({
    mutationFn: (title: string) => api.tasks.checklist.add(taskId as number, title),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.task(updated.id), updated);
      setNewChecklistItem("");
      invalidate(updated.id);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const toggleChecklist = useMutation({
    mutationFn: (item: ChecklistItem) =>
      api.tasks.checklist.update(taskId as number, item.id, { is_done: !item.is_done }),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.task(updated.id), updated);
      invalidate(updated.id);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const removeChecklist = useMutation({
    mutationFn: (itemId: number) => api.tasks.checklist.remove(taskId as number, itemId),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.task(updated.id), updated);
      invalidate(updated.id);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const addTime = useMutation({
    mutationFn: () =>
      api.tasks.time.add(taskId as number, {
        hours: Number(entryHours),
        note: entryNote.trim(),
        spent_on: entryDate || null,
      }),
    onSuccess: () => {
      setEntryHours("");
      setEntryNote("");
      toast.success("Süre kaydedildi");
      invalidateTracking();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const removeTime = useMutation({
    mutationFn: (entryId: number) => api.tasks.time.remove(taskId as number, entryId),
    onSuccess: () => {
      toast.success("Süre kaydı silindi");
      invalidateTracking();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  function invalidateTracking() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.timeEntries(taskId as number) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskId as number) });
    void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
  }

  useEffect(() => {
    setBlockerToAdd("");
    setNewChecklistItem("");
    setEntryHours("");
    setEntryNote("");
    setBlockerSearch("");
  }, [taskId]);

  const availableBlockers = task
    ? projectTasks.filter(
        (candidate) =>
          candidate.id !== task.id &&
          candidate.status !== "done" &&
          !task.blocked_by.some((blocker) => blocker.id === candidate.id),
      )
    : [];

  const checklistDone = task ? task.checklist.filter((item) => item.is_done).length : 0;
  const checklistTotal = task ? task.checklist.length : 0;
  const overEstimate = Boolean(
    task?.estimate_hours && task.logged_hours > task.estimate_hours,
  );

  return (
    <Drawer
      open={taskId !== null}
      onClose={onClose}
      title={task ? task.title : "Görev"}
      subtitle={
        task ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums text-slate-600"
              title="Görev numarası"
            >
              {taskCode(projectKey, task.number)}
            </span>
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
            {task.incident_service ? <IncidentBadge service={task.incident_service} /> : null}
            {task.labels.map((label) => (
              <LabelChip key={label.id} label={label} />
            ))}
          </div>
        ) : undefined
      }
      footer={
        task ? (
          <div className="flex items-center justify-between">
            <Button
              variant={confirmDelete ? "danger" : "ghost"}
              size="sm"
              onClick={() => (confirmDelete ? removeTask.mutate() : setConfirmDelete(true))}
              loading={removeTask.isPending}
              icon={<Trash2 className="h-3.5 w-3.5" />}
            >
              {confirmDelete ? "Silme işlemini onayla" : "Sil"}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => onEdit(task)} icon={<Pencil className="h-3.5 w-3.5" />}>
              Düzenle
            </Button>
          </div>
        ) : null
      }
    >
      {isLoading || !task ? (
        <div className="flex h-40 items-center justify-center">
          <Spinner />
        </div>
      ) : (
        <div className="space-y-6">
          <section>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Açıklama
            </h3>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
              {task.description || "Açıklama eklenmemiş."}
            </p>
          </section>

          <section className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Durum</p>
              <Select
                value={task.status}
                disabled={update.isPending}
                onChange={(event) => update.mutate({ status: event.target.value as TaskStatus })}
              >
                {TASK_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {STATUS_META[status].label}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Öncelik</p>
              <Select
                value={task.priority}
                disabled={update.isPending}
                onChange={(event) => update.mutate({ priority: event.target.value as TaskPriority })}
              >
                {TASK_PRIORITIES.map((priority) => (
                  <option key={priority} value={priority}>
                    {PRIORITY_META[priority].label}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Atanan kişi</p>
              <Select
                value={task.assignee?.id ? String(task.assignee.id) : ""}
                disabled={update.isPending}
                onChange={(event) =>
                  update.mutate({
                    assignee_id: event.target.value ? Number(event.target.value) : null,
                  })
                }
              >
                <option value="">Atanmadı</option>
                {members.map((member) => (
                  <option key={member.user.id} value={member.user.id}>
                    {member.user.full_name}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Teslim tarihi</p>
              <input
                type="date"
                value={task.due_date ?? ""}
                disabled={update.isPending}
                onChange={(event) => update.mutate({ due_date: event.target.value || null })}
                className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-4 focus:ring-indigo-500/10"
              />
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Milestone</p>
              <Select
                value={task.milestone ? String(task.milestone.id) : ""}
                disabled={update.isPending}
                onChange={(event) =>
                  update.mutate({
                    milestone_id: event.target.value ? Number(event.target.value) : null,
                  })
                }
              >
                <option value="">Atanmadı</option>
                {milestones.map((milestone) => (
                  <option key={milestone.id} value={milestone.id}>
                    {milestone.title}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-500">Sürüm</p>
              <Select
                value={task.release ? String(task.release.id) : ""}
                disabled={update.isPending}
                onChange={(event) =>
                  update.mutate({
                    release_id: event.target.value ? Number(event.target.value) : null,
                  })
                }
              >
                <option value="">Atanmadı</option>
                {releases.map((release) => (
                  <option key={release.id} value={release.id}>
                    {release.version} · {RELEASE_ENV_META[release.environment].label}
                  </option>
                ))}
              </Select>
            </div>
          </section>

          <section className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-3 text-[11px] text-slate-500 sm:grid-cols-4">
            <div className="flex items-center gap-1.5">
              <User className="h-3.5 w-3.5" />
              <span className="truncate">{task.created_by?.full_name ?? "—"}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <CalendarDays className="h-3.5 w-3.5" />
              {formatDateTime(task.created_at)}
            </div>
            <div className="flex items-center gap-1.5">
              <Clock3 className="h-3.5 w-3.5" />
              {task.estimate_hours ? `${task.estimate_hours} saat` : "Süre yok"}
            </div>
            <div className="flex items-center gap-1.5">
              <MessageSquare className="h-3.5 w-3.5" />
              {task.comment_count} yorum
            </div>
          </section>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
                <ListChecks className="h-3.5 w-3.5" />
                Checklist
              </h3>
              {checklistTotal > 0 ? (
                <span className="text-[11px] font-medium text-slate-500">
                  {checklistDone}/{checklistTotal}
                </span>
              ) : null}
            </div>

            {checklistTotal > 0 ? (
              <div className="mb-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-emerald-500 transition-all"
                  style={{ width: `${Math.round((checklistDone / checklistTotal) * 100)}%` }}
                />
              </div>
            ) : null}

            {checklistTotal > 0 ? (
              <ul className="mb-2 space-y-0.5">
                {task.checklist.map((item) => (
                  <li
                    key={item.id}
                    className="group flex items-center gap-2 rounded-lg px-1 py-1 transition-colors hover:bg-slate-50"
                  >
                    <button
                      type="button"
                      onClick={() => toggleChecklist.mutate(item)}
                      className={cn(
                        "flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors",
                        item.is_done
                          ? "border-emerald-500 bg-emerald-500 text-white"
                          : "border-slate-300 bg-white text-transparent hover:border-emerald-400",
                      )}
                      aria-label={item.is_done ? "Tamamlanmadı olarak işaretle" : "Tamamlandı olarak işaretle"}
                    >
                      <Check className="h-3 w-3" />
                    </button>
                    <span
                      className={cn(
                        "min-w-0 flex-1 text-xs leading-relaxed",
                        item.is_done ? "text-slate-400 line-through" : "text-slate-700",
                      )}
                    >
                      {item.title}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeChecklist.mutate(item.id)}
                      className="hidden rounded p-1 text-slate-300 transition-colors hover:text-rose-600 group-hover:block"
                      title="Maddeyi sil"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mb-2 text-xs text-slate-400">
                Alt adımları checklist olarak ekleyin.
              </p>
            )}

            <form
              className="flex gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                const trimmed = newChecklistItem.trim();
                if (!trimmed) return;
                addChecklist.mutate(trimmed);
              }}
            >
              <Input
                value={newChecklistItem}
                onChange={(event) => setNewChecklistItem(event.target.value)}
                placeholder="Yeni madde..."
                maxLength={200}
                className="h-9"
              />
              <Button
                type="submit"
                size="sm"
                loading={addChecklist.isPending}
                disabled={!newChecklistItem.trim()}
                icon={<Plus className="h-3.5 w-3.5" />}
              >
                Ekle
              </Button>
            </form>
          </section>

          {task.incident_service ||
          task.postmortem_note_id !== null ||
          task.suspected_release !== null ? (
            <section>
              <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
                <Siren className="h-3.5 w-3.5" />
                Olay
              </h3>
              {task.suspected_release ? (
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    navigate(`/projects/${projectId}?tab=releases`);
                  }}
                  className="mb-2 flex w-full items-center gap-2 rounded-lg bg-rose-50 px-3 py-2 text-left text-xs text-rose-700 ring-1 ring-inset ring-rose-200 transition-colors hover:bg-rose-100"
                  title="Sürümler sekmesinde aç"
                >
                  <Undo2 className="h-3.5 w-3.5 shrink-0" />
                  <span>
                    Şüpheli sürüm:{" "}
                    <span className="font-mono font-semibold">
                      {task.suspected_release.version}
                    </span>
                    {task.suspected_release.deployed_at
                      ? ` · ${formatDateTime(task.suspected_release.deployed_at)} production deploy'u`
                      : ""}
                  </span>
                </button>
              ) : null}
              {task.postmortem_note_id !== null ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => navigate(noteUrl(projectId, task.postmortem_note_id as number))}
                >
                  Postmortem notunu aç
                </Button>
              ) : (
                <div
                  className={cn(
                    "rounded-lg px-3 py-2.5 text-xs leading-relaxed",
                    task.status === "done"
                      ? "bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200"
                      : "bg-slate-50 text-slate-600",
                  )}
                >
                  <p>
                    {task.status === "done"
                      ? "Olay kapandı ama postmortem notu yok. "
                      : "Olay kapanınca kök nedeni ve aksiyonları kayda geçirmek için önerilir. "}
                    Zorunlu değil; taslağın zaman çizelgesi ve etki bölümleri kontrol
                    kayıtlarından doldurulur.
                  </p>
                  <Button
                    size="sm"
                    variant={task.status === "done" ? "primary" : "secondary"}
                    className="mt-2"
                    loading={postmortem.isPending}
                    onClick={() => postmortem.mutate(task.id)}
                  >
                    Postmortem taslağı oluştur
                  </Button>
                </div>
              )}
            </section>
          ) : null}

          <section>
            <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              <Lock className="h-3.5 w-3.5" />
              Engeller
            </h3>

            {task.is_blocked ? (
              <p className="mb-2 rounded-lg bg-amber-50 px-3 py-2 text-[11px] leading-relaxed text-amber-800 ring-1 ring-inset ring-amber-200">
                Bu görev, tamamlanmamış{" "}
                {task.blocked_by.filter((blocker) => blocker.status !== "done").length} görev
                tarafından engelleniyor.
              </p>
            ) : null}

            {task.blocked_by.length === 0 ? (
              <p className="mb-2 text-xs text-slate-400">Bu görevi engelleyen bir iş yok.</p>
            ) : (
              <ul className="mb-2 space-y-1.5">
                {task.blocked_by.map((blocker) => (
                  <li
                    key={blocker.id}
                    className="flex items-center gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5"
                  >
                    <span className="shrink-0 font-mono text-[11px] font-medium tabular-nums text-slate-400">
                      {taskCode(projectKey, blocker.number)}
                    </span>
                    <span
                      className={cn(
                        "min-w-0 flex-1 truncate text-xs",
                        blocker.status === "done"
                          ? "text-slate-400 line-through"
                          : "text-slate-700",
                      )}
                    >
                      {blocker.title}
                    </span>
                    <StatusBadge status={blocker.status} />
                    <button
                      type="button"
                      onClick={() => removeDependency.mutate(blocker.id)}
                      className="rounded p-1 text-slate-400 transition-colors hover:bg-white hover:text-rose-600"
                      title="Engeli kaldır"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <Input
              value={blockerSearch}
              onChange={(event) => setBlockerSearch(event.target.value)}
              placeholder="Engel ara (başlık veya numara)..."
              className="mb-2"
            />
            <Select
              value={blockerToAdd}
              disabled={addDependency.isPending || availableBlockers.length === 0}
              onChange={(event) => {
                const value = event.target.value;
                if (!value) return;
                setBlockerToAdd(value);
                addDependency.mutate(Number(value));
              }}
            >
              <option value="">
                {availableBlockers.length === 0
                  ? blockerQuery
                    ? "Eşleşen açık görev yok"
                    : "Eklenecek görev yok"
                  : "Engel ekle..."}
              </option>
              {availableBlockers.map((candidate) => (
                <option key={candidate.id} value={candidate.id}>
                  {taskCode(projectKey, candidate.number)} · {candidate.title}
                </option>
              ))}
            </Select>
          </section>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
                <Timer className="h-3.5 w-3.5" />
                Süre
              </h3>
              <span className="text-[11px] text-slate-400">{timeEntries.length} kayıt</span>
            </div>

            <div className="mb-2 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-2.5">
              <div>
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Tahmini</p>
                <p className="text-sm font-semibold text-slate-700">
                  {task.estimate_hours ? `${task.estimate_hours} sa` : "—"}
                </p>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Gerçekleşen</p>
                <p
                  className={cn(
                    "text-sm font-semibold",
                    overEstimate ? "text-amber-600" : "text-slate-700",
                  )}
                >
                  {task.logged_hours} sa
                </p>
              </div>
            </div>

            {timeEntries.length > 0 ? (
              <ul className="mb-2 space-y-1">
                {timeEntries.map((entry) => {
                  const spent = parseDateOnly(entry.spent_on);
                  return (
                    <li
                      key={entry.id}
                      className="group flex items-center gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5"
                    >
                      <span className="shrink-0 text-[11px] font-semibold text-slate-700">
                        {entry.hours} sa
                      </span>
                      <span className="min-w-0 flex-1 truncate text-[11px] text-slate-500">
                        {entry.note || "Not yok"}
                      </span>
                      <span className="hidden shrink-0 text-[10px] text-slate-400 sm:block">
                        {entry.user?.full_name ?? "Bilinmeyen"}
                      </span>
                      <span className="shrink-0 text-[10px] text-slate-400">
                        {spent ? format(spent, "d MMM", { locale: tr }) : entry.spent_on}
                      </span>
                      {canManage || entry.user?.id === user?.id ? (
                        <button
                          type="button"
                          onClick={() => removeTime.mutate(entry.id)}
                          className="hidden rounded p-1 text-slate-300 transition-colors hover:text-rose-600 group-hover:block"
                          title="Kaydı sil"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="mb-2 text-xs text-slate-400">Henüz süre kaydı yok.</p>
            )}

            <form
              className="grid gap-2 sm:grid-cols-[80px_1fr_130px_auto]"
              onSubmit={(event) => {
                event.preventDefault();
                if (!entryHours || Number(entryHours) <= 0) return;
                addTime.mutate();
              }}
            >
              <Input
                type="number"
                min={0.25}
                max={24}
                step={0.25}
                value={entryHours}
                onChange={(event) => setEntryHours(event.target.value)}
                placeholder="Saat"
                className="h-9"
              />
              <Input
                value={entryNote}
                onChange={(event) => setEntryNote(event.target.value)}
                placeholder="Ne yaptın?"
                maxLength={500}
                className="h-9"
              />
              <Input
                type="date"
                value={entryDate}
                onChange={(event) => setEntryDate(event.target.value)}
                className="h-9"
              />
              <Button
                type="submit"
                size="sm"
                loading={addTime.isPending}
                disabled={!entryHours || Number(entryHours) <= 0}
                icon={<Plus className="h-3.5 w-3.5" />}
              >
                Ekle
              </Button>
            </form>
          </section>

          <section>
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Yorumlar
            </h3>

            {comments.length === 0 ? (
              <EmptyState title="Henüz yorum yok" description="İlk yorumu siz yazın." className="py-6" />
            ) : (
              <ul className="space-y-3">
                {comments.map((item) => (
                  <li key={item.id} className="group flex gap-3">
                    <Avatar name={item.author?.full_name ?? "?"} size="sm" />
                    <div className="min-w-0 flex-1 rounded-lg bg-slate-50 px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-medium text-slate-800">
                          {item.author?.full_name ?? "Bilinmeyen"}
                        </span>
                        <span className="text-[10px] text-slate-400">
                          {formatRelative(item.created_at)}
                        </span>
                        <button
                          type="button"
                          onClick={() => removeComment.mutate(item.id)}
                          className="ml-auto hidden text-slate-300 transition-colors hover:text-rose-500 group-hover:block"
                          title="Yorumu sil"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-slate-600">
                        {item.body}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <form
              className="mt-4 space-y-2"
              onSubmit={(event) => {
                event.preventDefault();
                const trimmed = commentText.trim();
                if (!trimmed) return;
                addComment.mutate(trimmed);
              }}
            >
              <Textarea
                value={commentText}
                onChange={(event) => setCommentText(event.target.value)}
                rows={3}
                placeholder="Yorum yazın..."
              />
              <div className="flex justify-end">
                <Button
                  type="submit"
                  size="sm"
                  loading={addComment.isPending}
                  disabled={!commentText.trim()}
                  icon={<Send className="h-3.5 w-3.5" />}
                >
                  Yorum ekle
                </Button>
              </div>
            </form>
          </section>
        </div>
      )}
    </Drawer>
  );
}
