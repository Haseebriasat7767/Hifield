export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === "/health") {
      return Response.json({
        status: "ok",
        service: "hifield-cloud-worker",
        timestamp: new Date().toISOString(),
      });
    }

    return new Response(
      "Hifield Cloud Worker is running. Try GET /health.",
      {
        headers: {
          "content-type": "text/plain; charset=utf-8",
          "cache-control": "no-store",
        },
      },
    );
  },
};
