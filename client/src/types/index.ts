export interface SearchContext {
  intent: string | null;
  crime_type: string | null;
  police_station: string | null;
  year: number | null;
  date_from: string | null;
  date_to: string | null;
  place_text: string | null;
  case_id: string | null;
  status_filter: string | null;
  sort: string;
}

export interface CaseRecord {
  Case_ID: string;
  Type: string;
  "Police Station": string;
  Place: string;
  Date_parsed?: string;
  Time_parsed?: string;
  Latitude?: number | null;
  Longitude?: number | null;
  Year: number;
  [key: string]: any; // Allow indexing
}

export interface TimelineMilestone {
  status: string;
  date: string;
  description: string;
  icon: "incident" | "fir" | "officer" | "evidence" | "status";
  completed: boolean;
}

export interface Message {
  id: string;
  sender: "officer" | "assistant";
  text: string;
  timestamp: string;
  statusUpdates?: string[]; // E.g., ["Searching database...", "✓ Found 52 cases..."]
  suggestions?: string[];
  lastResults?: CaseRecord[];
  context?: SearchContext;
  lastFocusedCaseId?: string | null;
  isStreaming?: boolean;
  map_available?: boolean;
  map_points?: any[]; // Array of geocoded FIR points
}

export interface Vocabulary {
  police_stations: string[];
  crime_types: string[];
  years: number[];
  combinations: { police_station: string; crime_type: string; year: number }[];
}

export interface SessionHistoryItem {
  sessionId: string;
  title: string;
  timestamp: string;
  pinned: boolean;
  messages: Message[];
}