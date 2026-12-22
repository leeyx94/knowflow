export type Status = 'published' | 'draft' | 'archived'
export type KnowledgeDocument = {
  id: string; title: string; summary: string; category: string; tags: string[];
  status: Status; version: number; source: string; created_at: string; updated_at: string;
  content: string;
}
export type DocumentSummary = Omit<KnowledgeDocument, 'content'>
export type DocumentInput = Pick<KnowledgeDocument, 'title' | 'summary' | 'category' | 'tags' | 'content' | 'status'>
export type Stats = { total: number; published: number; draft: number; archived: number; categories: { name: string; count: number }[] }

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options, headers: { 'Content-Type': 'application/json', ...options?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const detail = body.detail
    if (Array.isArray(detail)) throw new Error(path === '/investigations'
      ? '请检查输入：问题为 2–300 字，日志最多 50000 字符；服务和请求编号仅支持字母、数字及 _ . : -。'
      : path === '/feedback'
      ? '请先选择评价，补充说明最多 1000 字。'
      : '请检查输入：标题至少 2 字、摘要至少 5 字、正文至少 20 字，标签最多 8 个。')
    throw new Error(typeof detail === 'string' ? detail : `请求失败（${response.status}），请确认后端已启动。`)
  }
  return response.json() as Promise<T>
}
