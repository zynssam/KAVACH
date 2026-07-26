export interface FIRMapPoint {
  case_id: string;
  crime_type: string;
  police_station: string;
  date: string | null;
  status: string | null;
  latitude: number;
  longitude: number;
  summary: string;
  geocode_source?: string;
}

export interface GeoSearchResponse {
  points: FIRMapPoint[];
  total: number;
  message: string;
}

export interface HotspotCluster {
  center_lat: number;
  center_lng: number;
  count: number;
  top_crime_type: string;
}

export interface HotspotResponse {
  clusters: HotspotCluster[];
  total_points: number;
}
