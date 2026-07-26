// Single shared source of truth for the backend API base URL.
//
// Previously services/api.ts used a relative '/api/v1' path (relying on
// same-origin deployment or a dev proxy) while
// features/map-intelligence/useGeoSearch.ts built an absolute URL from
// VITE_API_BASE_URL with a 'http://127.0.0.1:8000' fallback. In any
// deployment where the frontend and backend aren't on the same origin (or
// where the base URL differs from localhost), those two strategies would
// silently resolve against different hosts.
//
// Both modules now import API_BASE from here.
const envBase = (import.meta as any).env?.VITE_API_BASE_URL as string | undefined;

if (!envBase && import.meta.env?.PROD) {
  // Fail fast/loud in a production build rather than silently defaulting to
  // localhost, which just produces confusing network/CORS errors later.
  // eslint-disable-next-line no-console
  console.error(
    '[config] VITE_API_BASE_URL is not set in this production build. ' +
    'API requests will use a relative path, which only works if the frontend ' +
    'and backend are served from the same origin.'
  );
}

// Relative empty string is the safe default (works with same-origin
// deployment or a dev proxy); only use an absolute origin when explicitly
// configured. This is the *origin* only -- callers append their own path
// prefix (e.g. '/api/v1', '/api/geo').
export const API_ORIGIN = envBase || '';
