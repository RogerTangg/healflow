"use client";

import { BrandMark } from "@/components/brand-mark";
import { SANDBOX_URL } from "@/lib/api";
import { useI18n, type Lang } from "@/lib/i18n";

const LANGS: { key: Lang; label: string }[] = [
  { key: "zh-TW", label: "中文" },
  { key: "en", label: "EN" },
];

export function TopBar({ apiOnline }: { apiOnline: boolean | null }) {
  const { t, lang, setLang } = useI18n();
  const host = SANDBOX_URL.replace(/^https?:\/\//, "");

  return (
    <header className="flex h-12 items-center gap-4 border-b border-hf-border px-4 sm:px-8">
      <div className="flex min-w-0 items-center gap-2.5">
        <BrandMark className="size-5 flex-none" />
        <span className="text-[15px] font-semibold">HealFlow</span>
        <span className="hidden text-hf-muted sm:inline">{t("brand.tagline")}</span>
      </div>
      <span className="hidden h-5 w-px bg-hf-border md:block" aria-hidden />
      <span className="hidden truncate text-hf-muted md:inline">
        {t("scope.sandbox")} <span className="hf-num text-foreground">{host}</span>
      </span>

      <div className="ml-auto flex items-center gap-5">
        {apiOnline !== null && (
          <span className="flex items-center gap-2 text-hf-muted">
            <span
              className={`size-1.5 rounded-full ${apiOnline ? "bg-hf-positive" : "bg-hf-negative"}`}
              aria-hidden
            />
            <span className="hidden sm:inline">{apiOnline ? t("api.online") : t("api.offline")}</span>
          </span>
        )}
        <div role="radiogroup" aria-label={t("lang.label")} className="flex items-center gap-3">
          {LANGS.map((l) => (
            <button
              key={l.key}
              type="button"
              role="radio"
              aria-checked={lang === l.key}
              onClick={() => setLang(l.key)}
              className="hf-select h-12 text-[13px]"
            >
              {l.label}
            </button>
          ))}
        </div>
      </div>
    </header>
  );
}
