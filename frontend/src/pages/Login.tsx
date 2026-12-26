import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button, Card, ErrorNotice, Field, Input } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { ApiError } from "../api/client";

/** Only same-site paths: a "next" pointing elsewhere would be an open redirect. */
export const safeNext = (next: string | null) => (next && next.startsWith("/") && !next.startsWith("//") ? next : "/");

export default function Login() {
  const { t } = useTranslation();
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={next} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email.trim(), password);
      nav(next, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? t("auth.invalid") : errorMessage(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <Card>
        <h1 className="mb-5 text-2xl font-bold">{t("nav.login")}</h1>
        <form onSubmit={submit} className="space-y-4">
          <Field label={t("auth.email")}>{(id) => <Input id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          <Field label={t("auth.password")}>{(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
          {error && <ErrorNotice message={error} />}
          <Button type="submit" loading={busy} className="w-full">{t("nav.login")}</Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-600">
          {t("auth.noAccount")} <Link className="font-medium text-brand-800 hover:underline" to={`/register${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`}>{t("nav.register")}</Link>
        </p>
      </Card>
    </div>
  );
}
