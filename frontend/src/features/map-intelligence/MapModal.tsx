import CrimeMap from './CrimeMap';
import type { FIRMapPoint } from './types';

export default function MapModal({ isOpen, onClose, points }: { isOpen: boolean; onClose: () => void; points: FIRMapPoint[] }) {
  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-[2000] bg-black/70 flex items-center justify-center p-4">
      <div className="bg-slate-950 border border-slate-800 rounded-lg w-full h-full max-w-6xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
          <h2 className="text-slate-100 font-semibold text-sm">
            Crime Map — {points.length} case{points.length !== 1 ? 's' : ''}
          </h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-100 text-sm px-2 py-1" aria-label="Close map">✕</button>
        </div>
        <div className="flex-1 min-h-0">
          <CrimeMap points={points} height="100%" />
        </div>
      </div>
    </div>
  );
}
