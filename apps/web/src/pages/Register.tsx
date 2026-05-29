import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { useRegister } from "@/api/queries";
import { unwrapError } from "@/api/client";
import { useAuthStore } from "@/store/auth";
import { ErrorState } from "@/components/ErrorState";

interface FormValues {
  email: string;
  password: string;
  display_name: string;
}

export default function Register(): JSX.Element {
  const isAuth = useAuthStore((s) => Boolean(s.access_token));
  const navigate = useNavigate();
  const register = useRegister();
  const [serverError, setServerError] = useState<string | null>(null);
  const { register: f, handleSubmit, formState } = useForm<FormValues>();

  if (isAuth) return <Navigate to="/" replace />;

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      await register.mutateAsync(values);
      navigate("/");
    } catch (err) {
      setServerError(await unwrapError(err));
    }
  });

  return (
    <div className="mx-auto mt-24 max-w-sm">
      <h1 className="mb-6 text-2xl font-semibold">Регистрация</h1>
      <form onSubmit={onSubmit} className="card space-y-4" noValidate>
        <div>
          <label className="label" htmlFor="display_name">Имя</label>
          <input
            id="display_name"
            className="input"
            {...f("display_name", { required: true, minLength: 1, maxLength: 120 })}
          />
        </div>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            className="input"
            {...f("email", { required: true })}
          />
        </div>
        <div>
          <label className="label" htmlFor="password">Пароль (≥ 8 символов)</label>
          <input
            id="password"
            type="password"
            autoComplete="new-password"
            className="input"
            {...f("password", { required: true, minLength: 8 })}
          />
        </div>
        {serverError && <ErrorState message={serverError} />}
        <button type="submit" className="btn-primary w-full" disabled={formState.isSubmitting}>
          Создать аккаунт
        </button>
        <p className="text-center text-xs text-muted">
          Уже есть аккаунт?{" "}
          <Link to="/login" className="text-accent hover:underline">
            Войти
          </Link>
        </p>
      </form>
    </div>
  );
}
