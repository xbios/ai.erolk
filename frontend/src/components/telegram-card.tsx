import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bell, BellOff, Copy, ExternalLink, Send, Unlink } from "lucide-react";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader } from "./ui/card";
import { Spinner } from "./ui/misc";
import { api, ApiError } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { TelegramLinkCode } from "../lib/types";
import { errorMessage, formatDateTime, parseApiDate } from "../lib/utils";

const COMMAND_HINTS: [string, string][] = [
  ["/gorevler", "açık görevlerin"],
  ["/yeni DEVT başlık", "görev oluştur"],
  ["/tamam 12", "görevi tamamla"],
  ["/servisler", "servis durumları"],
];

export function TelegramCard() {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<TelegramLinkCode | null>(null);

  const expiresAt = parseApiDate(pending?.expires_at)?.getTime() ?? 0;
  const waiting = pending !== null && expiresAt > Date.now();

  const {
    data: status,
    isLoading,
    error,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: queryKeys.telegram,
    queryFn: api.telegram.status,
    // Kod üretildikten sonra bot bağlantıyı tamamlayana kadar durumu yokla.
    refetchInterval: waiting ? 3000 : false,
  });

  const wasLinked = useRef<boolean | null>(null);
  useEffect(() => {
    if (!status) return;
    if (wasLinked.current === false && status.linked) {
      toast.success("Telegram hesabı bağlandı");
      setPending(null);
    }
    wasLinked.current = status.linked;
  }, [status]);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: queryKeys.telegram });

  const createCode = useMutation({
    mutationFn: api.telegram.createLinkCode,
    onSuccess: (code) => {
      setPending(code);
      if (code.deep_link) window.open(code.deep_link, "_blank", "noopener,noreferrer");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const toggle = useMutation({
    mutationFn: (enabled: boolean) => api.telegram.update({ notifications_enabled: enabled }),
    onSuccess: (next) => {
      queryClient.setQueryData(queryKeys.telegram, next);
      toast.success(next.notifications_enabled ? "Bildirimler açıldı" : "Bildirimler durduruldu");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const unlink = useMutation({
    mutationFn: api.telegram.unlink,
    onSuccess: () => {
      toast.success("Telegram bağlantısı kaldırıldı");
      setPending(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const copyCommand = async (command: string) => {
    try {
      await navigator.clipboard.writeText(command);
      toast.success("Komut kopyalandı");
    } catch {
      toast.error("Kopyalanamadı; komutu elle seçin");
    }
  };

  return (
    <Card className="lg:col-span-3">
      <CardHeader
        title="Telegram"
        description="Bildirimleri Telegram'dan alın, görevlerinizi bot komutlarıyla yönetin."
      />
      <CardContent className="space-y-4 text-xs">
        {error ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-rose-50 p-3 text-rose-800">
            <p className="leading-relaxed">
              Telegram durumu alınamadı: {errorMessage(error)}.
              {error instanceof ApiError && error.status === 404
                ? " API eski sürümle çalışıyor olabilir; API sürecini yeniden başlatın."
                : ""}
            </p>
            <Button variant="secondary" size="sm" loading={isFetching} onClick={() => refetch()}>
              Tekrar dene
            </Button>
          </div>
        ) : isLoading || !status ? (
          <Spinner />
        ) : !status.configured ? (
          <p className="rounded-lg bg-amber-50 p-3 leading-relaxed text-amber-800">
            Bot yapılandırılmamış. <code className="font-mono">backend/.env</code> dosyasına{" "}
            <code className="font-mono">TELEGRAM_BOT_TOKEN</code> ekleyip API'yi yeniden başlatın.
          </p>
        ) : status.linked ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-emerald-50 p-3">
              <div>
                <p className="font-medium text-emerald-800">
                  Bağlı{status.telegram_username ? `: @${status.telegram_username}` : ""}
                </p>
                <p className="mt-0.5 text-emerald-700/80">{formatDateTime(status.linked_at)}</p>
              </div>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  loading={toggle.isPending}
                  onClick={() => toggle.mutate(!status.notifications_enabled)}
                  icon={
                    status.notifications_enabled ? (
                      <BellOff className="h-3.5 w-3.5" />
                    ) : (
                      <Bell className="h-3.5 w-3.5" />
                    )
                  }
                >
                  {status.notifications_enabled ? "Bildirimleri durdur" : "Bildirimleri aç"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  loading={unlink.isPending}
                  onClick={() => unlink.mutate()}
                  icon={<Unlink className="h-3.5 w-3.5" />}
                >
                  Bağlantıyı kaldır
                </Button>
              </div>
            </div>
            <CommandHints botUsername={status.bot_username} />
          </>
        ) : waiting && pending ? (
          <div className="space-y-3 rounded-lg border border-indigo-100 bg-indigo-50/60 p-3">
            <div className="flex items-center gap-2 font-medium text-indigo-900">
              <Spinner className="h-3.5 w-3.5" />
              Telegram'da bağlantı bekleniyor…
            </div>
            {pending.deep_link ? (
              <a
                href={pending.deep_link}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 font-medium text-indigo-600 hover:text-indigo-700"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Telegram'da aç ve <b>Başlat</b>'a bas
              </a>
            ) : null}
            <div>
              <p className="text-slate-600">
                {pending.deep_link ? "Açılmazsa bota şu komutu gönderin:" : "Bota şu komutu gönderin:"}
              </p>
              <div className="mt-1 flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-md bg-white px-2 py-1.5 font-mono text-slate-800 ring-1 ring-slate-200">
                  {pending.start_command}
                </code>
                <Button
                  variant="secondary"
                  size="icon-sm"
                  aria-label="Komutu kopyala"
                  onClick={() => copyCommand(pending.start_command)}
                  icon={<Copy className="h-3.5 w-3.5" />}
                />
              </div>
            </div>
            <p className="text-[11px] text-slate-500">
              Kod tek kullanımlıktır; {formatDateTime(pending.expires_at)} tarihine kadar geçerli.
            </p>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-md leading-relaxed text-slate-600">
              Hesabınızı bağladığınızda atama, bahsetme, yorum ve servis arıza/iyileşme
              bildirimleri Telegram'a da gönderilir.
            </p>
            <Button
              size="sm"
              loading={createCode.isPending}
              onClick={() => createCode.mutate()}
              icon={<Send className="h-3.5 w-3.5" />}
            >
              Telegram'ı bağla
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function CommandHints({ botUsername }: { botUsername: string | null }) {
  return (
    <div>
      <p className="text-slate-500">
        {botUsername ? (
          <>
            <a
              href={`https://t.me/${botUsername}`}
              target="_blank"
              rel="noreferrer"
              className="font-medium text-indigo-600 hover:text-indigo-700"
            >
              @{botUsername}
            </a>{" "}
            ile kullanabileceğiniz komutlardan bazıları (tümü için <code>/yardim</code>):
          </>
        ) : (
          <>
            Bot komutlarından bazıları (tümü için <code>/yardim</code>):
          </>
        )}
      </p>
      <ul className="mt-2 grid gap-1 sm:grid-cols-2">
        {COMMAND_HINTS.map(([command, label]) => (
          <li key={command} className="flex items-baseline gap-2">
            <code className="font-mono text-slate-800">{command}</code>
            <span className="text-slate-500">{label}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
