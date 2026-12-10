import type { NextConfig } from "next";

// KrishiOS is a signed-in dashboard: pages load data in the browser with the
// user's token, so Cache Components / prerendered shells are not used.
const nextConfig: NextConfig = {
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
