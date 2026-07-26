import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import MapModal from './MapModal';
import type { FIRMapPoint } from './types';

interface MapModalContextValue {
  // `heatmap` opens the same real Leaflet map used everywhere else, just
  // starting on its built-in heatmap layer instead of individual markers --
  // this is the one true map/heatmap surface for the whole app.
  openMap: (points: FIRMapPoint[], options?: { heatmap?: boolean }) => void;
  closeMap: () => void;
  setMapLoading: (loading: boolean) => void;
  setMapError: (error: string | null) => void;
}

const MapModalContext = createContext<MapModalContextValue | null>(null);

export function MapModalProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  const [points, setPoints] = useState<FIRMapPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [initialHeatmap, setInitialHeatmap] = useState(false);

  const openMap = useCallback((p: FIRMapPoint[], options?: { heatmap?: boolean }) => {
    setPoints(p);
    setError(null);
    setInitialHeatmap(!!options?.heatmap);
    setIsOpen(true);
  }, []);
  const closeMap = useCallback(() => setIsOpen(false), []);

  return (
    <MapModalContext.Provider value={{ openMap, closeMap, setMapLoading: setLoading, setMapError: setError }}>
      {children}
      <MapModal
        isOpen={isOpen}
        onClose={closeMap}
        points={points}
        loading={loading}
        error={error}
        initialHeatmap={initialHeatmap}
      />
    </MapModalContext.Provider>
  );
}

export function useMapModal() {
  const ctx = useContext(MapModalContext);
  if (!ctx) throw new Error('useMapModal must be used within MapModalProvider');
  return ctx;
}
