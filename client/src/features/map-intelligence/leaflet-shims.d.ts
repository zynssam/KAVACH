import * as L from 'leaflet';

declare module 'leaflet.heat';
declare module 'react-leaflet-cluster';

// leaflet.heat isn't natively typed; declare the small slice of the API this
// project actually uses so callers get real type-checking instead of
// bypassing it entirely with @ts-ignore. Declaring this as an augmentation
// (via the `import` above) merges with @types/leaflet's existing
// declarations instead of replacing them.
declare module 'leaflet' {
  interface HeatLayerOptions {
    minOpacity?: number;
    maxZoom?: number;
    max?: number;
    radius?: number;
    blur?: number;
    gradient?: Record<number, string>;
  }

  type HeatLatLngTuple = [number, number, number?];

  interface HeatLayer extends L.Layer {
    setLatLngs(latlngs: HeatLatLngTuple[]): this;
    addLatLng(latlng: HeatLatLngTuple): this;
    setOptions(options: HeatLayerOptions): this;
    redraw(): this;
  }

  function heatLayer(latlngs: HeatLatLngTuple[], options?: HeatLayerOptions): HeatLayer;
}
