import type { NextConfig } from "next";

// KrishiOS is a signed-in dashboard: pages load data in the browser with the
// user's token, so Cache Components / prerendered shells are not used.
const nextConfig: NextConfig = {
  async headers() {
    // A browser that kept an old sw.js would keep old pages.
    return [{ source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache, no-store, must-revalidate" }] }];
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
