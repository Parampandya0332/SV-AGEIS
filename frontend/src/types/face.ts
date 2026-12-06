export interface KnownPerson {
  name: string;
  photo_count: number;
  files: string[];
}

export interface FaceSighting {
  camera_id: string;
  name: string;
  confidence: number;
  timestamp: string;
}

export interface KnownFacesResponse {
  available: boolean;
  folder_path: string;
  match_threshold: number;
  total_persons: number;
  persons: KnownPerson[];
  failed_files: Record<string, string>;
  sightings: FaceSighting[];
}

export interface AvailableVideo {
  name: string;
  filename: string;
  source: string;
  folder: string;
  size_mb: number;
}
