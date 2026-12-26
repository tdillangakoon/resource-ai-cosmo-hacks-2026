import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Button, EmptyState, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { formatRelative } from "../lib/format";

/** Where a notification should take you. Returns null when there is nothing to open. */
export function notificationTarget(n: { type: string; payload: unknown }): string | null {
  const p = n.payload as Record<string, string | undefined>;
  switch (n.type) {
    case "join_request": return p.community_id ? `/admin?community=${p.community_id}` : "/admin";
    case "membership_approved":
    case "membership_rejected": return p.community_id ? `/communities/${p.community_id}` : "/communities";
    case "listing_pending":
    case "listing_reported": return "/admin";
    case "listing_approved":
    case "listing_rejected":
    case "listing_removed":
    case "wanted_match": return p.listing_id ? `/listings/${p.listing_id}` : "/my-items";
    case "report_resolved": return null;
    default: return n.type.startsWith("exchange_") ? "/requests" : null;
  }
}

export default function Notifications() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["notifications", "list"], queryFn: () => api.notifications.list({ limit: 50 }) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: (id: string) => api.notifications.read(id), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: api.notifications.readAll, onSuccess: refresh });
  const unread = list.data?.filter((n) => !n.read).length ?? 0;
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title={t("nav.notifications")} action={unread > 0 && <Button variant="secondary" size="sm" loading={readAll.isPending} onClick={() => readAll.mutate()}>{t("notifications.markAll")}</Button>} />
      {list.isLoading ? <Loading /> : list.isError ? <ErrorNotice message={errorMessage(list.error, t)} onRetry={() => list.refetch()} /> : !list.data?.length ? <EmptyState title={t("notifications.none")} /> : (
        <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
          {list.data.map((n) => {
            const target = notificationTarget(n);
            return (
              <li key={n.id}>
                <button
                  className={`flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-slate-50 ${n.read ? "" : "bg-brand-50/60"}`}
                  onClick={() => { if (!n.read) read.mutate(n.id); if (target) nav(target); }}
                >
                  <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-brand-600"}`} aria-label={n.read ? "" : t("notifications.unread")} />
                  <span className="flex-1"><span className="block text-sm text-slate-900">{t(`notification.${n.type}`, { ...(n.payload as object), defaultValue: n.type })}</span><span className="text-xs text-slate-500">{formatRelative(n.created_at, i18n.language)}</span></span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
