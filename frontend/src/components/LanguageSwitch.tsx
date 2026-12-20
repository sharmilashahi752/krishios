"use client";
import { useLang } from "@/lib/i18n";

import { Segmented } from "./ui";

/** Each language is named in its own script so anyone can find theirs. */
export function LanguageSwitch() {
  const { lang, setLang } = useLang();
  return (
    <div role="group" aria-label="Language / भाषा" className="shrink-0 whitespace-nowrap">
      <Segmented
        value={lang}
        onChange={setLang}
        options={[
          { value: "en", label: "English" },
          { value: "ne", label: "नेपाली" },
        ]}
      />
    </div>
  );
}
