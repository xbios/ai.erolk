import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  addDays,
  differenceInCalendarDays,
  format,
  startOfDay,
} from "date-fns";
import { tr } from "date-fns/locale";
import {
  CalendarDays,
  CheckCircle2,
  Flag,
  ListTodo,
  Pencil,
  Plus,
  RotateCcw,
  Trash2,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Dialog, Drawer } from "../../components/ui/dialog";
import { Field, Input, Textarea } from "../../components/ui/form";
import { EmptyState, Skeleton } from "../../components/ui/misc";
import { StatusBadge } from "../../components/badges";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Milestone, Task } from "../../lib/types";
import {
  cn,
  errorMessage,
  formatDateTime,
  formatDueDate,
  parseApiDate,
  parseDateOnly,
} from "../../lib/utils";

type Tone = { label: string; className: string };

function milestoneTone(milestone: Milestone): Tone {
  if (milestone.completed_at) {
    return { label: "Tamamlandı", className: "bg-emerald-50 text-emerald-700 ring-emerald-200" };
  }
  const due = parseDateOnly(milestone.due_date);
  if (!due) {
    return { label: "Tarih yok", className: "bg-slate-100 text-slate-600 ring-slate-200" };
  }
  const days = differenceInCalendarDays(due, new Date());
  if (days < 0) {
    return {
      label: `${Math.abs(days)} gün gecikti`,
      className: "bg-rose-50 text-rose-700 ring-rose-200",
    };
  }
  if (days <= 7) {
    return {
      label: days === 0 ? "Bugün" : `${days} gün kaldı`,
      className: "bg-amber-50 text-amber-700 ring-amber-200",
    };
  }
  return { label: `${days} gün kaldı`, className: "bg-slate-100 text-slate-600 ring-slate-200" };
}

function buildBurndown(milestone: Milestone, tasks: Task[]) {
  const due = parseDateOnly(milestone.due_date);
  const createdAt = parseApiDate(milestone.created_at);
  if (!due || !createdAt) return [];

  const start = startOfDay(createdAt);
  const end = startOfDay(due);
  const span = Math.max(1, differenceInCalendarDays(end, start) + 1);
  const days = Math.min(span, 45);
  const total = tasks.length;
  const points: { label: string; remaining: number; ideal: number }[] = [];

  for (let index = 0; index < days; index += 1) {
    const day = addDays(start, index);
    const dayEnd = new Date(day);
    dayEnd.setHours(23, 59, 59, 999);

    const remaining = tasks.filter((task) => {
      const created = parseApiDate(task.created_at);
      if (created && created > dayEnd) return false;
      const completed = task.completed_at ? parseApiDate(task.completed_at) : null;
      return !completed || completed > dayEnd;
    }).length;

    points.push({
      label: format(day, "d MMM", { locale: tr }),
      remaining,
      ideal: Math.max(0, Math.round(total * (1 - index / Math.max(days - 1, 1)))),
    });
  }

  return points;
}

