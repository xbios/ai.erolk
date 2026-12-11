import { useEffect } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Dialog } from "./ui/dialog";
import { Button } from "./ui/button";
import { Field, Input, Select } from "./ui/form";
import { api } from "../lib/api";
import type { Service } from "../lib/types";
import { errorMessage } from "../lib/utils";

const schema = z.object({
  name: z.string().min(2, "En az 2 karakter").max(120),
  url: z
    .string()
    .min(4, "Adres gerekli")
    .refine((value) => /^https?:\/\//i.test(value), "http:// veya https:// ile başlamalı"),
  method: z.string(),
  expected_status: z.coerce.number().min(100, "100-599 arası").max(599, "100-599 arası"),
  interval_seconds: z.coerce.number().min(30, "En az 30 saniye").max(86400),
});

type ServiceValues = z.infer<typeof schema>;

export function ServiceDialog({
  open,
  onClose,
  projectId,
  service = null,
}: {
  open: boolean;
  onClose: () => void;
  projectId: number;
  service?: Service | null;
}) {
  const queryClient = useQueryClient();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ServiceValues>({
    resolver: zodResolver(schema),
    defaultValues: service
      ? {
          name: service.name,
          url: service.url,
          method: service.method,
          expected_status: service.expected_status,
          interval_seconds: service.interval_seconds,
        }
      : {
          name: "",
          url: "https://",
          method: "GET",
          expected_status: 200,
          interval_seconds: 300,
        },
  });

  useEffect(() => {
    if (!open) return;
    reset(
      service
        ? {
            name: service.name,
            url: service.url,
            method: service.method,
            expected_status: service.expected_status,
            interval_seconds: service.interval_seconds,
          }
        : {
            name: "",
            url: "https://",
            method: "GET",
            expected_status: 200,
            interval_seconds: 300,
          },
    );
  }, [
    open,
    reset,
    service?.id,
    service?.name,
    service?.url,
    service?.method,
    service?.expected_status,
    service?.interval_seconds,
  ]);

  const mutation = useMutation({
    mutationFn: (values: ServiceValues) => {
      const input = {
        name: values.name,
        url: values.url,
        method: values.method,
        expected_status: values.expected_status,
        interval_seconds: values.interval_seconds,
      };
      return service
        ? api.services.update(service.id, input)
        : api.services.create(projectId, input);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["services"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(service ? "Servis güncellendi" : "Servis izlemeye alındı");
      reset();
      onClose();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={service ? "Servisi düzenle" : "Servis ekle"}
      description="Uç nokta, aralık ve beklenen durum kodunu tanımlayın."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button
            loading={mutation.isPending}
            onClick={handleSubmit((values) => mutation.mutate(values))}
          >
            {service ? "Değişiklikleri kaydet" : "İzlemeye al"}
          </Button>
        </>
      }
    >
      <form className="space-y-4" onSubmit={handleSubmit((values) => mutation.mutate(values))}>
        <Field label="Servis adı" htmlFor="service-name" error={errors.name?.message}>
          <Input id="service-name" placeholder="Genel API" {...register("name")} />
        </Field>

        <Field label="Adres" htmlFor="service-url" error={errors.url?.message}>
          <Input id="service-url" placeholder="https://api.ornek.com/health" {...register("url")} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Metot" htmlFor="service-method">
            <Select id="service-method" {...register("method")}>
              <option value="GET">GET</option>
              <option value="HEAD">HEAD</option>
              <option value="POST">POST</option>
            </Select>
          </Field>

          <Field
            label="Beklenen durum kodu"
            htmlFor="service-expected"
            error={errors.expected_status?.message}
          >
            <Input id="service-expected" type="number" min={100} max={599} {...register("expected_status")} />
          </Field>

          <Field
            label="Kontrol aralığı"
            htmlFor="service-interval"
            error={errors.interval_seconds?.message}
            className="sm:col-span-2"
          >
            <Select id="service-interval" {...register("interval_seconds")}>
              <option value={60}>Her 1 dakika</option>
              <option value={300}>Her 5 dakika</option>
              <option value={900}>Her 15 dakika</option>
              <option value={3600}>Her 1 saat</option>
            </Select>
          </Field>
        </div>
      </form>
    </Dialog>
  );
}
