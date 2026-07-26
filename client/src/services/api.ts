import axios from 'axios';
import { Vocabulary, SearchContext, CaseRecord } from '../types';
import { API_ORIGIN } from './apiConfig';

const API_BASE = `${API_ORIGIN}/api/v1`;

export const getVocab = async (): Promise<Vocabulary> => {
  const res = await axios.get(`${API_BASE}/vocab`);
  const data = res.data;
  // Guards against a misconfigured API_BASE silently returning an HTML
  // fallback page (e.g. an SPA catch-all route) instead of real JSON --
  // axios resolves that as a "successful" 200 response, so without this
  // check a wrong-origin response would silently corrupt vocabulary state
  // instead of surfacing as a network error.
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('Unexpected /vocab response shape -- check VITE_API_BASE_URL');
  }
  return data;
};

export const resetSession = async (sessionId: string): Promise<any> => {
  const res = await axios.post(`${API_BASE}/reset`, { session_id: sessionId });
  return res.data;
};

export const getCaseTimeline = async (caseId: string): Promise<any> => {
  const res = await axios.get(`${API_BASE}/cases/${encodeURIComponent(caseId)}/timeline`);
  return res.data;
};

export interface CaseSearchResult {
  case_id: string;
  crime_type: string;
  police_station: string;
  date: string;
}

export const searchCases = async (query: string, limit: number = 25): Promise<{ results: CaseSearchResult[]; total_matches: number }> => {
  const res = await axios.get(`${API_BASE}/cases/search`, { params: { q: query, limit } });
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

export const streamChat = async (
  message: string,
  sessionId: string,
  onStatus: (status: string) => void,
  onChunk: (text: string) => void,
  onMetadata: (metadata: {
    context: SearchContext;
    suggestions: string[];
    last_results: CaseRecord[];
    last_focused_case_id: string | null;
    map_available?: boolean;
    map_points?: any[];
  }) => void,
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