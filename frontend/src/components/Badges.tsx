import { useTranslation } from "react-i18next";
import { Badge } from "./ui";
import { CheckIcon } from "./icons";

const STATUS_TONE: Record<string, "gray" | "green" | "amber" | "red" | "blue" | "teal"> = {
  pending: "amber", approved: "green", accepted: "green", reserved: "blue", completed: "teal",
  rejected: "red", deactivated: "gray", cancelled: "gray",
}; // prettier-ignore

export function StatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <Badge tone={STATUS_TONE[status] ?? "gray"}>{t(`status.${status}`, status)}</Badge>;
}

export function CommunityBadge({ name, verified, type }: { name: string; verified: boolean; type?: string }) {
  const { t } = useTranslation();
  return (
    <Badge tone={verified ? "teal" : "gray"} title={verified ? t("community.verified") : t("community.unverified")}>
      {verified && <CheckIcon width={12} height={12} />}
      {name}
      {type && <span className="opacity-60">· {t(`community.type.${type}`)}</span>}
    </Badge>
  );
}
