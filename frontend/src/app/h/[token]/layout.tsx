import type { Metadata } from "next";
import type { ReactNode } from "react";

// Only for people who have the code, not for search engines.
export const metadata: Metadata = { title: "KrishiOS", robots: { index: false, follow: false }, referrer: "no-referrer" };

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
