import { useMapModal } from './MapModalContext';
import type { FIRMapPoint } from './types';

export default function ShowOnMapButton({ mapPoints }: { mapPoints: FIRMapPoint[] }) {
  const { openMap } = useMapModal();
  if (!mapPoints || mapPoints.length === 0) return null;
  return (
    <button
      onClick={() => openMap(mapPoints)}
      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium border border-slate-700"
    >
      📍 Show on Map
    </button>
  );
}
