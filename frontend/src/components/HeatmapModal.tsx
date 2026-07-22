import React, { useRef, useEffect, useState } from 'react';
import { X, Map, Layers, RefreshCw } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

interface HeatmapPoint {
  lat: number;
  lng: number;
  case_id: string;
  type: string;
  place: string;
  date: string;
}

interface HeatmapModalProps {
  isOpen: boolean;
  onClose: () => void;
  points: HeatmapPoint[];
  filtersDescription: string;
  /**
   * Input point shape. `"analytics"` matches the legacy
   * `/api/v1/analytics/heatmap` payload ({lat, lng, case_id, type, place, date}).
   * `"geo"` matches the richer `/api/geo/*` payload ({latitude, longitude,
   * case_id, crime_type, police_station, date, summary, geocode_source, ...})
   * and is normalized to the canvas-friendly shape internally.
   */
  shape?: 'analytics' | 'geo';
}

interface GeoMapPointLike {
  case_id: string;
  crime_type: string;
  police_station: string;
  date: string | null;
  status?: string | null;
  latitude: number;
  longitude: number;
  summary: string;
  geocode_source?: string;
}

const normalizeGeoPoint = (p: GeoMapPointLike): HeatmapPoint => ({
  lat: p.latitude,
  lng: p.longitude,
  case_id: p.case_id,
  type: p.crime_type,
  // Prefer the free-form summary line (e.g. "Robbery at Infornt of
  // Relince Tredres ... (Basavanagudi PS)") -- falls back to the
  // structured place/station combo if the backend didn't build one.
  place: p.summary || `${p.police_station} PS`,
  date: p.date || '',
});

