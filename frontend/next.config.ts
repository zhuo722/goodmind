import type { NextConfig } from "next";

// The repo root also has a package.json (Neon config), so pin the app root here;
// otherwise Next infers the repo root and nests the standalone output one level deeper.
const appRoot = __dirname;

// Rewrites are fixed at build time. Hosting platforms that only expose the private
// backend address as host:port (e.g. Render's fromService hostport) set BACKEND_HOSTPORT.
const backendOrigin =
  process.env.BACKEND_ORIGIN ||
  (process.env.BACKEND_HOSTPORT ? `http://${process.env.BACKEND_HOSTPORT}` : "http://127.0.0.1:8080");

const nextConfig: NextConfig = {
  agentRules: false,
  allowedDevOrigins: ["127.0.0.1"],
  devIndicators: false,
  output: "standalone",
  outputFileTracingRoot: appRoot,
  turbopack: { root: appRoot },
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
