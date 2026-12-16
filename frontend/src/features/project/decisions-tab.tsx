import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Archive,
  ArrowRight,
  Check,
  CornerDownRight,
  Pencil,
  Plus,
  RotateCcw,
  Scale,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Dialog, Drawer } from "../../components/ui/dialog";
import { Field, Input, Select, Textarea } from "../../components/ui/form";
import { Badge, EmptyState, Skeleton } from "../../components/ui/misc";
import { Markdown } from "../../lib/markdown";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { queryKeys } from "../../lib/query";
import type { Decision, DecisionBrief, DecisionStatus } from "../../lib/types";
import {
  DECISION_STATUS_META,
  cn,
  decisionCode,
  errorMessage,
  formatDate,
  formatRelative,
} from "../../lib/utils";

type Filter = "all" | DecisionStatus;

const FILTERS: Filter[] = ["all", "proposed", "accepted", "rejected", "deprecated", "superseded"];
const CREATE_STATUSES: DecisionStatus[] = ["proposed", "accepted"];
const EDIT_STATUSES: DecisionStatus[] = ["proposed", "accepted", "rejected", "deprecated"];

const SECTIONS = [
  {
    key: "context",
    label: "Bağlam",
    placeholder: "Bu kararı gerektiren sorun veya ihtiyaç ne? Kısıtlar ve varsayımlar neler?",
  },
  {
    key: "decision",
    label: "Karar",
    placeholder: "Ne yapacağız? Etken cümleyle yazın: \"X kullanacağız, çünkü…\"",
  },
  {
    key: "consequences",
    label: "Sonuçlar",
    placeholder: "- Olumlu sonuçlar\n- Ödünleşimler ve riskler\n- Gerekecek takip işleri",
  },
] as const;

type SectionKey = (typeof SECTIONS)[number]["key"];

interface EditorState {
  open: boolean;
  decision: Decision | null;
  supersedes: Decision | null;
}

const CLOSED_EDITOR: EditorState = { open: false, decision: null, supersedes: null };

function DecisionLink({ brief, onOpen }: { brief: DecisionBrief; onOpen: (id: number) => void }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(brief.id)}
      className="font-medium text-indigo-700 underline-offset-2 hover:underline"
    >
      {decisionCode(brief.number)} · {brief.title}
    </button>
  );
}

