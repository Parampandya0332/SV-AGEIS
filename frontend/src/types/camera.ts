export interface Camera {
  id: string;
  name: string;
  location_lat: number | null;
  location_lon: number | null;
  location_name: string | null;
  source: string;
  is_active: boolean;
}

export interface CameraCreate {
  name: string;
  source: string;
  location_lat?: number | null;
  location_lon?: number | null;
  location_name?: string | null;
}
