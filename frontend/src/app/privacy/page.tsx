"use client";
// What KrishiOS keeps and where it goes, in plain words. Keep it true when the code changes.
import Link from "next/link";

import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { tr, type Key } from "@/lib/i18n";

const PARTS: { title: Key; points: Key[] }[] = [
  {
    title: "What we keep",
    points: [
      "Your name, username and email if you give one. Your password is stored scrambled, so nobody can read it.",
      "What you and your team record: fields, plans, tasks, money, stock, leaf photos, documents and Copilot chats.",
      "Payment messages: the amount, the method and the transaction code. Never a wallet password or a bank PIN.",
    ],
  },
  {
    title: "Who can see it",
    points: [
      "Only people in your farm business. Workers do not see money. Your Copilot chats are only yours.",
      "The people who run KrishiOS see the names of businesses, their plan and how much they use. They run the server, so they can technically reach the records, and should do so only to fix a problem.",
      "Disease warnings, only if the owner joins: when leaf photos show a disease, other joined businesses in the district see how many farms found it. Never which farm, who, or the photo.",
      "A harvest page for buyers, only if an owner or manager makes it: anyone with its link or QR code sees the farm name, district, crop, dates and pesticides used. No money, amounts or names of people. It can be closed at any time.",
      "On your phone, so that some pages open without internet: the last lists of tasks, work, harvests and weather, without money, until you sign out. A record that could not be sent yet, with its amounts, waits there until it is sent or you delete it.",
      "Your position, only if you press “Measure by walking”: it stays on your phone and is forgotten when you close the page. Only the area of the field is saved.",
      "We do not sell your data or show advertisements.",
    ],
  },
  {
    title: "What goes to other services",
    points: [
      "Google Gemini: your Copilot questions, the records needed to answer them, the facts behind the AI plan for the day and the season review, and the text of the documents you add. Google's own terms apply. Do not write anything there that must stay secret.",
      "A leaf photo, only if you press “Ask Gemini for a second opinion”: it goes to Google without the place and time stored in it.",
      "A photo of a shop bill, a page of your notebook or a soil report, only if you use “Photo of a bill”, “Photo of a notebook” or “Photo of a report”: it goes to Google without the place and time stored in it, and KrishiOS does not keep it.",
      "Your voice, only if you press the microphone: your browser turns it into text. Chrome sends the sound to Google for this. KrishiOS keeps only the text.",
      "Alerts on your device, only if you switch them on: they pass through the push service of your browser (Google, Mozilla, Microsoft or Apple). The text is encrypted for your device, so they cannot read it.",
      "Open-Meteo, for the weather: only the position of your district headquarters.",
      "Kalimati market: nothing about you. Leaf photos are checked on our own server.",
    ],
  },
  {
    title: "Your choices",
    points: [
      "The owner can download all records of the business from My account at any time, on every plan.",
      "The owner can delete the business with everything in it, and anyone can delete their own account.",
      "After that we keep only the payments made to KrishiOS, with the name of the business, for our accounts.",
    ],
  },
];

export default function Privacy() {
  return (
    <div className="flex-1 bg-white">
      <header className="mx-auto flex h-16 max-w-3xl items-center justify-between px-4 sm:px-6">
        <Link href="/">
          <Logo />
        </Link>
        <LanguageSwitch />
      </header>
      <main className="mx-auto max-w-3xl px-4 pb-20 pt-10 sm:px-6">
        <h1 className="text-[2rem] font-semibold tracking-tight">{tr("Privacy")}</h1>
        {PARTS.map((p) => (
          <section key={p.title} className="mt-9">
            <h2 className="text-lg font-semibold">{tr(p.title)}</h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-[0.9375rem] text-stone-700">
              {p.points.map((x) => (
                <li key={x}>{tr(x)}</li>
              ))}
            </ul>
          </section>
        ))}
      </main>
    </div>
  );
}
