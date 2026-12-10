import type { NextConfig } from "next";

// Server-side proxy target for browser requests. Keeping the browser on the same
// origin avoids CORS and lets the dashboard run behind a single hostname.
const API_PROXY_TARGET = (process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000").replace(/\/$/, "");

// Extra hostnames allowed to load dev assets (for example a remote preview host).
// Comma-separated, e.g. NEXT_ALLOWED_DEV_ORIGINS=preview.example.dev
const DEV_ORIGINS = (process.env.NEXT_ALLOWED_DEV_ORIGINS ?? "")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  allowedDevOrigins: DEV_ORIGINS,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_PROXY_TARGET}/api/:path*` }];
  },
};

export default nextConfig;
