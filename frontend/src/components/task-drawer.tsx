import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CalendarDays, Clock3, MessageSquare, Pencil, Send, Trash2, User } from "lucide-react";
import { Drawer } from "./ui/dialog";
import { Button } from "./ui/button";
import { Select, Textarea } from "./ui/form";
import { Avatar, EmptyState, Spinner } from "./ui/misc";
import { LabelChip, PriorityBadge, StatusBadge } from "./badges";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Task, TaskInput, TaskPriority, TaskStatus } from "../lib/types";
import {
  PRIORITY_META,
  STATUS_META,
  TASK_PRIORITIES,
  TASK_STATUSES,
  errorMessage,
  formatDateTime,
  formatRelative,
} from "../lib/utils";

export function TaskDrawer({
  taskId,
  projectId,
  onClose,
  onEdit,
}: {
  taskId: number | null;
  projectId: number;
  onClose: () => void;
  onEdit: (task: Task) => void;
}) {
  const queryClient = useQueryClient();
  const [commentText, setCommentText] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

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

  function invalidate(taskIdToRefresh: number) {
    void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskIdToRefresh) });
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

  return (
    <Drawer
      open={taskId !== null}
      onClose={onClose}
      title={task ? task.title : "Görev"}
      subtitle={
        task ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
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
