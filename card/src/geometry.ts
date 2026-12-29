// Drawing and pointer logic of the antenna card: the formulas of the Nortif Node-RED widgets (dashboard/ui/geometry.mjs
// of @nortif/node-red-dashboard-2-rotator), themselves those of Nortif Control (Rose.tsx, map/views.ts, geo.ts).

import { type GeoPermissibleObjects, type GeoProjection, geoAzimuthalEquidistant, geoCircle } from 'd3-geo';

const RAD = Math.PI / 180;

/** An azimuth in 0-360. */
export const norm = (d: number): number => ((d % 360) + 360) % 360;

/** One decimal, as the card sends it. */
export const tenth = (v: number): number => Math.round(v * 10) / 10;

/** Point at azimuth `az` (clockwise from north) and radius `r` around (cx, cy), in SVG coordinates (y down). */
export function polarPoint(az: number, r: number, cx: number, cy: number): [number, number] {
  const a = norm(az) * RAD;
  return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
}

/** Azimuth under the pointer on a drawing centred at (cx, cy); null within `dead` units of the centre. */
export function azimuthAt(x: number, y: number, cx: number, cy: number, dead = 12): number | null {
  const dx = x - cx;
  const dy = y - cy;
  if (Math.hypot(dx, dy) < dead) return null;
  return tenth(norm(Math.atan2(dx, -dy) / RAD));
}

/** Elevation under the pointer on the gauge (0° to the right, counter-clockwise), clamped to 0-maxDeg. */
export function elevationAt(x: number, y: number, cx: number, cy: number, maxDeg: number, dead = 8): number | null {
  const dx = x - cx;
  const dy = cy - y;
  if (Math.hypot(dx, dy) < dead) return null;
  const deg = Math.atan2(Math.max(dy, 0), dx) / RAD;
  return tenth(Math.max(0, Math.min(maxDeg, deg)));
}

/** Point of the elevation gauge at elevation `deg` and radius `r` (0° right, 90° up, 180° left). */
export function elevationPoint(deg: number, r: number, cx: number, cy: number, maxDeg: number): [number, number] {
  const a = Math.max(0, Math.min(maxDeg, deg)) * RAD;
  return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
}

/** The Sun's subsolar point (low-precision almanac, about 0.01°). */
export function subsolarPoint(at: Date): { latitude: number; longitude: number } {
  const n = at.getTime() / 86_400_000 + 2440587.5 - 2451545.0;
  const L = (280.46 + 0.9856474 * n) % 360;
  const g = ((357.528 + 0.9856003 * n) % 360) * RAD;
  const lambda = (L + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD;
  const eps = (23.439 - 0.0000004 * n) * RAD;
  const decl = Math.asin(Math.sin(eps) * Math.sin(lambda));
  const ra = Math.atan2(Math.cos(eps) * Math.sin(lambda), Math.cos(lambda)) / RAD;
  const gmst = (((18.697374558 + 24.06570982441908 * n) % 24) + 24) % 24;
  const lon = ra - gmst * 15;
  return { latitude: decl / RAD, longitude: ((((lon + 180) % 360) + 360) % 360) - 180 };
}

/** The night side: a hemisphere centred on the antisolar point. */
export function nightPolygon(at: Date): GeoPermissibleObjects {
  const s = subsolarPoint(at);
  const lon = ((((s.longitude + 180 + 180) % 360) + 360) % 360) - 180;
  return geoCircle().center([lon, -s.latitude]).radius(90)();
}

/**
 * Azimuthal equidistant projection centred on the station, the whole Earth inside a circle of `size`/2 - `margin`
 * (the antipode on the edge): every great circle through the station is a straight line through the centre.
 */
export function polarProjection(
  centre: { latitude: number; longitude: number },
  size: number,
  margin: number,
): GeoProjection {
  const r = size / 2 - margin;
  return geoAzimuthalEquidistant()
    .rotate([-centre.longitude, -centre.latitude])
    .clipAngle(179.9)
    .scale(r / Math.PI)
    .translate([size / 2, size / 2])
    .precision(0.5);
}

export interface Palette {
  antenna: string;
  target: string;
  ring: string;
  grid: string;
  text: string;
  muted: string;
  land: string;
  sea: string;
  night: string;
  success: string;
  danger: string;
  onAction: string;
}

/** Brand colours (design tokens of the Nortif style guide) for a light or dark dashboard. */
export function palette(dark: boolean): Palette {
  return dark
    ? {
        antenna: '#01a0e9', // --nt-blue-500 (primary, dark)
        target: '#059679', // --nt-chart-3 (dark)
        ring: '#3e5471', // --nt-navy-600 (border strong, dark)
        grid: '#243e5f', // --nt-navy-700 (border, dark)
        text: '#f5f7fa', // --nt-gray-50 (text, dark)
        muted: '#a7abb1', // --nt-gray-400 (text muted, dark)
        land: '#042143', // --nt-navy-900 (surface, dark)
        sea: '#033861', // --nt-primary-subtle: 18% primary on surface (dark)
        night: 'rgba(0, 18, 44, 0.21)', // --nt-scrim (alpha 0.6) at fill-opacity 0.35
        success: '#4cd2ab', // --nt-success (dark)
        danger: '#f47b74', // --nt-danger (dark)
        onAction: '#00122c', // --nt-navy-950: text on success/danger (dark)
      }
    : {
        antenna: '#0476ad', // --nt-blue-600 (primary, light)
        target: '#11a889', // --nt-chart-3 (light)
        ring: '#c1c4c9', // --nt-gray-300 (border strong, light)
        grid: '#dde0e3', // --nt-gray-200 (border, light)
        text: '#042143', // --nt-navy-900 (text, light)
        muted: '#6c727a', // --nt-gray-600 (text muted, light)
        land: '#ffffff', // --nt-white (surface, light)
        sea: '#e1eff5', // --nt-primary-subtle: 12% primary on surface (light)
        night: 'rgba(0, 18, 44, 0.21)', // --nt-scrim (alpha 0.6) at fill-opacity 0.35
        success: '#047b60', // --nt-success (light)
        danger: '#c9302d', // --nt-danger (light)
        onAction: '#ffffff', // --nt-white: text on success/danger (light)
      };
}
