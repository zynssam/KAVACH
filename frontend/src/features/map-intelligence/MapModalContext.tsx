import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import MapModal from './MapModal';
import type { FIRMapPoint } from './types';

interface MapModalContextValue {
  openMap: (points: FIRMapPoint[]) => void;
  closeMap: () => void;
}

const MapModalContext = createContext<MapModalContextValue | null>(null);

export function MapModalProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  const [points, setPoints] = useState<FIRMapPoint[]>([]);

  const openMap = useCallback((p: FIRMapPoint[]) => { setPoints(p); setIsOpen(true); }, []);
  const closeMap = useCallback(() => setIsOpen(false), []);

  return (
    <MapModalContext.Provider value={{ openMap, closeMap }}>
      {children}
      <MapModal isOpen={isOpen} onClose={closeMap} points={points} />
    </MapModalContext.Provider>
  );
}

export function useMapModal() {
  const ctx = useContext(MapModalContext);
  if (!ctx) throw new Error('useMapModal must be used within MapModalProvider');
  return ctx;
}
