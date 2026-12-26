"use client";
// Speak instead of typing, with the browser's own speech recognition. Hidden where the browser has none.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Icon } from "@/components/Icon";
import { cx } from "@/components/ui";
import { getLang, tr } from "@/lib/i18n";

interface Recognition {
  lang: string;
  interimResults: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type Maker = new () => Recognition;

const maker = () => {
  const w = window as unknown as { SpeechRecognition?: Maker; webkitSpeechRecognition?: Maker };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};
const never = () => () => {};

/** onText gets the words heard so far, each time replacing the last ones. */
export function MicButton({ onStart, onText, onError, disabled }: { onStart: () => void; onText: (text: string) => void; onError: (message: string) => void; disabled?: boolean }) {
  const supported = useSyncExternalStore(never, () => Boolean(maker()), () => false);
  const [on, setOn] = useState(false);
  const rec = useRef<Recognition | null>(null);

  useEffect(() => () => rec.current?.abort(), []);
  useEffect(() => {
    if (disabled) rec.current?.abort(); // sent: late words must not come back into the box
  }, [disabled]);

  if (!supported) return null;

  function toggle() {
    if (on) return rec.current?.stop();
    const r = new (maker()!)();
    r.lang = getLang() === "ne" ? "ne-NP" : "en-IN";
    r.interimResults = true;
    r.onresult = (e) => onText(Array.from(e.results, (x) => x[0].transcript).join(" ").trim());
    r.onerror = (e) => {
      if (e.error === "aborted") return;
      onError(e.error === "not-allowed" ? tr("Allow the microphone in your browser, then try again.") : tr("I could not hear you. Try again, or type."));
    };
    r.onend = () => setOn(false);
    rec.current = r;
    onStart();
    setOn(true);
    r.start();
  }

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={disabled}
      aria-pressed={on}
      aria-label={on ? tr("Stop listening") : tr("Speak")}
      title={on ? tr("Stop listening") : tr("Speak")}
      className={cx("inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition disabled:opacity-50", on ? "animate-pulse bg-red-50 text-red-700" : "text-stone-500 hover:bg-stone-100")}
    >
      <Icon name="mic" className="h-5 w-5" />
    </button>
  );
}
