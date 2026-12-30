export interface Profile {
  id: string; name: string; user_ids: string[]; rooms_mode: "all" | "selected"; rooms: string[]; domains_mode: "all" | "selected"; domains: string[];
  deny_domains: string[]; deny_entities: string[]; allow_entities: string[]; elsewhere?: "always" | "empty" | "never"; people?: "room" | "presence" | "hidden"; security?: "shown" | "hidden";
}
export interface Config {
  profiles: Profile[]; default_profile_id: string | null; redirect_non_admins: boolean; dashboard_path: string; locations: Record<string, LocationSettings>;
  now_hidden: string[]; security_hidden: string[]; measures_source?: "home_structure" | "all"; hide_switches: boolean; shown_switches: string[]; essential_domains: string[];
  attached_mode: "manual" | "auto"; attached_rooms: Record<string, string[]>; whole_house: boolean;
  neighbours: Record<string, string[]>; count_walls: boolean; tabs: Tab[]; shared_activities?: SharedActivity[]; presence_check?: PresenceCheck;
}
export interface Catalog {
  users: { id: string; name: string; is_admin: boolean }[]; floors: { id: string; name: string; level: number | null }[];
  areas: { id: string; name: string; floor_id: string | null }[]; domains: string[]; entities: { entity_id: string; name: string; domain: string }[];
}
export interface View {
  profile: { id: string; name: string } | null;
  floors: { id: string; name: string | null; rooms: { id: string; name: string; entities: Record<string, { entity_id: string; name: string }[]> }[] }[];
  other: Record<string, { entity_id: string; name: string }[]>; whole_house?: boolean; people?: "room" | "presence" | "hidden";
  tabs?: { id: string; title: string; icon: string; view?: Record<string, unknown>; entities?: string[]; missing?: boolean }[];
  security?: SecurityGroups;
}

// ---- 0.2: location ----
export interface Device { id: string; name: string; room_entity: string | null; trackers: string[]; charging_entity: string | null }
export interface Activity {
  id: string; name: string; entity_id: string | null; op: "is" | "is_not"; values: string[]; area_id: string | null;
  confirm_entity: string | null; confirm_values: string[]; priority?: "always" | "until_move"; outage_seconds?: number;
}
export interface SharedActivity extends Activity { user_ids: string[]; owner_id?: string | null }
export interface PresenceCheck {
  enabled: boolean; source: "manual" | "home_structure"; hold_seconds: number; empty_minutes: number; entities: { entity_id: string; area_id: string | null }[];
}
export interface LocationSettings {
  mode: "none" | "calculated" | "entity"; entity_id: string | null; devices: Device[]; stable_seconds: number; stale_hours?: number; ignore_charging: boolean; use_usual_rooms: boolean;
  activities: Activity[];
  hints: { enabled: boolean; source: "home_structure" | "manual"; minutes: number; entities: { entity_id: string; area_id: string | null }[] };
}
export interface Location {
  state: "home" | "away" | "unknown"; area_id: string | null; area_name: string | null; zone: string | null; since: string | null; source: string | null;
  assumed_room: boolean; mode: string; usual_area_ids: string[]; home_structure: boolean; simulated?: boolean; activity?: boolean; hint?: boolean; probable?: boolean; to_check?: boolean;
}
export interface Now {
  location: Location | null; room: { id: string; name: string } | null; areas: Record<string, string>;
  entities: { entity_id: string; domain: string; area_id: string }[]; essential_domains?: string[];
  group?: string[]; adjacent?: string[]; floor?: string[]; elsewhere?: "always" | "empty" | "never";
  occupied?: string[]; presence?: Record<string, string>; measures?: Record<string, string[]>; main_of?: Record<string, string[]>;
}
export interface Pick { entity_id: string; name: string; device: string | null; platform: string | null }
export interface LocationCatalog {
  room_sources: Pick[]; trackers: Pick[]; charging: Pick[]; entity_sources: Pick[]; home_structure: boolean; entities: { entity_id: string; name: string }[];
  users: { id: string; name: string; person: string | null; proposal: LocationSettings; private_rooms: string[] }[];
}

export interface PersonLine {
  entity_id: string; name: string; picture: string | null; state: "home" | "away" | "unknown"; zone: string | null;
  area_name?: string | null; since?: string | null; source?: string | null; assumed_room?: boolean; activity?: boolean; hint?: boolean; probable?: boolean; to_check?: boolean;
}
export interface People { level: "room" | "presence" | "hidden"; people: PersonLine[]; }

export interface Tab {
  id: string; title: string; icon: string; source: "view" | "entities"; dashboard: string; view: string; entities: string[]; profiles: string[];
}

export type SecurityGroups = Partial<Record<"lock" | "alarm" | "opening" | "detector" | "camera", { entity_id: string; name: string; area: string }[]>>;
