import type { FIRMapPoint } from './types';

export default function FIRMarkerPopup({ point }: { point: FIRMapPoint }) {
  return (
    <div className="bg-slate-900 text-slate-100 p-2 rounded min-w-[220px] text-sm">
      <div className="font-semibold text-blue-400 mb-1">{point.case_id}</div>
      <div className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5">
        <span className="text-slate-400">Crime:</span><span>{point.crime_type}</span>
        <span className="text-slate-400">Station:</span><span>{point.police_station}</span>
        <span className="text-slate-400">Date:</span><span>{point.date || 'Unknown'}</span>
        <span className="text-slate-400">Status:</span><span>{point.status || 'Unknown'}</span>
      </div>
      <div className="mt-2 text-slate-300 text-xs">{point.summary}</div>
      {point.geocode_source === 'station_centroid' && (
        <div className="mt-1 text-amber-400 text-[10px]">Approximate location (station-level)</div>
      )}
    </div>
  );
}
