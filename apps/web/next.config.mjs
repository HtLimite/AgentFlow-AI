const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    const upstream = process.env.API_INTERNAL_URL?.replace(/\/+$/, "");
    if (!upstream) return [];
    return [
      { source: "/api/:path*", destination: `${upstream}/api/:path*` },
      { source: "/health", destination: `${upstream}/health` }
    ];
  },
  experimental: {
    typedRoutes: true
  }
};

export default nextConfig;
