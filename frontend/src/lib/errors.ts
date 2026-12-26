import type { TFunction } from "i18next";
import { ApiError } from "../api/client";

/** Turn any thrown value into a message for the person. Server messages are shown for 400/409/422: they are specific. */
export function errorMessage(e: unknown, t: TFunction): string {
  if (!(e instanceof ApiError)) return t("common.error");
  switch (e.status) {
    case 0:
      return t("errors.network");
    case 401:
      return t("errors.unauthorized");
    case 403:
      return t("errors.forbidden");
    case 404:
      return t("errors.notFound");
    case 413:
      return t("errors.tooLarge");
    case 415:
      return t("errors.badImage");
    case 429:
      return t("errors.rateLimited", { count: e.retryAfter ?? 30 });
    case 400:
    case 409:
    case 422:
      return e.detail;
    default:
      return t("common.error");
  }
}
