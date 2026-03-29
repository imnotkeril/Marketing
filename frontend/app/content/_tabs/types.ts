export type Source = {
  id: string;
  name: string;
  type: string;
  config?: Record<string, string>;
  last_fetched_at?: string | null;
  fetch_interval_minutes?: number;
  total_posts_fetched?: number;
};

export type FormatItem = { id: string; label: string };

export type Draft = {
  id: string;
  topic: string;
  format?: string | null;
  status: string;
  language?: string;
  tags?: string[] | null;
  body_preview?: string | null;
  has_video?: boolean;
  created_at?: string | null;
};

export type DraftDetail = {
  id: string;
  topic: string;
  format?: string | null;
  status: string;
  language?: string;
  tags?: string[] | null;
  body?: string | null;
  video_idea?: unknown;
  video_script?: string | null;
  video_format?: string | null;
  video_style?: string | null;
  video_duration_seconds?: number | null;
  created_at?: string | null;
};

export type RawPostRow = {
  id: string;
  source: string;
  source_id: string;
  content_source_id?: string | null;
  source_url?: string | null;
  preview: string;
  status: string;
  post_date?: string | null;
  category?: string | null;
};

export type StylePreset = {
  id: string;
  name: string;
  instructions: string;
  target_platform?: string | null;
  word_count_hint?: number | null;
  category?: string | null;
  created_at?: string;
};

export type CalEntry = {
  id: string;
  draft_id: string;
  platform: string;
  scheduled_at: string | null;
  status: string;
  notes?: string | null;
};

export interface ContentData {
  sources: Source[];
  formats: FormatItem[];
  drafts: Draft[];
  rawPosts: RawPostRow[];
  calendar: CalEntry[];
  stylePresets: StylePreset[];
}

export type SetMsg = (m: string | null) => void;
export type RefreshFn = () => Promise<void>;
