"use client";
import { useEffect, useState } from "react";

import { blobUrl } from "@/lib/api";

import { cx } from "./ui";

/** An image served by the API that needs the user's token (e.g. a private leaf photo). */
export function ProtectedImage({ path, className, alt = "" }: { path: string; className?: string; alt?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    blobUrl(path)
      .then((u) => {
        url = u;
        setSrc(u);
      })
      .catch(() => setSrc(null));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  return src ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={alt} className={className} />
  ) : (
    <div className={cx("animate-pulse bg-stone-100", className)} />
  );
}

