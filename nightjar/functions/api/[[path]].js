const API_ORIGIN = "https://prospectr-api.denzelshato.com";

async function proxyToApi(context) {
  const incoming = new URL(context.request.url);
  const upstream = new URL(API_ORIGIN);
  upstream.pathname = incoming.pathname;
  upstream.search = incoming.search;

  const headers = new Headers(context.request.headers);
  // The browser talks only to the Pages origin. Preserve Origin and cookies so
  // the backend can enforce its existing origin and owner-session checks.
  headers.delete("host");
  headers.set("x-forwarded-host", incoming.host);
  headers.set("x-forwarded-proto", incoming.protocol.slice(0, -1));

  const request = new Request(upstream.toString(), {
    method: context.request.method,
    headers,
    body: ["GET", "HEAD"].includes(context.request.method)
      ? undefined
      : context.request.body,
    redirect: "manual",
  });

  return fetch(request);
}

export async function onRequest(context) {
  return proxyToApi(context);
}
