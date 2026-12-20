import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  basePath: process.env.NEXT_PUBLIC_API_BASE?.startsWith("/") ? process.env.NEXT_PUBLIC_API_BASE : undefined,
  images: { unoptimized: true },
  outputFileTracingRoot: __dirname,
};

export default nextConfig;
