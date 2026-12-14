import { useEffect, useState } from 'react'
import { ArrowUpRight, LoaderCircle, RefreshCw } from 'lucide-react'
import { request } from './api'
import type { FeedbackList } from './feedback'
import { modeName, rankLabel, scoreLabel } from './search'

type Filter = 'all' | 'helpful' | 'unhelpful'
const PAGE_SIZE = 20

export function FeedbackInbox({ onOpen }: { onOpen: (id: string) => void }) {
  const [filter, setFilter] = useState<Filter>('all')
  const [offset, setOffset] = useState(0)
  const [retry, setRetry] = useState(0)
  const [data, setData] = useState<FeedbackList | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const abort = new AbortController()
    setLoading(true); setError(''); setData(null)
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) })
    if (filter !== 'all') params.set('helpful', String(filter === 'helpful'))
    request<FeedbackList>(`/feedback?${params}`, { signal: abort.signal })
      .then(value => { if (!abort.signal.aborted) setData(value) })
      .catch(e => { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '无法读取反馈记录') })
      .finally(() => { if (!abort.signal.aborted) setLoading(false) })
    return () => abort.abort()
  }, [filter, offset, retry])

  return <div className="feedback-page">
    <section className="page-heading"><div><div className="eyebrow">KNOWFLOW / 搜索反馈</div><h1>从没解决的问题，改进知识。</h1><p>查看真实使用反馈，对照当时检索到的资料，找到下一步要改的地方。</p></div><button className="button secondary" disabled={loading} onClick={() => setRetry(n => n + 1)}><RefreshCw size={16}/>刷新记录</button></section>
    <section className="evaluation-metrics" aria-label="反馈统计"><article><span>全部反馈</span><strong>{data?.stats.total ?? '—'}</strong></article><article><span>有帮助</span><strong>{data?.stats.helpful ?? '—'}</strong></article><article><span>没帮助</span><strong>{data?.stats.unhelpful ?? '—'}</strong></article></section>
    <div className="evaluation-filters" role="group" aria-label="筛选反馈">{([['all', '全部'], ['helpful', '有帮助'], ['unhelpful', '没帮助']] as const).map(([value, label]) => <button key={value} className={`button secondary ${filter === value ? 'selected' : ''}`} aria-pressed={filter === value} onClick={() => { setFilter(value); setOffset(0) }}>{label}</button>)}</div>
    {loading ? <div className="list-message" role="status"><LoaderCircle className="spin" size={22}/>正在读取反馈…</div> : error ? <div className="error-box" role="alert">{error}<button className="text-link" onClick={() => setRetry(n => n + 1)}>重新连接</button></div> : data && <>
      <p className="retrieval-hint">当前筛选共 {data.total} 条。每次搜索最多保留一条反馈，修改后更新原记录。</p>
      {!data.items.length && <div className="list-message"><h2>还没有符合条件的反馈</h2><p>完成一次“检索验证”后，可以在结果下方选择评价并提交。</p></div>}
      {data.items.map(record => <article className="feedback-record" key={record.id}>
        <div className="feedback-record-heading"><span className="pill">{record.helpful ? '有帮助' : '没帮助'}</span><span>{new Date(record.updated_at).toLocaleString('zh-CN')}</span></div>
        <h2>{record.search.query}</h2><p className="feedback-record-meta">{modeName(record.search.mode)} · {record.search.category || '全部分类'} · Top-{record.search.top_k} · 返回 {record.search.items.length} 个片段</p>
        <p className="feedback-comment">{record.comment || '未填写补充说明。'}</p>
        <details><summary>查看当时的检索结果（{record.search.items.length} 个片段）</summary><p className="retrieval-hint">以下保留搜索时的片段和版本；“查看当前原文”会打开现在的文档。</p>
          {record.search.items.length ? record.search.items.map((hit, i) => <div className="evaluation-hit" key={hit.id}>
            <div><strong>#{i + 1} {hit.title}</strong><span>v{hit.version} · {scoreLabel(hit, record.search.mode)}</span></div>
            {record.search.mode === 'hybrid' && <p>{rankLabel(hit)}</p>}<p>{hit.heading}</p><pre className="chunk-text">{hit.text}</pre>
            <button className="text-link" onClick={() => onOpen(hit.document_id)}>查看当前原文<ArrowUpRight size={13}/></button>
          </div>) : <p className="retrieval-hint">这次搜索没有返回片段。</p>}
        </details>
      </article>)}
      <div className="feedback-pagination"><button className="button secondary" disabled={offset === 0} onClick={() => setOffset(n => Math.max(0, n - PAGE_SIZE))}>上一页</button><span>第 {Math.floor(offset / PAGE_SIZE) + 1} 页 / 共 {Math.max(1, Math.ceil(data.total / PAGE_SIZE))} 页</span><button className="button secondary" disabled={offset + PAGE_SIZE >= data.total} onClick={() => setOffset(n => n + PAGE_SIZE)}>下一页</button></div>
    </>}
  </div>
}
