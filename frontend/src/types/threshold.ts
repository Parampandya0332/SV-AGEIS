export interface ThresholdConfig {
  id: number;
  camera_id: string;
  time_bucket: string;
  person_count_warn: number;
  person_count_danger: number;
  brightness_warn: number;
  violence_threshold: number;
  fall_threshold: number;
  harassment_threshold?: number;
}

export interface ThresholdConfigUpdate {
  time_bucket?: string;
  person_count_warn?: number;
  person_count_danger?: number;
  brightness_warn?: number;
  violence_threshold?: number;
  fall_threshold?: number;
  harassment_threshold?: number;
}
