import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUpRight, Database, LoaderCircle, RefreshCw, Search } from 'lucide-react'
import { request } from './api'
import { SearchFeedback } from './SearchFeedback'
import { modeName, rankLabel, scoreLabel, type SearchMode } from './search'

type IndexStatus = {
  state: string; error: string; model: string; dimensions: number; storage: string;
  published_documents: number; indexed_documents: number; pending_documents: number;
  chunks: number; built_at: string | null; compatible: boolean;
}
type Hit = { id: string; document_id: string; title: string; category: string; version: number;
  ordinal: number; heading: string; text: string; start: number; end: number; score: number;
  vector_rank?: number | null; keyword_rank?: number | null }
type Result = { query: string; items: Hit[]; model: string; elapsed_ms: number; notice: string; mode: SearchMode; search_id: string }

export function Retrieval({ active, categories, onOpen }: { active: boolean; categories: string[]; onOpen: (id: string) => void }) {
  const [status, setStatus] = useState<IndexStatus | null>(null)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [topK, setTopK] = useState(5)
  const [mode, setMode] = useState<SearchMode>('vector')
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [statusError, setStatusError] = useState('')
  const [searching, setSearching] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [poll, setPoll] = useState(0)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => {
    if (!active) return
    const abort = new AbortController()
    async function load() {
      try {
        const value = await request<IndexStatus>('/retrieval/status', { signal: abort.signal })
        if (abort.signal.aborted) return
        setStatus(value); setStatusError(''); setIndexing(value.state === 'building')
      } catch (e) { if (!abort.signal.aborted) setStatusError(e instanceof Error ? e.message : '无法读取索引状态') }
    }
    void load()
    const timer = setInterval(() => void load(), 2000)
    return () => { abort.abort(); clearInterval(timer) }
  }, [poll, active])
  useEffect(() => () => controller.current?.abort(), [])
  async function build() {
    setError(''); setIndexing(true); setResult(null)
    controller.current?.abort(); setSearching(false)
    try { await request('/retrieval/index', { method: 'POST' }); setPoll(x => x + 1) }
    catch (e) { setError(e instanceof Error ? e.message : '建立索引失败'); setIndexing(false) }
  }
  async function search(event: FormEvent) {
    event.preventDefault(); controller.current?.abort()
    const abort = new AbortController(); controller.current = abort
    setSearching(true); setError(''); setResult(null)
    try {
      const value = await request<Result>('/retrieval/search', { method: 'POST', signal: abort.signal,
        body: JSON.stringify({ query: query.trim(), category, top_k: topK, mode }) })
      if (!abort.signal.aborted) setResult(value)
    } catch (e) { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '检索失败，请重试') }
    finally { if (!abort.signal.aborted) setSearching(false) }
  }
  return <div className="retrieval-page">
    <section className="page-heading"><div><div className="eyebrow">WEEK 02 / RETRIEVAL LAB</div><h1>先找到依据，再开始回答。</h1><p>用自己的话描述问题，检查知识库能找到哪些原文片段。</p></div><span className="pill">本地中文模型</span></section>
    <section className="index-panel" aria-label="检索索引状态"><Database size={24}/><div className="index-description"><h2>{indexing ? '正在建立索引…' : !status?.compatible ? '先为知识建立索引' : status.pending_documents ? '有文档需要更新索引' : '检索索引已就绪'}</h2><p>{status ? `${status.indexed_documents} / ${status.published_documents} 篇已发布文档 · ${status.chunks} 个有效片段` : '正在连接本地索引'}</p><small>{status?.storage ?? '正在读取存储状态'} · 仅检索当前版本的已发布文档</small></div><button className="button secondary" disabled={indexing || !status} onClick={() => void build()}>{indexing ? <LoaderCircle className="spin" size={16}/> : <RefreshCw size={16}/>} {indexing ? '正在处理' : status?.compatible ? '更新索引' : '建立索引'}</button></section>
    {statusError && <div className="error-box" role="alert">{statusError} <button className="text-link" onClick={() => setPoll(x => x + 1)}>重新连接</button></div>}
    {status?.error && <div className="error-box" role="alert">{status.error}</div>}
    {Boolean(status?.pending_documents) && status?.compatible && <p className="retrieval-hint">{status.pending_documents} 篇新增或修改的文档暂不参与检索，请点击“更新索引”。</p>}
    <form className="retrieval-form" onSubmit={search}>
      <label htmlFor="retrieval-query">你想查找什么？</label><textarea id="retrieval-query" value={query} onChange={e => setQuery(e.target.value)} minLength={2} maxLength={300} required rows={3} placeholder="例如：测试环境能用，但生产发布提示权限不足，应该怎么查？"/>
      <div className="retrieval-controls"><select aria-label="检索方式" value={mode} disabled={searching} onChange={e => { setMode(e.target.value as SearchMode); setResult(null) }}><option value="vector">纯向量检索</option><option value="hybrid">混合检索（关键词＋向量）</option></select><select aria-label="检索分类" value={category} onChange={e => setCategory(e.target.value)}><option value="">全部分类</option>{categories.map(c => <option key={c}>{c}</option>)}</select><select aria-label="返回片段数量" value={topK} onChange={e => setTopK(Number(e.target.value))}>{[3,5,10].map(k => <option key={k} value={k}>最多 {k} 个片段</option>)}</select><button className="button primary" disabled={searching || indexing || !status?.compatible || !query.trim()}>{searching ? <LoaderCircle className="spin" size={16}/> : <Search size={16}/>} {searching ? '正在检索' : '查找依据'}</button></div>
      <div className="example-queries"><span>试着问：</span>{['测试环境默认保留几天？', '收到 504 就表示任务没成功吗？'].map(q => <button type="button" key={q} onClick={() => { setQuery(q); setResult(null) }}>{q}</button>)}</div>
    </form>
    {error && <div className="error-box" role="alert">{error}</div>}
    {result ? <section aria-label="检索结果" aria-live="polite"><div className="retrieval-results-heading"><h2>找到 {result.items.length} 个候选片段</h2><span>{modeName(result.mode)} · {result.elapsed_ms} ms · 问题：{result.query}</span></div><p className="retrieval-hint">{result.notice}</p>{result.items.length ? result.items.map((hit, i) => <article className="retrieval-hit" key={hit.id}><div className="hit-heading"><span className="hit-rank">{String(i + 1).padStart(2, '0')}</span><div><h3>{hit.title}</h3><p>{hit.category} · v{hit.version} · 片段 {hit.ordinal + 1} · {hit.heading}</p></div><span className="score">{scoreLabel(hit, result.mode)}</span></div>{result.mode === 'hybrid' && <p className="retrieval-hint">{rankLabel(hit)}</p>}<pre className="chunk-text">{hit.text}</pre><div className="hit-footer"><span>原文字符 {hit.start + 1}–{hit.end}</span><button className="text-link" onClick={() => onOpen(hit.document_id)}>查看原文 <ArrowUpRight size={15}/></button></div></article>) : <div className="list-message">当前分类没有可检索片段。请检查筛选条件及索引状态。</div>}</section> : <div className="retrieval-empty"><Search size={26}/><h2>把“搜到”与“答对”分开验证。</h2><p>这里展示真实检索结果，不生成回答。即使出现候选片段，也可能与问题无关。</p></div>}
    {result && <SearchFeedback key={result.search_id} searchId={result.search_id} query={result.query}/>}
    <footer className="page-footer"><span>向量模型：{status?.model ?? '—'} · {status?.dimensions ?? '—'} 维</span><span>模型在本机运行，无需 API 密钥</span></footer>
  </div>
}