function BurndownChart({ milestone, tasks }: { milestone: Milestone; tasks: Task[] }) {
  const data = useMemo(() => buildBurndown(milestone, tasks), [milestone, tasks]);

  if (data.length === 0) {
    return (
      <p className="rounded-lg bg-slate-50 px-3 py-4 text-center text-[11px] text-slate-400">
        Burndown için teslim tarihi gerekiyor.
      </p>
    );
  }

  return (
    <div className="h-40 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 10, fill: "#94a3b8" }}
            interval="preserveStartEnd"
            minTickGap={24}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 10, fill: "#94a3b8" }}
            width={28}
          />
          <Tooltip
            contentStyle={{
              borderRadius: 10,
              border: "1px solid #e2e8f0",
              fontSize: 12,
              boxShadow: "0 8px 24px rgba(15,23,42,0.08)",
            }}
          />
          <Line
            type="monotone"
            dataKey="ideal"
            name="İdeal"
            stroke="#cbd5e1"
            strokeWidth={2}
            strokeDasharray="4 4"
            dot={false}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="remaining"
            name="Kalan görev"
            stroke="#4f46e5"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RoadmapTab({
  projectId,
  canWrite,
  onOpenTask,
}: {
  projectId: number;
  canWrite: boolean;
  onOpenTask: (task: Task) => void;
}) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Milestone | null>(null);
  const [editor, setEditor] = useState<{ open: boolean; milestone: Milestone | null }>({
    open: false,
    milestone: null,
  });
  const [confirmDelete, setConfirmDelete] = useState<Milestone | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [dueDate, setDueDate] = useState("");

  const { data: milestones = [], isLoading } = useQuery({
    queryKey: queryKeys.milestones(projectId),
    queryFn: () => api.milestones.list(projectId),
  });

  const { data: milestoneTasks = [], isLoading: tasksLoading } = useQuery({
    queryKey: queryKeys.tasks(projectId, { milestone_id: selected?.id, view: "roadmap" }),
    // Burndown milestone'un tüm görevlerine ihtiyaç duyar: sayfalar sonuna kadar izlenir.
    queryFn: () => api.tasks.listAll(projectId, { milestone_id: selected?.id as number }),
    enabled: selected !== null,
  });

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.milestones(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  function openEditor(milestone: Milestone | null) {
    setEditor({ open: true, milestone });
    setTitle(milestone?.title ?? "");
    setDescription(milestone?.description ?? "");
    setDueDate(milestone?.due_date ?? "");
  }

  const save = useMutation({
    mutationFn: () => {
      const input = { title: title.trim(), description: description.trim(), due_date: dueDate || null };
      return editor.milestone
        ? api.milestones.update(projectId, editor.milestone.id, input)
        : api.milestones.create(projectId, input);
    },
    onSuccess: () => {
      toast.success(editor.milestone ? "Milestone güncellendi" : "Milestone eklendi");
      setEditor({ open: false, milestone: null });
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const toggleComplete = useMutation({
    mutationFn: (milestone: Milestone) =>
      api.milestones.update(projectId, milestone.id, { completed: !milestone.completed_at }),
    onSuccess: () => {
      invalidate();
      setSelected(null);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (milestoneId: number) => api.milestones.remove(projectId, milestoneId),
    onSuccess: () => {
      toast.success("Milestone silindi");
      setConfirmDelete(null);
      setSelected(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          {milestones.length > 0
            ? `${milestones.length} milestone · teslim tarihine göre sıralı`
            : "Sürüm hedeflerini milestone olarak planlayın"}
        </p>
        {canWrite ? (
          <Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => openEditor(null)}>
            Yeni milestone
          </Button>
        ) : null}
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      ) : milestones.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Flag className="h-5 w-5" />}
            title="Milestone yok"
            description="Sürüm hedeflerini teslim tarihiyle tanımlayın; ilerleme ve burndown otomatik hesaplanır."
            action={
              canWrite ? (
                <Button onClick={() => openEditor(null)} icon={<Plus className="h-4 w-4" />}>
                  İlk milestone'u oluştur
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {milestones.map((milestone) => {
            const tone = milestoneTone(milestone);
            return (
              <Card key={milestone.id} className="flex flex-col p-4">
                <div className="flex items-start justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => setSelected(milestone)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {milestone.title}
                    </p>
                    <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-slate-500">
                      {milestone.description || "Açıklama eklenmedi."}
                    </p>
                  </button>
                  <span
                    className={cn(
                      "shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset",
                      tone.className,
                    )}
                  >
                    {tone.label}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => setSelected(milestone)}
                  className="mt-3 block w-full text-left"
                >
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={cn(
                          "h-full rounded-full",
                          milestone.completed_at ? "bg-emerald-500" : "bg-indigo-500",
                        )}
                        style={{ width: `${milestone.progress}%` }}
                      />
                    </div>
                    <span className="text-[11px] font-semibold text-slate-600">
                      {milestone.done_count}/{milestone.task_count}
                    </span>
                  </div>

                  <div className="mt-2 flex items-center gap-3 text-[11px] text-slate-400">
                    <span className="flex items-center gap-1">
                      <CalendarDays className="h-3.5 w-3.5" />
                      {formatDueDate(milestone.due_date)?.text ?? "Tarih yok"}
                    </span>
                    <span className="flex items-center gap-1">
                      <ListTodo className="h-3.5 w-3.5" />
                      {milestone.task_count} görev
                    </span>
                  </div>
                </button>

                {canWrite ? (
                  <div className="mt-3 flex items-center justify-end gap-1 border-t border-slate-100 pt-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={
                        milestone.completed_at ? (
                          <RotateCcw className="h-3.5 w-3.5" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        )
                      }
                      onClick={() => toggleComplete.mutate(milestone)}
                    >
                      {milestone.completed_at ? "Yeniden aç" : "Tamamla"}
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Düzenle"
                      title="Düzenle"
                      onClick={() => openEditor(milestone)}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Sil"
                      title="Sil"
                      onClick={() => setConfirmDelete(milestone)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      )}

      <Drawer
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected?.title ?? "Milestone"}
        subtitle={
          selected ? (
            <span>
              {selected.done_count}/{selected.task_count} görev ·{" "}
              {selected.due_date
                ? `teslim ${formatDueDate(selected.due_date)?.text ?? ""}`
                : "teslim tarihi yok"}
            </span>
          ) : undefined
        }
      >
        {selected ? (
          <div className="space-y-6">
            {selected.description ? (
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-600">
                {selected.description}
              </p>
            ) : null}

            <section>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Burndown
              </h3>
              <BurndownChart milestone={selected} tasks={milestoneTasks} />
            </section>

            <section>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Görevler
              </h3>
              {tasksLoading ? (
                <div className="space-y-2">
                  {[0, 1, 2].map((index) => (
                    <Skeleton key={index} className="h-10" />
                  ))}
                </div>
              ) : milestoneTasks.length === 0 ? (
                <p className="rounded-lg bg-slate-50 px-3 py-4 text-center text-[11px] text-slate-400">
                  Bu milestone'a henüz görev bağlanmadı. Görev düzenlerken "Milestone" alanından
                  ekleyebilirsiniz.
                </p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {milestoneTasks.map((task) => (
                    <li key={task.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setSelected(null);
                          onOpenTask(task);
                        }}
                        className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-2 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-slate-50"
                      >
                        <span className="min-w-0 flex-1 truncate text-[13px] text-slate-800">
                          {task.title}
                        </span>
                        <StatusBadge status={task.status} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <p className="text-[11px] text-slate-400">
              Oluşturulma: {formatDateTime(selected.created_at)}
            </p>
          </div>
        ) : null}
      </Drawer>

      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, milestone: null })}
        title={editor.milestone ? "Milestone'u düzenle" : "Yeni milestone"}
        description="Teslim tarihli bir sürüm hedefi tanımlayın."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditor({ open: false, milestone: null })}>
              Vazgeç
            </Button>
            <Button loading={save.isPending} disabled={!title.trim()} onClick={() => save.mutate()}>
              Kaydet
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Başlık" htmlFor="milestone-title">
            <Input
              id="milestone-title"
              value={title}
              maxLength={120}
              placeholder="Örn. v1.0 çekirdek"
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>

          <Field label="Açıklama" htmlFor="milestone-description">
            <Textarea
              id="milestone-description"
              value={description}
              rows={3}
              maxLength={2000}
              placeholder="Kapsam ve kabul kriterleri..."
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>

          <Field label="Teslim tarihi" htmlFor="milestone-due" hint="Burndown bu tarihe göre çizilir.">
            <Input
              id="milestone-due"
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </Field>
        </div>
      </Dialog>

      <Dialog
        open={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Milestone'u sil"
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              loading={remove.isPending}
              onClick={() => confirmDelete && remove.mutate(confirmDelete.id)}
            >
              Sil
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          <span className="font-medium text-slate-900">{confirmDelete?.title}</span> milestone'u
          silinecek. Görevler silinmez, yalnızca milestone bağlantısı kaldırılır.
        </p>
      </Dialog>
    </div>
  );
}
