import { useState, useCallback } from 'react';
import type { FIRMapPoint, GeoSearchResponse, HotspotResponse } from './types';

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export function useGeoSearch() {
  const [points, setPoints] = useState<FIRMapPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runFetch = useCallback(async (url: string): Promise<GeoSearchResponse | null> => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(url);
      if (!res.ok) throw new Error(`Request failed: ${res.status}`);
      const data: GeoSearchResponse = await res.json();
      setPoints(data.points);
      return data;
    } catch (e: any) {
      setError(e.message || 'Failed to fetch geo data');
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const searchByPlace = useCallback(async (place: string, crimeType?: string, year?: number) => {
    const params = new URLSearchParams({ place });
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch(`${API_BASE}/api/geo/search?${params.toString()}`);
  }, [runFetch]);

  const searchByRadius = useCallback(async (lat: number, lng: number, radiusKm: number, crimeType?: string, year?: number) => {
    const params = new URLSearchParams({ lat: String(lat), lng: String(lng), radius_km: String(radiusKm) });
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch(`${API_BASE}/api/geo/radius?${params.toString()}`);
  }, [runFetch]);

  const searchByStation = useCallback(async (station: string, crimeType?: string, year?: number) => {
    const params = new URLSearchParams();
    if (crimeType) params.set('crime_type', crimeType);
    if (year) params.set('year', String(year));
    await runFetch(`${API_BASE}/api/geo/by-station/${encodeURIComponent(station)}?${params.toString()}`);
  }, [runFetch]);

  const getHotspots = useCallback(async (crimeType?: string, year?: number): Promise<HotspotResponse | null> => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (crimeType) params.set('crime_type', crimeType);
      if (year) params.set('year', String(year));
      const res = await fetch(`${API_BASE}/api/geo/hotspots?${params.toString()}`);
      if (!res.ok) throw new Error(`Request failed: ${res.status}`);
      return await res.json();
    } catch (e: any) {
      setError(e.message || 'Failed to fetch hotspots');
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  return { points, loading, error, searchByPlace, searchByRadius, searchByStation, getHotspots };
}
