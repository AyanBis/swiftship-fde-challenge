import type { NextConfig } from "next";

const backendOrigin = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // In production on Vercel, vercel.json routes /api/* directly to the FastAPI service.
    // Locally, Next.js proxies /api/* to the local Uvicorn server.
    if (process.env.VERCEL) {
      return [];
    }
    return [
      {
        source: "/api/:path*",
        destination: `${backendOrigin}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
