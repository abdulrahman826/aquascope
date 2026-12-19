import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  // the old stand-alone City routes now live inside the unified dashboard
  async redirects() {
    return [
      { source: "/city", destination: "/network", permanent: false },
      { source: "/city/benchmark", destination: "/benchmark", permanent: false },
    ];
  },
  partialPrefetching: true,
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
