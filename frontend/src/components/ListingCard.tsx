import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { ListingCard as Card } from "../api/types";
import { formatKm } from "../lib/format";
import { CommunityBadge } from "./Badges";
import { ImageIcon, PinIcon } from "./icons";
import { Badge, cx } from "./ui";

interface Props {
  listing: Pick<Card, "id" | "title" | "category" | "condition" | "listing_type" | "price_label" | "quantity_available" | "area_name" | "image_url"> & {
    community?: Card["community"];
    status?: string;
  };
  distanceKm?: number | null;
  reason?: string;
  communityName?: string;
  decisionId?: string | null;
  className?: string;
}

export function ListingCardView({ listing, distanceKm, reason, communityName, decisionId, className }: Props) {
  const { t } = useTranslation();
  return (
    <Link
      to={`/listings/${listing.id}`}
      state={decisionId ? { decisionId } : undefined}
      className={cx("group flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm transition hover:shadow-md", className)}
    >
      <div className="aspect-[4/3] w-full overflow-hidden bg-slate-100">
        {listing.image_url ? (
          <img src={listing.image_url} alt="" loading="lazy" className="h-full w-full object-cover transition group-hover:scale-105" />
        ) : (
          <div className="flex h-full items-center justify-center text-slate-300">
            <ImageIcon width={40} height={40} />
          </div>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-4">
        <h3 className="line-clamp-2 font-semibold text-slate-900">{listing.title}</h3>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone="teal">{t(`type.${listing.listing_type}`)}</Badge>
          <Badge>{t(`category.${listing.category}`)}</Badge>
          <Badge>{t(`condition.${listing.condition}`)}</Badge>
          {listing.quantity_available > 1 && <Badge tone="blue">×{listing.quantity_available}</Badge>}
        </div>
        {listing.price_label && <p className="text-sm font-medium text-slate-800">{listing.price_label}</p>}
        <div className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
          {listing.area_name && (
            <span className="inline-flex items-center gap-1">
              <PinIcon width={14} height={14} />
              {listing.area_name}
            </span>
          )}
          {distanceKm != null && <span className="font-medium text-brand-800">{t("common.km", { km: formatKm(distanceKm) })}</span>}
        </div>
        {listing.community ? (
          <CommunityBadge name={listing.community.name} verified={listing.community.verified} />
        ) : communityName ? (
          <Badge>{communityName}</Badge>
        ) : null}
        {reason && (
          <p className="rounded-md bg-brand-50 px-2.5 py-1.5 text-xs text-brand-900">
            <span className="font-semibold">{t("search.why")}: </span>
            {reason}
          </p>
        )}
      </div>
    </Link>
  );
}
