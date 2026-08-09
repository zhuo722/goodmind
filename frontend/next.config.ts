import type { NextConfig } from "next";

const backendOrigin = process.env.BACKEND_ORIGIN ?? "http://127.0.0.1:8080";

const nextConfig: NextConfig = {
  agentRules: false,
  allowedDevOrigins: ["127.0.0.1"],
  devIndicators: false,
  output: "standalone",
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backendOrigin}/api/:path*` },
      { source: "/actuator/:path*", destination: `${backendOrigin}/actuator/:path*` },
    ];
  },
  async redirects() {
    return [
      { source: "/student.html", destination: "/student", permanent: false },
      { source: "/admin.html", destination: "/admin", permanent: false },
    ];
  },
};

export default nextConfig;
