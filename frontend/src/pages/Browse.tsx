import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { CATEGORIES, CONDITIONS, LISTING_TYPES } from "../api/types";
import { ListingCardView } from "../components/ListingCard";
import { Button, EmptyState, ErrorNotice, Loading, PageHeader, Select } from "../components/ui";
import { errorMessage } from "../lib/errors";

const PAGE = 24;

export default function Browse() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const f = { category: params.get("category") ?? "", type: params.get("type") ?? "", condition: params.get("condition") ?? "", community_id: params.get("community") ?? "" };
  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v); else p.delete(k);
    setParams(p, { replace: true });
  };
  const communities = useQuery({ queryKey: ["communities", "all"], queryFn: () => api.communities.list({ limit: 100 }) });
  const q = useInfiniteQuery({
    queryKey: ["listings", "browse", f],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api.listings.browse({ ...f, limit: PAGE, offset: pageParam }),
    getNextPageParam: (last, all) => (last.length === PAGE ? all.length * PAGE : undefined),
  });
  const items = q.data?.pages.flat() ?? [];

  return (
    <>
      <PageHeader title={t("nav.browse")} subtitle={t("browse.sub")} />
      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Select aria-label={t("listing.category")} value={f.category} onChange={(e) => set("category", e.target.value)}>
          <option value="">{t("browse.allCategories")}</option>
          {CATEGORIES.map((c) => <option key={c} value={c}>{t(`category.${c}`)}</option>)}
        </Select>
        <Select aria-label={t("listing.type")} value={f.type} onChange={(e) => set("type", e.target.value)}>
          <option value="">{t("browse.allTypes")}</option>
          {LISTING_TYPES.map((c) => <option key={c} value={c}>{t(`type.${c}`)}</option>)}
        </Select>
        <Select aria-label={t("listing.condition")} value={f.condition} onChange={(e) => set("condition", e.target.value)}>
          <option value="">{t("browse.anyCondition")}</option>
          {CONDITIONS.map((c) => <option key={c} value={c}>{t(`condition.${c}`)}</option>)}
        </Select>
        <Select aria-label={t("nav.communities")} value={f.community_id} onChange={(e) => set("community", e.target.value)}>
          <option value="">{t("browse.allCommunities")}</option>
          {communities.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>
      {q.isLoading ? <Loading /> : q.isError ? <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} /> : items.length === 0 ? (
        <EmptyState title={t("browse.empty")}>{t("browse.emptyHint")}</EmptyState>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {items.map((l) => <ListingCardView key={l.id} listing={l} />)}
          </div>
          {q.hasNextPage && (
            <div className="mt-8 text-center">
              <Button variant="secondary" loading={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>{t("common.loadMore")}</Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
