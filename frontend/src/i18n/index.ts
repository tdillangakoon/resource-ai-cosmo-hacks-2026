// react-i18next setup. Language picks, in order: saved choice (localStorage), the browser, then English.
// When someone logs in, their saved preferred_language wins (see AuthContext).
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import si from "./locales/si.json";
import ta from "./locales/ta.json";

export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "si", label: "සිංහල" },
  { code: "ta", label: "தமிழ்" },
] as const;

const supported = ["en", "si", "ta"];
const stored = typeof localStorage !== "undefined" ? localStorage.getItem("lang") : null;
const browser = typeof navigator !== "undefined" ? navigator.language.slice(0, 2) : "en";
const initial = [stored, browser].find((l) => l && supported.includes(l)) ?? "en";

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, si: { translation: si }, ta: { translation: ta } },
  lng: initial,
  fallbackLng: "en",
  supportedLngs: supported,
  interpolation: { escapeValue: false }, // React already escapes
});

export default i18n;