export const HeatmapModal: React.FC<HeatmapModalProps> = ({
  isOpen,
  onClose,
  points,
  filtersDescription,
  shape = 'analytics',
}) => {
  // Normalize geo points once per render so the existing canvas code
  // never has to know about the two upstream shapes.
  const renderPoints: HeatmapPoint[] =
    shape === 'geo'
      ? (points as unknown as GeoMapPointLike[]).map(normalizeGeoPoint)
      : points;
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [hoveredPoint, setHoveredPoint] = useState<HeatmapPoint | null>(null);
  const [intensity, setIntensity] = useState<number>(0.6);
  const [radius, setRadius] = useState<number>(20);

  useEffect(() => {
    if (!isOpen || !canvasRef.current || renderPoints.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Reset Hover state
    setHoveredPoint(null);

    // Calculate dimensions
    const width = canvas.width;
    const height = canvas.height;

    // Get bounds
    let lats = renderPoints.map(p => p.lat);
    let lngs = renderPoints.map(p => p.lng);
    let minLat = Math.min(...lats);
    let maxLat = Math.max(...lats);
    let minLng = Math.min(...lngs);
    let maxLng = Math.max(...lngs);

    // Padding bounds so points don't clip the edges
    const latSpan = maxLat - minLat || 0.02;
    const lngSpan = maxLng - minLng || 0.02;
    minLat -= latSpan * 0.15;
    maxLat += latSpan * 0.15;
    minLng -= lngSpan * 0.15;
    maxLng += lngSpan * 0.15;

    const finalLatSpan = maxLat - minLat;
    const finalLngSpan = maxLng - minLng;

    // Drawing loop
    let animationFrameId: number;
    let pulseAngle = 0;

    const draw = () => {
      // Clear canvas
      ctx.clearRect(0, 0, width, height);

      // 1. Draw radar grid background
      ctx.strokeStyle = 'rgba(30, 41, 59, 0.5)';
      ctx.lineWidth = 1;

      // Draw grid lines
      const gridSize = 40;
      for (let x = 0; x < width; x += gridSize) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
        ctx.stroke();
      }
      for (let y = 0; y < height; y += gridSize) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }

      // Draw concentric radar circles in the center
      ctx.strokeStyle = 'rgba(71, 91, 176, 0.15)';
      ctx.beginPath();
      ctx.arc(width / 2, height / 2, Math.min(width, height) * 0.2, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(width / 2, height / 2, Math.min(width, height) * 0.4, 0, Math.PI * 2);
      ctx.stroke();

      // 2. Plot points and draw heatmap gradients
      // We first draw the dense gradient underlay
      ctx.globalCompositeOperation = 'screen';

      renderPoints.forEach(point => {
        // Map GPS to Canvas coordinates
        // Note: Latitude goes from South (bottom) to North (top), so we invert Y mapping
        const x = ((point.lng - minLng) / finalLngSpan) * width;
        const y = height - (((point.lat - minLat) / finalLatSpan) * height);

        // Heat gradient
        const gradient = ctx.createRadialGradient(x, y, 1, x, y, radius);
        gradient.addColorStop(0, `rgba(239, 68, 68, ${intensity})`);     // Solid red center
        gradient.addColorStop(0.3, `rgba(245, 158, 11, ${intensity * 0.5})`); // Amber
        gradient.addColorStop(1, 'rgba(245, 158, 11, 0)');                // Transparent

        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.fill();
      });

      // 3. Draw individual case indicator dots
      ctx.globalCompositeOperation = 'source-over';
      ctx.fillStyle = '#ffffff';

      renderPoints.forEach(point => {
        const x = ((point.lng - minLng) / finalLngSpan) * width;
        const y = height - (((point.lat - minLat) / finalLatSpan) * height);

        // Small indicator core
        ctx.beginPath();
        ctx.arc(x, y, 3, 0, Math.PI * 2);
        ctx.fill();

        // Pulsing outer ring
        ctx.strokeStyle = 'rgba(239, 68, 68, 0.4)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(x, y, 5 + Math.sin(pulseAngle) * 2, 0, Math.PI * 2);
        ctx.stroke();
      });

      pulseAngle += 0.05;
      animationFrameId = requestAnimationFrame(draw);
    };

    draw();

    // Mouse movement hover detection
    const handleMouseMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      const mouseX = ((e.clientX - rect.left) / rect.width) * width;
      const mouseY = ((e.clientY - rect.top) / rect.height) * height;

      let found: HeatmapPoint | null = null;
      // Search reversed to hover top points first
      for (let i = renderPoints.length - 1; i >= 0; i--) {
        const p = renderPoints[i];
        const px = ((p.lng - minLng) / finalLngSpan) * width;
        const py = height - (((p.lat - minLat) / finalLatSpan) * height);

        const dist = Math.hypot(mouseX - px, mouseY - py);
        if (dist <= 10) {
          found = p;
          break;
        }
      }
      setHoveredPoint(found);
    };

    canvas.addEventListener('mousemove', handleMouseMove);

    return () => {
      cancelAnimationFrame(animationFrameId);
      canvas.removeEventListener('mousemove', handleMouseMove);
    };
  }, [isOpen, renderPoints, intensity, radius]);

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md">
        <motion.div
          initial={{ opacity: 0, scale: 0.95, y: 15 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95, y: 15 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          className="relative flex flex-col w-full max-w-4xl bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-2xl h-[80vh]"
        >
          {/* Header */}
          <div className="flex items-center justify-between p-4 border-b border-slate-800 bg-slate-950/50">
            <div className="flex items-center space-x-3">
              <Map className="w-5 h-5 text-police-400" />
              <div>
                <h2 className="text-base font-bold text-slate-100 font-sans">Crime Hotspot Heatmap</h2>
                <p className="text-xs text-slate-400 font-sans mt-0.5 truncate max-w-lg">
                  Plotting {renderPoints.length} incident location(s) for: <span className="text-police-300 font-semibold">{filtersDescription}</span>
                </p>
              </div>
            </div>
            <button 
              onClick={onClose}
              className="p-1.5 rounded-lg border border-slate-800 hover:bg-slate-800/80 transition-colors text-slate-400 hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Canvas area */}
          <div className="relative flex-1 bg-slate-950/90 flex items-center justify-center overflow-hidden">
            {renderPoints.length === 0 ? (
              <div className="flex flex-col items-center justify-center text-slate-400 font-sans space-y-2">
                <Layers className="w-12 h-12 text-slate-800 animate-pulse" />
                <p className="text-sm font-semibold">No geographical coordinates available</p>
                <p className="text-xs text-slate-500">None of the matching cases contain GPS coordinates.</p>
              </div>
            ) : (
              <canvas 
                ref={canvasRef} 
                width={800} 
                height={500} 
                className="w-full h-full object-contain cursor-crosshair"
              />
            )}

            {/* Hover Tooltip Overlay */}
            {hoveredPoint && (
              <div 
                className="absolute top-4 left-4 p-3 bg-slate-900/95 border border-police-500/30 rounded-lg shadow-xl max-w-sm pointer-events-none font-sans z-10"
              >
                <div className="text-xs font-bold text-police-300 mb-1">{hoveredPoint.case_id}</div>
                <div className="text-xs font-semibold text-slate-100">{hoveredPoint.type}</div>
                <div className="text-[11px] text-slate-400 mt-1">📍 {hoveredPoint.place}</div>
                <div className="text-[10px] text-slate-500 mt-0.5">📅 Date: {hoveredPoint.date}</div>
                <div className="text-[9px] text-slate-600 mt-1 font-mono">
                  Coordinates: {hoveredPoint.lat.toFixed(5)}, {hoveredPoint.lng.toFixed(5)}
                </div>
              </div>
            )}

            {/* Canvas Info Legend */}
            {renderPoints.length > 0 && (
              <div className="absolute bottom-4 left-4 p-2 rounded-lg bg-slate-900/80 border border-slate-800 text-[10px] text-slate-400 font-mono space-y-1">
                <div className="flex items-center space-x-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 inline-block"></span>
                  <span>High Density Heat (High Frequency)</span>
                </div>
                <div className="flex items-center space-x-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block"></span>
                  <span>Medium Density Heat</span>
                </div>
                <div className="flex items-center space-x-1.5">
                  <span className="w-1.5 h-1.5 rounded-full bg-white border border-red-500 inline-block"></span>
                  <span>Individual Crime Case Location</span>
                </div>
              </div>
            )}
          </div>

          {/* Controls Footer */}
          <div className="flex items-center justify-between p-4 border-t border-slate-800 bg-slate-900/50 text-xs font-sans">
            <div className="flex items-center space-x-6">
              <div className="flex items-center space-x-2">
                <span className="text-slate-400">Radius:</span>
                <input 
                  type="range" 
                  min={10} 
                  max={40} 
                  value={radius} 
                  onChange={(e) => setRadius(Number(e.target.value))}
                  className="w-24 accent-police-500" 
                />
                <span className="text-slate-300 font-semibold">{radius}px</span>
              </div>
              <div className="flex items-center space-x-2">
                <span className="text-slate-400">Intensity:</span>
                <input 
                  type="range" 
                  min={0.1} 
                  max={1.0} 
                  step={0.1}
                  value={intensity} 
                  onChange={(e) => setIntensity(Number(e.target.value))}
                  className="w-24 accent-police-500" 
                />
                <span className="text-slate-300 font-semibold">{(intensity * 100).toFixed(0)}%</span>
              </div>
            </div>
            <div className="text-slate-400 italic">
              * Move cursor over white dots to view Case Details
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
};
