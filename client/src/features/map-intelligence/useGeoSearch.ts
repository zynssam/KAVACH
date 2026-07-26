import { useState, useCallback, useRef, useEffect } from 'react';
import type { FIRMapPoint, GeoSearchResponse, HotspotResponse } from './types';
import { API_ORIGIN } from '../../services/apiConfig';

const API_BASE = `${API_ORIGIN}/api/geo`;

export function useGeoSearch() {
  const [points, setPoints] = useState<FIRMapPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Tracks the in-flight point-search request so a slower, earlier request
  // can't resolve after a newer one and overwrite current results with
  // stale data (bug #24). Shared by all point-based searches since they all
  // write into the same `points` state.
  const abortRef = useRef<AbortController | null>(null);
  useEffect(() => () => abortRef.current?.abort(), []);

  // Generalized fetch helper: response-type agnostic via an `onSuccess`
  // callback, so point-based and hotspot-based fetches can share one
  // implementation instead of getHotspots duplicating its own loading/error
  // handling (bug #26).
  const runFetch = useCallback(async <T,>(
    url: string,
    onSuccess: (data: T) => void,
    { cancellable = false }: { cancellable?: boolean } = {}
  ): Promise<T | null> => {
    let controller: AbortController | null = null;
    if (cancellable) {
      abortRef.current?.abort();
      controller = new AbortController();
      abortRef.current = controller;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await fetch(url, controller ? { signal: controller.signal } : undefined);
      if (!res.ok) throw new Error(`Request failed: ${res.status}`);
      const data: T = await res.json();
      // If a newer request has since started, don't apply this stale result.
      if (cancellable && abortRef.current !== controller) return null;
      onSuccess(data);
      return data;
    } catch (e: any) {
      if (e?.name === 'AbortError') return null; // superseded by a newer request
      setError(e.message || 'Failed to fetch geo data');
      return null;
    } finally {
      if (!cancellable || abortRef.current === controller) setLoading(false);
    }
  }, []);

  const searchByPlace = useCallback(async (place: string, crimeType?: string, year?: number) => {
    const params = new URLSearchParams({ place });
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch<GeoSearchResponse>(
      `${API_BASE}/search?${params.toString()}`,
      (data) => setPoints(data.points),
      { cancellable: true }
    );
  }, [runFetch]);

  const searchByRadius = useCallback(async (lat: number, lng: number, radiusKm: number, crimeType?: string, year?: number) => {
    // Validate client-side before making the request (bug #25) -- deferring
    // entirely to the backend surfaces a generic 500 for what's really a
    // simple input mistake.
    if (!Number.isFinite(radiusKm) || radiusKm <= 0) {
      setError('Radius must be a positive number.');
      return;
    }
    const params = new URLSearchParams({ lat: String(lat), lng: String(lng), radius_km: String(radiusKm) });
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch<GeoSearchResponse>(
      `${API_BASE}/radius?${params.toString()}`,
      (data) => setPoints(data.points),
      { cancellable: true }
    );
  }, [runFetch]);

  const searchByStation = useCallback(async (station: string, crimeType?: string, year?: number) => {
    const params = new URLSearchParams();
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch<GeoSearchResponse>(
      `${API_BASE}/by-station/${encodeURIComponent(station)}?${params.toString()}`,
      (data) => setPoints(data.points),
      { cancellable: true }
    );
  }, [runFetch]);

  const getHotspots = useCallback(async (crimeType?: string, year?: number): Promise<HotspotResponse | null> => {
    const params = new URLSearchParams();
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    // Not cancellable: getHotspots returns its own response rather than
    // writing into the shared `points` state, so it doesn't compete with
    // the point-search race condition runFetch guards against above.
    return runFetch<HotspotResponse>(`${API_BASE}/hotspots?${params.toString()}`, () => {});
  }, [runFetch]);

  return { points, loading, error, searchByPlace, searchByRadius, searchByStation, getHotspots };
}
