import type { NextConfig } from "next";

// KrishiOS is a signed-in dashboard: pages load data in the browser with the
// user's token, so Cache Components / prerendered shells are not used.

// Where the pages may load from and send to. If a harmful script ever got into a page, it could
// not send farm data to another website. Without NEXT_PUBLIC_API_URL the API is on port 8000 of
// this computer, under whatever address the browser used.
const dev = process.env.NODE_ENV === "development";
const api = process.env.NEXT_PUBLIC_API_URL;
const apiSource = !api ? "http://*:8000 http://localhost:8000" : api.startsWith("/") ? "" : new URL(api).origin;
const CSP = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`, // Next.js starts pages with inline scripts
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  "font-src 'self'",
  `connect-src 'self' ${apiSource}${dev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  env: { BUILD_NUMBER: String(Date.now()) }, // written into the pages at build time; names the offline cache
  async headers() {
    // A browser that kept an old sw.js would keep old pages.
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: CSP },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(self), microphone=(self), geolocation=(self), payment=(), usb=()" },
        ],
      },
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache, no-store, must-revalidate" }] },
    ];
  },
  devIndicators: { position: "bottom-right" },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
