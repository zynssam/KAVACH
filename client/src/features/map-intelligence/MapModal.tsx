import { useEffect, useRef } from 'react';
import CrimeMap from './CrimeMap';
import type { FIRMapPoint } from './types';

export default function MapModal({
  isOpen, onClose, points, loading = false, error = null, initialHeatmap = false,
}: {
  isOpen: boolean;
  onClose: () => void;
  points: FIRMapPoint[];
  loading?: boolean;
  error?: string | null;
  initialHeatmap?: boolean;
}) {
  const modalRef = useRef<HTMLDivElement>(null);

  // Keyboard accessibility: Escape closes the modal, and focus moves into
  // the modal on open and is restored to the trigger element on close
  // (bug #29).
  useEffect(() => {
    if (!isOpen) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    modalRef.current?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previouslyFocused?.focus();
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-[2000] bg-black/70 flex items-center justify-center p-4">
      <div
        ref={modalRef}
        role="dialog"
        aria-modal="true"
        aria-label="Crime map"
        tabIndex={-1}
        className="bg-slate-950 border border-slate-800 rounded-lg w-full h-full max-w-6xl max-h-[90vh] flex flex-col overflow-hidden outline-none"
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
          <h2 className="text-slate-100 font-semibold text-sm">
            Crime Map — {points.length} case{points.length !== 1 ? 's' : ''}
          </h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-100 text-sm px-2 py-1" aria-label="Close map">✕</button>
        </div>
        {error && (
          <div className="px-4 py-2 bg-red-950 border-b border-red-900 text-red-200 text-xs" role="alert">
            Failed to load map data: {error}
          </div>
        )}
        <div className="flex-1 min-h-0 relative">
          {loading && (
            <div className="absolute inset-0 z-[1500] flex items-center justify-center bg-slate-950/60">
              <span className="text-slate-200 text-sm">Loading map data…</span>
            </div>
          )}
          <CrimeMap points={points} height="100%" initialHeatmap={initialHeatmap} />
        </div>
      </div>
    </div>
  );
}
