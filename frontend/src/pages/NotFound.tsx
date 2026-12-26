import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui";

export default function NotFound() {
  const { t } = useTranslation();
  return <EmptyState title={t("errors.pageNotFound")}><Link className="underline" to="/">{t("nav.home")}</Link></EmptyState>;
}
