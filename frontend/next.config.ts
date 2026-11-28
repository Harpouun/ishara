import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Azure Static Web Apps serves plain files; every server-side concern lives in backend/.
  output: "export",
  // Static Web Apps resolves /conversation/ to /conversation/index.html.
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
  poweredByHeader: false,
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
