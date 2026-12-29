// The parts of Home Assistant's frontend objects the card uses, and what the integration's websocket commands answer.

export interface HassEntity {
  state: string;
  attributes: Record<string, unknown>;
}

export interface Hass {
  states: Record<string, HassEntity | undefined>;
  language?: string;
  locale?: { language?: string };
  themes?: { darkMode?: boolean };
  callService(domain: string, service: string, data?: Record<string, unknown>): Promise<unknown>;
  callWS<T>(message: Record<string, unknown>): Promise<T>;
}

export interface CardConfig {
  type: string;
  device_id?: string;
  view?: 'globe' | 'rose';
  show_presets?: boolean;
  title?: string;
}

/** Answer of `nortif/drives`. */
export interface DriveListItem {
  device_id: string;
  name: string;
  station: string;
}

export interface RotatorInfo {
  ch: number;
  role: string | null;
  name: string | null;
  bidirectional: boolean;
  limits: { ccw_deg?: number; cw_deg?: number };
  entities: { position: string | null; state: string | null; target: string | null };
}

/** Answer of `nortif/drive`. */
export interface DriveInfo {
  device_id: string;
  name: string;
  station: {
    name: string;
    callsign: string | null;
    position: { latitude: number; longitude: number } | null;
  };
  rotators: RotatorInfo[];
  presets: { id: string; label: string }[];
  entities: { online: string | null; preset: string | null; stop: string | null };
}