export function DecisionsTab({
  projectId,
  canWrite,
  canManage,
}: {
  projectId: number;
  canWrite: boolean;
  canManage: boolean;
}) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [editor, setEditor] = useState<EditorState>(CLOSED_EDITOR);
  const [confirmDelete, setConfirmDelete] = useState<Decision | null>(null);
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState<DecisionStatus>("proposed");
  const [sections, setSections] = useState<Record<SectionKey, string>>({
    context: "",
    decision: "",
    consequences: "",
  });
  const [showPreview, setShowPreview] = useState(false);

  const { data: decisions = [], isLoading } = useQuery({
    queryKey: queryKeys.decisions(projectId),
    queryFn: () => api.decisions.list(projectId),
  });

  const selected = decisions.find((item) => item.id === selectedId) ?? null;
  const visible = filter === "all" ? decisions : decisions.filter((item) => item.status === filter);
  const counts = decisions.reduce<Record<string, number>>((acc, item) => {
    acc[item.status] = (acc[item.status] ?? 0) + 1;
    return acc;
  }, {});

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.decisions(projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.activity(projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
  }

  function canDelete(decision: Decision): boolean {
    return canWrite && (canManage || decision.author?.id === user?.id);
  }

  function openEditor(decision: Decision | null, supersedes: Decision | null = null) {
    setEditor({ open: true, decision, supersedes });
    setTitle(decision?.title ?? "");
    setStatus(supersedes ? "accepted" : (decision?.status ?? "proposed"));
    setSections({
      context: decision?.context ?? "",
      decision: decision?.decision ?? "",
      consequences: decision?.consequences ?? "",
    });
    setShowPreview(false);
  }

  const save = useMutation({
    mutationFn: () => {
      const fields = {
        title: title.trim(),
        context: sections.context.trim(),
        decision: sections.decision.trim(),
        consequences: sections.consequences.trim(),
      };
      if (editor.decision) {
        // "Yerine yenisi geçti" durumu yalnızca bağlantıyla değişir; formdan gönderilmez.
        const keepStatus = editor.decision.status === "superseded";
        return api.decisions.update(
          projectId,
          editor.decision.id,
          keepStatus ? fields : { ...fields, status },
        );
      }
      return api.decisions.create(projectId, {
        ...fields,
        status,
        supersedes_id: editor.supersedes?.id ?? null,
      });
    },
    onSuccess: (saved) => {
      toast.success(
        editor.decision ? "Karar güncellendi" : `${decisionCode(saved.number)} kaydedildi`,
      );
      setEditor(CLOSED_EDITOR);
      setSelectedId(saved.id);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const changeStatus = useMutation({
    mutationFn: ({ id, next }: { id: number; next: DecisionStatus }) =>
      api.decisions.update(projectId, id, { status: next }),
    onSuccess: (saved) => {
      toast.success(
        `${decisionCode(saved.number)} · ${DECISION_STATUS_META[saved.status].label.toLowerCase()}`,
      );
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (decisionId: number) => api.decisions.remove(projectId, decisionId),
    onSuccess: () => {
      toast.success("Karar silindi");
      setConfirmDelete(null);
      setSelectedId(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  function statusActions(decision: Decision) {
    const run = (next: DecisionStatus) => changeStatus.mutate({ id: decision.id, next });
    const busy = changeStatus.isPending;
    switch (decision.status) {
      case "proposed":
        return (
          <>
            <Button
              size="sm"
              variant="secondary"
              icon={<X className="h-3.5 w-3.5" />}
              disabled={busy}
              onClick={() => run("rejected")}
            >
              Reddet
            </Button>
            <Button
              size="sm"
              icon={<Check className="h-3.5 w-3.5" />}
              loading={busy}
              onClick={() => run("accepted")}
            >
              Kabul et
            </Button>
          </>
        );
      case "accepted":
        return (
          <>
            <Button
              size="sm"
              variant="secondary"
              icon={<Archive className="h-3.5 w-3.5" />}
              disabled={busy}
              onClick={() => run("deprecated")}
            >
              Kullanımdan kaldır
            </Button>
            <Button
              size="sm"
              icon={<CornerDownRight className="h-3.5 w-3.5" />}
              onClick={() => openEditor(null, decision)}
            >
              Yerine yeni karar
            </Button>
          </>
        );
      case "rejected":
      case "deprecated":
        return (
          <Button
            size="sm"
            variant="secondary"
            icon={<RotateCcw className="h-3.5 w-3.5" />}
            loading={busy}
            onClick={() => run("proposed")}
          >
            Yeniden öner
          </Button>
        );
      default:
        return null;
    }
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          {decisions.length > 0
            ? `${decisions.length} mimari karar kaydı (ADR) · en yeniden eskiye`
            : "Mimari kararları bağlamı ve sonuçlarıyla kayıt altına alın"}
        </p>
        {canWrite ? (
          <Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => openEditor(null)}>
            Yeni karar
          </Button>
        ) : null}
      </div>

      {decisions.length > 0 ? (
        <div className="mb-3 flex flex-wrap gap-1.5">
          {FILTERS.map((item) => {
            const count = item === "all" ? decisions.length : (counts[item] ?? 0);
            if (item !== "all" && count === 0) return null;
            return (
              <button
                key={item}
                type="button"
                onClick={() => setFilter(item)}
                className={cn(
                  "rounded-full px-2.5 py-1 text-[11px] font-medium ring-1 ring-inset transition-colors",
                  filter === item
                    ? "bg-indigo-50 text-indigo-700 ring-indigo-200"
                    : "bg-white text-slate-500 ring-slate-200 hover:text-slate-700",
                )}
              >
                {item === "all" ? "Tümü" : DECISION_STATUS_META[item].label}{" "}
                <span className="text-slate-400">{count}</span>
              </button>
            );
          })}
        </div>
      ) : null}

      {isLoading ? (
        <div className="space-y-2">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-16" />
          ))}
        </div>
      ) : decisions.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Scale className="h-5 w-5" />}
            title="Henüz karar kaydı yok"
            description="Veritabanı seçimi, kimlik doğrulama yöntemi gibi geri dönmesi pahalı kararları neden alındıklarıyla birlikte yazın; ekip aynı tartışmayı tekrar yapmasın."
            action={
              canWrite ? (
                <Button onClick={() => openEditor(null)} icon={<Plus className="h-4 w-4" />}>
                  İlk kararı kaydet
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : visible.length === 0 ? (
        <Card className="p-6 text-center text-xs text-slate-500">
          Bu durumda karar yok.
        </Card>
      ) : (
        <Card className="divide-y divide-slate-100">
          {visible.map((decision) => {
            const meta = DECISION_STATUS_META[decision.status];
            const inactive = decision.status === "superseded" || decision.status === "deprecated";
            return (
              <button
                key={decision.id}
                type="button"
                onClick={() => setSelectedId(decision.id)}
                className="flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50/70"
              >
                <span
                  className={cn(
                    "mt-0.5 shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-600",
                    inactive && "opacity-60",
                  )}
                >
                  {decisionCode(decision.number)}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={cn(
                        "text-sm font-medium text-slate-900",
                        inactive && "text-slate-500 line-through decoration-slate-300",
                      )}
                    >
                      {decision.title}
                    </span>
                    <Badge className={meta.badge}>{meta.label}</Badge>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
                    <span>{decision.author?.full_name ?? "Bilinmeyen"}</span>
                    <span>
                      {decision.decided_at
                        ? `karar: ${formatDate(decision.decided_at)}`
                        : `önerildi: ${formatRelative(decision.created_at)}`}
                    </span>
                    {decision.superseded_by ? (
                      <span className="flex items-center gap-1 text-slate-500">
                        <ArrowRight className="h-3 w-3" />
                        {decisionCode(decision.superseded_by.number)}
                      </span>
                    ) : null}
                  </div>
                </div>
              </button>
            );
          })}
        </Card>
      )}

      <Drawer
        open={selected !== null}
        onClose={() => setSelectedId(null)}
        title={selected ? `${decisionCode(selected.number)} · ${selected.title}` : "Karar"}
        subtitle={
          selected ? (
            <span className="flex flex-wrap items-center gap-1.5">
              <Badge className={DECISION_STATUS_META[selected.status].badge}>
                {DECISION_STATUS_META[selected.status].label}
              </Badge>
              <span>
                {selected.author?.full_name ?? "Bilinmeyen"}
                {selected.decided_at ? ` · karar tarihi ${formatDate(selected.decided_at)}` : ""}
              </span>
            </span>
          ) : undefined
        }
        footer={
          selected && canWrite ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="sm"
                  icon={<Pencil className="h-3.5 w-3.5" />}
                  onClick={() => openEditor(selected)}
                >
                  Düzenle
                </Button>
                {canDelete(selected) ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={<Trash2 className="h-3.5 w-3.5" />}
                    onClick={() => setConfirmDelete(selected)}
                  >
                    Sil
                  </Button>
                ) : null}
              </div>
              <div className="flex items-center gap-1.5">{statusActions(selected)}</div>
            </div>
          ) : null
        }
      >
        {selected ? (
          <div className="space-y-5">
            {selected.superseded_by ? (
              <div className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-inset ring-amber-200">
                Bu kararın yerine{" "}
                <DecisionLink brief={selected.superseded_by} onOpen={setSelectedId} /> geçti.
              </div>
            ) : null}
            {selected.supersedes.length > 0 ? (
              <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 ring-1 ring-inset ring-slate-200">
                Yerine geçtiği karar{selected.supersedes.length > 1 ? "lar" : ""}:{" "}
                {selected.supersedes.map((brief, index) => (
                  <span key={brief.id}>
                    {index > 0 ? ", " : null}
                    <DecisionLink brief={brief} onOpen={setSelectedId} />
                  </span>
                ))}
              </div>
            ) : null}
            {SECTIONS.map((section) => (
              <section key={section.key}>
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {section.label}
                </h3>
                {selected[section.key] ? (
                  <Markdown content={selected[section.key]} />
                ) : (
                  <p className="text-xs italic text-slate-400">Belirtilmedi.</p>
                )}
              </section>
            ))}
          </div>
        ) : null}
      </Drawer>

      <Dialog
        open={editor.open}
        onClose={() => setEditor(CLOSED_EDITOR)}
        title={
          editor.decision
            ? `${decisionCode(editor.decision.number)} kararını düzenle`
            : editor.supersedes
              ? `${decisionCode(editor.supersedes.number)} yerine yeni karar`
              : "Yeni karar"
        }
        description="Bağlam, karar ve sonuçlar Markdown destekler."
        size="xl"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditor(CLOSED_EDITOR)}>
              Vazgeç
            </Button>
            <Button
              loading={save.isPending}
              disabled={title.trim().length < 3}
              onClick={() => save.mutate()}
            >
              Kaydet
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {editor.supersedes ? (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-inset ring-amber-200">
              Kaydedildiğinde{" "}
              <span className="font-medium">
                {decisionCode(editor.supersedes.number)} · {editor.supersedes.title}
              </span>{" "}
              "yerine yenisi geçti" olarak işaretlenir. Yeni karar kabul edilmiş olarak kaydedilir.
            </p>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-[1fr_200px]">
            <Field label="Başlık" htmlFor="decision-title">
              <Input
                id="decision-title"
                value={title}
                maxLength={160}
                placeholder="Örn. Kimlik doğrulama için httpOnly cookie"
                onChange={(event) => setTitle(event.target.value)}
              />
            </Field>
            <Field label="Durum" htmlFor="decision-status">
              {editor.decision?.status === "superseded" ? (
                <p className="py-2 text-xs text-slate-500">
                  {DECISION_STATUS_META.superseded.label}
                </p>
              ) : (
                <Select
                  id="decision-status"
                  value={status}
                  disabled={editor.supersedes !== null}
                  onChange={(event) => setStatus(event.target.value as DecisionStatus)}
                >
                  {(editor.decision ? EDIT_STATUSES : CREATE_STATUSES).map((item) => (
                    <option key={item} value={item}>
                      {DECISION_STATUS_META[item].label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>

          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 text-xs font-medium">
            {[false, true].map((preview) => (
              <button
                key={String(preview)}
                type="button"
                onClick={() => setShowPreview(preview)}
                className={cn(
                  "flex-1 rounded-md px-2 py-1.5 transition-colors",
                  showPreview === preview
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-500 hover:text-slate-700",
                )}
              >
                {preview ? "Önizleme" : "Yaz"}
              </button>
            ))}
          </div>

          {SECTIONS.map((section) =>
            showPreview ? (
              <section key={section.key}>
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {section.label}
                </h3>
                <div className="rounded-lg border border-slate-200 bg-slate-50/40 p-3">
                  {sections[section.key].trim() ? (
                    <Markdown content={sections[section.key]} />
                  ) : (
                    <p className="text-xs italic text-slate-400">Belirtilmedi.</p>
                  )}
                </div>
              </section>
            ) : (
              <Field key={section.key} label={section.label} htmlFor={`decision-${section.key}`}>
                <Textarea
                  id={`decision-${section.key}`}
                  value={sections[section.key]}
                  rows={section.key === "decision" ? 4 : 5}
                  maxLength={10000}
                  placeholder={section.placeholder}
                  className="font-mono text-[12px] leading-relaxed"
                  onChange={(event) =>
                    setSections((current) => ({ ...current, [section.key]: event.target.value }))
                  }
                />
              </Field>
            ),
          )}
        </div>
      </Dialog>

      <Dialog
        open={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Kararı sil"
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
          <span className="font-medium text-slate-900">
            {confirmDelete ? decisionCode(confirmDelete.number) : ""} · {confirmDelete?.title}
          </span>{" "}
          kalıcı olarak silinecek. Kabul edilmiş kararlar için silmek yerine "Kullanımdan kaldır"
          tercih edin; numarası tekrar kullanılmaz.
        </p>
      </Dialog>
    </div>
  );
}
