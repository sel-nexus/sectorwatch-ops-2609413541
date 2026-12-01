/** Public operator identity returned by the API. */
export interface Identity {
  id: string;
  email: string;
  name: string;
  role: string;
}

/** Authentication response shared by login and the session shell. */
export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: Identity;
}

/** Persisted incident snapshot and chronological notes. */
export interface Incident {
  id: number;
  code: string;
  station_code: string;
  subsystem: string;
  severity: string;
  summary: string;
  state: string;
  owner_id: string | null;
  owner_name: string | null;
  escalation: string;
  measured_value: number;
  threshold: number;
  unit: string;
  pass_start: string;
  pass_end: string;
  resolution: string | null;
  deleted: boolean;
  created_at: string;
  updated_at: string;
  notes: IncidentNote[];
}

export interface IncidentNote {
  id: string;
  operator_id: string;
  operator_name: string;
  text: string;
  created_at: string;
}

export interface IncidentPage {
  items: Incident[];
  total: number;
}

export interface Station {
  id: string; code: string; region: string; latitude: number; longitude: number;
  status: 'Nominal' | 'Maintenance' | 'Offline'; uplink_band: string; threshold: number;
  active: boolean; created_at: string; updated_at: string;
}

export interface AuditEvent {
  id: string; subject_type: string; subject_id: string; action: string;
  operator_id: string; operator_name: string; previous_value: string | null;
  new_value: string | null; created_at: string;
}

export interface Page<T> { items: T[]; total: number }
