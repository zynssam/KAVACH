import axios from 'axios';
import { Vocabulary, SearchContext, CaseRecord, GeoMapPoint } from '../types';

const API_BASE = '/api/v1';
const GEO_BASE = '/api/geo';

export const getVocab = async (): Promise<Vocabulary> => {
  const res = await axios.get(`${API_BASE}/vocab`);
  return res.data;
};

export const resetSession = async (sessionId: string): Promise<any> => {
  const res = await axios.post(`${API_BASE}/reset`, { session_id: sessionId });
  return res.data;
};

export const getCaseTimeline = async (caseId: string): Promise<any> => {
  const res = await axios.get(`${API_BASE}/cases/${encodeURIComponent(caseId)}/timeline`);
  return res.data;
};

export const exportCasePDFUrl = (caseId: string): string => {
  return `${API_BASE}/cases/${encodeURIComponent(caseId)}/export/pdf`;
};

export const exportCaseExcelUrl = (caseId: string): string => {
  return `${API_BASE}/cases/${encodeURIComponent(caseId)}/export/excel`;
};

export const getHeatmapData = async (filters: Partial<SearchContext>): Promise<any> => {
  const res = await axios.post(`${API_BASE}/analytics/heatmap`, filters);
  return res.data;
};

/**
 * Geo intelligence endpoints. Each returns a GeoSearchResponse payload
 * `{ points: GeoMapPoint[], total: number, message: string }` (the
 * hotspots endpoint returns HotspotResponse instead).
 */
export const getGeoSearch = async (
  place: string,
  crimeType?: string,
  year?: number
): Promise<{ points: GeoMapPoint[]; total: number; message: string }> => {
  const res = await axios.get(`${GEO_BASE}/search`, {
    params: { place, crime_type: crimeType, year },
  });
  return res.data;
};

export const getGeoRadius = async (
  lat: number,
  lng: number,
  radiusKm: number,
  crimeType?: string,
  year?: number
): Promise<{ points: GeoMapPoint[]; total: number; message: string }> => {
  const res = await axios.get(`${GEO_BASE}/radius`, {
    params: { lat, lng, radius_km: radiusKm, crime_type: crimeType, year },
  });
  return res.data;
};

export const getGeoHotspots = async (
  crimeType?: string,
  year?: number,
  gridSize = 0.005
): Promise<{ clusters: any[]; total_points: number }> => {
  const res = await axios.get(`${GEO_BASE}/hotspots`, {
    params: { crime_type: crimeType, year, grid_size: gridSize },
  });
  return res.data;
};

export const getGeoByStation = async (
  stationName: string,
  crimeType?: string,
  year?: number
): Promise<{ points: GeoMapPoint[]; total: number; message: string }> => {
  const res = await axios.get(`${GEO_BASE}/by-station/${encodeURIComponent(stationName)}`, {
    params: { crime_type: crimeType, year },
  });
  return res.data;
};

export interface StreamMetadata {
  context: SearchContext;
  suggestions: string[];
  last_results: CaseRecord[];
  last_focused_case_id: string | null;
  map_available?: boolean;
  map_points?: GeoMapPoint[];
}

export const streamChat = async (
  message: string,
  sessionId: string,
  onStatus: (status: string) => void,
  onChunk: (text: string) => void,
  onMetadata: (metadata: StreamMetadata) => void,
  onError: (error: string) => void
) => {
  try {
    const response = await fetch(`${API_BASE}/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ message, session_id: sessionId }),
    });

    if (!response.ok) {
      throw new Error(`Server returned error status: ${response.status}`);
    }

    if (!response.body) {
      throw new Error('ReadableStream not supported by response.');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || ''; // Save the remaining incomplete line

      for (const line of lines) {
        if (!line.trim()) continue;
        try {
          const data = JSON.parse(line);
          if (data.type === 'status') {
            onStatus(data.content);
          } else if (data.type === 'chunk') {
            onChunk(data.content);
          } else if (data.type === 'metadata') {
            onMetadata({
              context: data.context,
              suggestions: data.suggestions,
              last_results: data.last_results,
              last_focused_case_id: data.last_focused_case_id,
              map_available: data.map_available,
              map_points: data.map_points,
            });
          } else if (data.type === 'error') {
            onError(data.content);
          }
        } catch (err) {
          console.error('Failed to parse line:', line, err);
        }
      }
    }
  } catch (err: any) {
    onError(err?.message || 'Network error occurred while fetching stream.');
  }
};
