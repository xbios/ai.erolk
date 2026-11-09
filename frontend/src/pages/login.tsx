import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { ArrowRight } from "lucide-react";
import { useAuth } from "../lib/auth";
import { errorMessage } from "../lib/utils";
import { Button } from "../components/ui/button";
import { Field, Input } from "../components/ui/form";
import { AuthLayout } from "./auth-layout";

const schema = z.object({
  email: z.string().min(1, "E-posta gerekli").email("Geçerli bir e-posta adresi girin"),
  password: z.string().min(1, "Parola gerekli"),
});

type LoginValues = z.infer<typeof schema>;

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [submitting, setSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<LoginValues>({ resolver: zodResolver(schema) });

  if (user) return <Navigate to="/dashboard" replace />;

  const redirectTo = (location.state as { from?: string } | null)?.from ?? "/dashboard";

  async function onSubmit(values: LoginValues) {
    setSubmitting(true);
    try {
      await login(values.email, values.password);
      toast.success("Hoş geldiniz!");
      navigate(redirectTo, { replace: true });
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Tekrar hoş geldiniz"
      subtitle="Devam etmek için hesabınıza giriş yapın."
      footer={
        <>
          Hesabınız yok mu?{" "}
          <Link to="/register" className="font-medium text-indigo-600 hover:text-indigo-700">
            Ücretsiz oluşturun
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <Field label="E-posta" htmlFor="email" error={errors.email?.message}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="ornek@sirket.com"
            {...register("email")}
          />
        </Field>

        <Field label="Parola" htmlFor="password" error={errors.password?.message}>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            placeholder="••••••••"
            {...register("password")}
          />
        </Field>

        <Button type="submit" className="w-full" loading={submitting} icon={<ArrowRight className="h-4 w-4" />}>
          Giriş yap
        </Button>
      </form>

      <div className="mt-5 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-3">
        <p className="text-[11px] font-medium text-slate-500">Demo hesabı</p>
        <p className="mt-0.5 font-mono text-[11px] text-slate-600">demo@devtrack.dev / demo1234</p>
        <button
          type="button"
          onClick={() => {
            setValue("email", "demo@devtrack.dev");
            setValue("password", "demo1234");
          }}
          className="mt-2 text-[11px] font-medium text-indigo-600 hover:text-indigo-700"
        >
          Bilgileri doldur
        </button>
      </div>
    </AuthLayout>
  );
}
