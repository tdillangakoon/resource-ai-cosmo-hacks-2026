import { useTranslation } from "react-i18next";
import { api, tokenStore } from "../api/client";
import { LANGUAGES } from "../i18n";

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const change = (code: string) => {
    localStorage.setItem("lang", code);
    void i18n.changeLanguage(code);
    if (tokenStore.get()) void api.auth.updateProfile({ preferred_language: code }).catch(() => {}); // best effort
  };
  return (
    <select
      aria-label={t("nav.language")}
      value={i18n.resolvedLanguage}
      onChange={(e) => change(e.target.value)}
      className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
    >
      {LANGUAGES.map((l) => (
        <option key={l.code} value={l.code}>
          {l.label}
        </option>
      ))}
    </select>
  );
}
