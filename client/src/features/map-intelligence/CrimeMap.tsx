import { useEffect, useMemo, useState } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import MarkerClusterGroup from 'react-leaflet-cluster';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import 'leaflet.heat';
import FIRMarkerPopup from './FIRMarkerPopup';
import type { FIRMapPoint } from './types';

delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
});

const BENGALURU_CENTER: [number, number] = [12.9716, 77.5946];

function HeatLayer({ points }: { points: FIRMapPoint[] }) {
  const map = useMap();
  useEffect(() => {
    if (!points.length) return;
    const heatPoints = points.map((p) => [p.latitude, p.longitude, 0.6] as [number, number, number]);
    const heatLayer = L.heatLayer(heatPoints, { radius: 25, blur: 20, maxZoom: 17 });
    heatLayer.addTo(map);
    return () => { map.removeLayer(heatLayer); };
  }, [points, map]);
  return null;
}

export default function CrimeMap({ points, height = '100%', initialHeatmap = false }: { points: FIRMapPoint[]; height?: string; initialHeatmap?: boolean }) {
  const [showHeatmap, setShowHeatmap] = useState(initialHeatmap);

  const center = useMemo<[number, number]>(() => {
    if (!points.length) return BENGALURU_CENTER;
    const avgLat = points.reduce((s, p) => s + p.latitude, 0) / points.length;
    const avgLng = points.reduce((s, p) => s + p.longitude, 0) / points.length;
    return [avgLat, avgLng];
  }, [points]);

  return (
    <div className="relative w-full" style={{ height }}>
      <button
        onClick={() => setShowHeatmap((v) => !v)}
        className="absolute top-2 right-2 z-[1000] bg-slate-900 text-slate-100 border border-slate-700 rounded px-3 py-1.5 text-xs font-medium hover:bg-slate-800"
      >
        {showHeatmap ? 'Show Markers' : 'Show Heatmap'}
      </button>

      <MapContainer center={center} zoom={13} className="w-full h-full rounded" scrollWheelZoom>
        <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {showHeatmap ? (
          <HeatLayer points={points} />
        ) : (
          <MarkerClusterGroup chunkedLoading>
            {points.map((p, i) => (
              <Marker key={`${p.case_id}-${i}`} position={[p.latitude, p.longitude]}>
                <Popup><FIRMarkerPopup point={p}/></Popup>
              </Marker>
            ))}
          </MarkerClusterGroup>
        )}
      </MapContainer>
    </div>
  );
}
