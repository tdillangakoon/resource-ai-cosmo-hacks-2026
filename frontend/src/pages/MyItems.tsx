import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { StatusBadge, CommunityBadge } from "../components/Badges";
import { ImageIcon } from "../components/icons";
import { Button, Card, EmptyState, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { errorMessage } from "../lib/errors";

const GROUPS = [
  { key: "pending", statuses: ["pending"] },
  { key: "live", statuses: ["approved"] },
  { key: "inProgress", statuses: ["reserved", "completed"] },
  { key: "closed", statuses: ["rejected", "deactivated", "expired"] },
] as const;

export default function MyItems() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["listings", "mine"], queryFn: () => api.listings.mine() });
  return (
    <>
      <PageHeader title={t("nav.myItems")} action={<Link to="/listings/new"><Button>{t("nav.postItem")}</Button></Link>} />
      {q.isLoading ? <Loading /> : q.isError ? <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} /> : !q.data?.length ? (
        <EmptyState title={t("myItems.empty")}><Link className="underline" to="/listings/new">{t("nav.postItem")}</Link></EmptyState>
      ) : (
        <div className="space-y-8">
          {GROUPS.map((g) => {
            const rows = q.data.filter((x) => (g.statuses as readonly string[]).includes(x.status));
            if (!rows.length) return null;
            return (
              <section key={g.key}>
                <h2 className="mb-3 text-lg font-semibold">{t(`myItems.${g.key}`)} <span className="text-sm font-normal text-slate-500">({rows.length})</span></h2>
                <div className="space-y-3">
                  {rows.map((x) => (
                    <Card key={x.id} className="flex items-center gap-4 !p-3">
                      <div className="h-16 w-16 shrink-0 overflow-hidden rounded-lg bg-slate-100">
                        {x.image_url ? <img src={x.image_url} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-slate-300"><ImageIcon /></div>}
                      </div>
                      <div className="min-w-0 flex-1">
                        <Link to={`/listings/${x.id}`} className="font-semibold hover:underline">{x.title}</Link>
                        <div className="mt-1 flex flex-wrap items-center gap-2"><StatusBadge status={x.status} /><CommunityBadge name={x.community.name} verified={x.community.verified} /></div>
                      </div>
                      {["pending", "approved", "rejected"].includes(x.status) && <Link to={`/listings/${x.id}/edit`}><Button variant="secondary" size="sm">{t("listing.edit")}</Button></Link>}
                    </Card>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}
