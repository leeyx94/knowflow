export type SearchMode = 'vector' | 'hybrid'
export type RankedHit = {
  id: string; document_id: string; title: string; heading: string; text: string;
  version: number; score: number; vector_rank?: number | null; keyword_rank?: number | null;
  vector_score?: number | null; keyword_score?: number | null;
}
export const modeName = (mode: SearchMode) => mode === 'hybrid' ? '混合检索' : '纯向量检索'
export const scoreLabel = (hit: RankedHit, mode: SearchMode) => mode === 'hybrid'
  ? `融合分 ${hit.score.toFixed(4)}` : `相似度 ${hit.score.toFixed(3)}`
export const rankLabel = (hit: RankedHit) => [
  hit.vector_rank ? `向量第 ${hit.vector_rank} 名` : '',
  hit.keyword_rank ? `关键词第 ${hit.keyword_rank} 名` : '',
].filter(Boolean).join(' · ')
