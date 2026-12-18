import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Check } from "lucide-react";
import { Dialog } from "./ui/dialog";
import { Button } from "./ui/button";
import { Field, Input, Select, Textarea } from "./ui/form";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { Task, TaskInput, TaskStatus } from "../lib/types";
import {
  PRIORITY_META,
  RELEASE_ENV_META,
  STATUS_META,
  TASK_PRIORITIES,
  TASK_STATUSES,
  cn,
  errorMessage,
} from "../lib/utils";

const schema = z.object({
  title: z.string().min(2, "Başlık en az 2 karakter olmalı").max(240),
  description: z.string().max(10000).optional(),
  status: z.enum(TASK_STATUSES),
  priority: z.enum(TASK_PRIORITIES),
  assignee_id: z.string(),
  milestone_id: z.string(),
  release_id: z.string(),
  due_date: z.string(),
  estimate_hours: z.string(),
});

type TaskValues = z.infer<typeof schema>;

export function TaskDialog({
  open,
  onClose,
  projectId,
  task,
  defaultStatus = "todo",
}: {
  open: boolean;
  onClose: () => void;
  projectId: number;
  task?: Task | null;
  defaultStatus?: TaskStatus;
}) {
  const queryClient = useQueryClient();
  const [labelIds, setLabelIds] = useState<number[]>([]);

  const { data: members = [] } = useQuery({
    queryKey: queryKeys.members(projectId),
    queryFn: () => api.members.list(projectId),
    enabled: open,
  });

  const { data: labels = [] } = useQuery({
    queryKey: queryKeys.labels(projectId),
    queryFn: () => api.labels.list(projectId),
    enabled: open,
  });

  const { data: releases = [] } = useQuery({
    queryKey: queryKeys.releases(projectId),
    queryFn: () => api.releases.list(projectId),
    enabled: open,
  });

  const { data: milestones = [] } = useQuery({
    queryKey: queryKeys.milestones(projectId),
    queryFn: () => api.milestones.list(projectId),
    enabled: open,
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<TaskValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: "",
      description: "",
      status: defaultStatus,
      priority: "medium",
      assignee_id: "",
      milestone_id: "",
      release_id: "",
      due_date: "",
      estimate_hours: "",
    },
  });

  useEffect(() => {
    if (!open) return;
    if (task) {
      reset({
        title: task.title,
        description: task.description,
        status: task.status,
        priority: task.priority,
        assignee_id: task.assignee ? String(task.assignee.id) : "",
        milestone_id: task.milestone ? String(task.milestone.id) : "",
        release_id: task.release ? String(task.release.id) : "",
        due_date: task.due_date ?? "",
        estimate_hours: task.estimate_hours ? String(task.estimate_hours) : "",
      });
      setLabelIds(task.labels.map((label) => label.id));
    } else {
      reset({
        title: "",
        description: "",
        status: defaultStatus,
        priority: "medium",
        assignee_id: "",
        milestone_id: "",
      release_id: "",
        due_date: "",
        estimate_hours: "",
      });
      setLabelIds([]);
    }
  }, [open, task, defaultStatus, reset]);

  const mutation = useMutation({
    mutationFn: (values: TaskValues) => {
      const payload: TaskInput = {
        title: values.title.trim(),
        description: values.description?.trim() ?? "",
        status: values.status,
        priority: values.priority,
        assignee_id: values.assignee_id ? Number(values.assignee_id) : null,
        milestone_id: values.milestone_id ? Number(values.milestone_id) : null,
        release_id: values.release_id ? Number(values.release_id) : null,
        due_date: values.due_date || null,
        estimate_hours: values.estimate_hours ? Number(values.estimate_hours) : null,
        label_ids: labelIds,
      };
      return task ? api.tasks.update(task.id, payload) : api.tasks.create(projectId, payload);
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.task(saved.id) });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.milestones(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.releases(projectId) });
      toast.success(task ? "Görev güncellendi" : "Görev oluşturuldu");
      onClose();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  function toggleLabel(id: number) {
    setLabelIds((previous) =>
      previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id],
    );
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={task ? "Görevi düzenle" : "Yeni görev"}
      description={task ? `${task.title}` : "Görevi oluşturduktan sonra panoda taşıyabilirsiniz."}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button
            loading={mutation.isPending}
            onClick={handleSubmit((values) => mutation.mutate(values))}
          >
            {task ? "Kaydet" : "Görevi oluştur"}
          </Button>
        </>
      }
    >
      <form className="space-y-4" onSubmit={handleSubmit((values) => mutation.mutate(values))}>
        <Field label="Başlık" htmlFor="task-title" error={errors.title?.message}>
          <Input id="task-title" placeholder="Ne yapılacak?" {...register("title")} />
        </Field>

        <Field label="Açıklama" htmlFor="task-description" error={errors.description?.message}>
          <Textarea
            id="task-description"
            rows={4}
            placeholder="Kabul kriterleri, teknik notlar..."
            {...register("description")}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Durum" htmlFor="task-status">
            <Select id="task-status" {...register("status")}>
              {TASK_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Öncelik" htmlFor="task-priority">
            <Select id="task-priority" {...register("priority")}>
              {TASK_PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {PRIORITY_META[priority].label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Atanan kişi" htmlFor="task-assignee">
            <Select id="task-assignee" {...register("assignee_id")}>
              <option value="">Atanmadı</option>
              {members.map((member) => (
                <option key={member.user.id} value={member.user.id}>
                  {member.user.full_name}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Teslim tarihi" htmlFor="task-due">
            <Input id="task-due" type="date" {...register("due_date")} />
          </Field>

          <Field label="Milestone" htmlFor="task-milestone">
            <Select id="task-milestone" {...register("milestone_id")}>
              <option value="">Atanmadı</option>
              {milestones.map((milestone) => (
                <option key={milestone.id} value={milestone.id}>
                  {milestone.title}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Sürüm" htmlFor="task-release">
            <Select id="task-release" {...register("release_id")}>
              <option value="">Atanmadı</option>
              {releases.map((release) => (
                <option key={release.id} value={release.id}>
                  {release.version} · {RELEASE_ENV_META[release.environment].label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Tahmini süre (saat)" htmlFor="task-estimate" error={errors.estimate_hours?.message}>
            <Input
              id="task-estimate"
              type="number"
              min={0}
              step={0.5}
              placeholder="0"
              {...register("estimate_hours")}
            />
          </Field>
        </div>

        <div className="space-y-1.5">
          <p className="text-[13px] font-medium text-slate-700">Etiketler</p>
          {labels.length === 0 ? (
            <p className="text-xs text-slate-400">Bu projede henüz etiket yok.</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {labels.map((label) => {
                const selected = labelIds.includes(label.id);
                return (
                  <button
                    key={label.id}
                    type="button"
                    onClick={() => toggleLabel(label.id)}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition",
                      selected
                        ? "border-transparent text-white shadow-sm"
                        : "border-slate-200 bg-white text-slate-600 hover:border-slate-300",
                    )}
                    style={selected ? { backgroundColor: label.color } : undefined}
                  >
                    {selected ? <Check className="h-3 w-3" /> : null}
                    {label.name}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </form>
    </Dialog>
  );
}
