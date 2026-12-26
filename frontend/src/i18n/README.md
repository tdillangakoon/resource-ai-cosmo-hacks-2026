# UI strings

`locales/en.json`, `si.json`, `ta.json` have identical keys (a backend test enforces it).
**Sinhala and Tamil are first drafts: have a native speaker review them before submission.**

Notification keys are `notification.<type>` where `<type>` is the `type` returned by `GET /api/v1/notifications`;
pass the notification's `payload` as the interpolation values (`t("notification." + n.type, n.payload)`).
Category, condition, type and status keys match the API's values exactly (`category.books`, `condition.good`, ...).
Listing descriptions written by users are translated on demand with `POST /api/v1/ai/translate`.
