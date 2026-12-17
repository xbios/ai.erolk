import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { FileText, Pencil, Plus, Siren, Trash2 } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Dialog, Drawer } from "../../components/ui/dialog";
import { Field, Input, Textarea } from "../../components/ui/form";
import { Avatar, EmptyState, Skeleton } from "../../components/ui/misc";
import { Markdown } from "../../lib/markdown";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { queryKeys } from "../../lib/query";
import type { ProjectNote } from "../../lib/types";
import { cn, errorMessage, formatRelative, taskCode } from "../../lib/utils";

function plainPreview(body: string): string {
  return body
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[#>*_`[\]()~-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function NotesTab({
  projectId,
  projectKey,
  canWrite,
  canManage,
  openNoteId = null,
  onNoteOpened,
  onOpenTask,
}: {
  projectId: number;
  projectKey: string;
  canWrite: boolean;
  canManage: boolean;
  /** Dışarıdan açılması istenen not (ör. postmortem oluşturulunca). */
  openNoteId?: number | null;
  onNoteOpened?: () => void;
  onOpenTask?: (taskId: number) => void;
}) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const [selected, setSelected] = useState<ProjectNote | null>(null);
  const [editor, setEditor] = useState<{ open: boolean; note: ProjectNote | null }>({
    open: false,
    note: null,
  });
  const [confirmDelete, setConfirmDelete] = useState<ProjectNote | null>(null);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [showPreview, setShowPreview] = useState(false);

  const { data: notes = [], isLoading } = useQuery({
    queryKey: queryKeys.notes(projectId),
    queryFn: () => api.notes.list(projectId),
  });

  useEffect(() => {
    if (openNoteId === null) return;
    const note = notes.find((item) => item.id === openNoteId);
    if (note) {
      setSelected(note);
      onNoteOpened?.();
    }
  }, [openNoteId, notes, onNoteOpened]);

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.notes(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  function canEdit(note: ProjectNote): boolean {
    return canWrite && (canManage || note.author?.id === user?.id);
  }

  function openEditor(note: ProjectNote | null) {
    setEditor({ open: true, note });
    setTitle(note?.title ?? "");
    setBody(note?.body ?? "");
    setShowPreview(false);
  }

  const save = useMutation({
    mutationFn: () => {
      const input = { title: title.trim(), body };
      return editor.note
        ? api.notes.update(projectId, editor.note.id, input)
        : api.notes.create(projectId, input);
    },
    onSuccess: (saved) => {
      toast.success(editor.note ? "Not güncellendi" : "Not eklendi");
      setEditor({ open: false, note: null });
      setSelected(saved);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (noteId: number) => api.notes.remove(projectId, noteId),
    onSuccess: () => {
      toast.success("Not silindi");
      setConfirmDelete(null);
      setSelected(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          {notes.length > 0
            ? `${notes.length} not · kurulum, mimari ve kararlar`
            : "Proje hafızası: kurulum, mimari ve kararlar"}
        </p>
        {canWrite ? (
          <Button
            size="sm"
            icon={<Plus className="h-3.5 w-3.5" />}
            onClick={() => openEditor(null)}
          >
            Yeni not
          </Button>
        ) : null}
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {[0, 1].map((index) => (
            <Skeleton key={index} className="h-32" />
          ))}
        </div>
      ) : notes.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="Henüz not yok"
            description="Geliştirme kurulumunu, mimari kararları ve bilinen ödünleşimleri buraya yazın; ekip aynı yere baksın."
            action={
              canWrite ? (
                <Button
                  onClick={() => openEditor(null)}
                  icon={<Plus className="h-4 w-4" />}
                >
                  İlk notu oluştur
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {notes.map((note) => (
            <Card key={note.id} className="group transition-shadow hover:shadow-md">
              <button
                type="button"
                onClick={() => setSelected(note)}
                className="block w-full p-4 text-left"
              >
                <div className="flex items-start gap-2.5">
                  <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-indigo-50 text-indigo-600">
                    <FileText className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-900">{note.title}</p>
                    <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-500">
                      {plainPreview(note.body) || "İçerik eklenmemiş."}
                    </p>
                    <div className="mt-2.5 flex items-center gap-1.5 text-[11px] text-slate-400">
                      <Avatar name={note.author?.full_name ?? "?"} size="xs" />
                      <span className="truncate">{note.author?.full_name ?? "Bilinmeyen"}</span>
                      <span>·</span>
                      <span className="shrink-0">{formatRelative(note.updated_at)}</span>
                    </div>
                  </div>
                </div>
              </button>
            </Card>
          ))}
        </div>
      )}

      <Drawer
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected?.title ?? "Not"}
        subtitle={
          selected ? (
            <span>
              {selected.author?.full_name ?? "Bilinmeyen"} · güncellendi{" "}
              {formatRelative(selected.updated_at)}
            </span>
          ) : undefined
        }
        footer={
          selected && canEdit(selected) ? (
            <div className="flex items-center justify-between">
              <Button
                variant="ghost"
                size="sm"
                icon={<Trash2 className="h-3.5 w-3.5" />}
                onClick={() => setConfirmDelete(selected)}
              >
                Sil
              </Button>
              <Button
                variant="secondary"
                size="sm"
                icon={<Pencil className="h-3.5 w-3.5" />}
                onClick={() => openEditor(selected)}
              >
                Düzenle
              </Button>
            </div>
          ) : null
        }
      >
        {selected?.incident_task ? (
          <button
            type="button"
            disabled={!onOpenTask}
            onClick={() => {
              const taskId = selected.incident_task?.id;
              if (taskId === undefined) return;
              setSelected(null);
              onOpenTask?.(taskId);
            }}
            className="mb-4 flex w-full items-center gap-2 rounded-lg bg-rose-50 px-3 py-2 text-left text-xs text-rose-700 ring-1 ring-inset ring-rose-200 transition-colors hover:bg-rose-100"
          >
            <Siren className="h-3.5 w-3.5 shrink-0" />
            <span className="font-medium">Postmortem ·</span>
            <span className="font-mono">
              {taskCode(projectKey, selected.incident_task.number)}
            </span>
            <span className="truncate">{selected.incident_task.title}</span>
          </button>
        ) : null}
        <Markdown content={selected?.body ?? ""} />
      </Drawer>

      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, note: null })}
        title={editor.note ? "Notu düzenle" : "Yeni not"}
        description="Markdown desteklenir: başlık, liste, kod bloğu, kalın ve bağlantı."
        size="xl"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditor({ open: false, note: null })}>
              Vazgeç
            </Button>
            <Button loading={save.isPending} disabled={!title.trim()} onClick={() => save.mutate()}>
              Kaydet
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Field label="Başlık" htmlFor="note-title">
            <Input
              id="note-title"
              value={title}
              maxLength={120}
              placeholder="Örn. Geliştirme kurulumu"
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>

          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setShowPreview(false)}
              className={cn(
                "flex-1 rounded-md px-2 py-1.5 transition-colors",
                showPreview ? "text-slate-500 hover:text-slate-700" : "bg-white text-slate-900 shadow-sm",
              )}
            >
              Yaz
            </button>
            <button
              type="button"
              onClick={() => setShowPreview(true)}
              className={cn(
                "flex-1 rounded-md px-2 py-1.5 transition-colors",
                showPreview ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700",
              )}
            >
              Önizleme
            </button>
          </div>

          {showPreview ? (
            <div className="min-h-[280px] rounded-lg border border-slate-200 bg-slate-50/40 p-4">
              <Markdown content={body} />
            </div>
          ) : (
            <Field label="İçerik" htmlFor="note-body">
              <Textarea
                id="note-body"
                value={body}
                rows={14}
                maxLength={20000}
                placeholder={"# Başlık\n\n- İlk adım\n- İkinci adım\n\n```powershell\nnpm run dev\n```"}
                className="font-mono text-[12px] leading-relaxed"
                onChange={(event) => setBody(event.target.value)}
              />
            </Field>
          )}
        </div>
      </Dialog>

      <Dialog
        open={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Notu sil"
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
              Kalıcı olarak sil
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          <span className="font-medium text-slate-900">{confirmDelete?.title}</span> notu kalıcı
          olarak silinecek.
        </p>
      </Dialog>
    </div>
  );
}
