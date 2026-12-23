export default {
  output: "standalone",
  devIndicators: false,
  async rewrites() {
    const api = process.env.API_ORIGIN || "http://127.0.0.1:9000";
    const radio = process.env.RADIO_ORIGIN || "http://127.0.0.1:9010";
    return [
      { source: "/api/radio/:path*", destination: radio + "/api/radio/:path*" },
      { source: "/api/:path*", destination: api + "/api/:path*" },
    ];
  },
};
