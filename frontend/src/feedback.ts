import type { RankedHit, SearchMode } from './search'

export type FeedbackRecord = {
  id: string; search_id: string; helpful: boolean; comment: string;
  created_at: string; updated_at: string;
  search: {
    query: string; mode: SearchMode; category: string; top_k: number;
    model: string; elapsed_ms: number; items: RankedHit[];
  };
}
export type FeedbackList = {
  items: FeedbackRecord[]; total: number; limit: number; offset: number;
  stats: { total: number; helpful: number; unhelpful: number };
}
