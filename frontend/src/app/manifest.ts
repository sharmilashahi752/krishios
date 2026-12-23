import type { MetadataRoute } from "next";

// Lets a phone put KrishiOS on its home screen and open it without the browser bars.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "KrishiOS",
    short_name: "KrishiOS",
    description: "Crop planning, farm diary and AI support for Nepali vegetable farms",
    start_url: "/farms",
    display: "standalone",
    background_color: "#f6f6f5",
    theme_color: "#f6f6f5",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
