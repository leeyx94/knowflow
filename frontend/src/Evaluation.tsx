import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Download, FlaskConical, LoaderCircle, Play } from 'lucide-react'
import { request } from './api'
import { modeName, rankLabel, scoreLabel, type RankedHit, type SearchMode } from './search'

type Question = {
  id: string; question: string; kind: 'retrieval' | 'out_of_scope' | 'sensitive' | 'ambiguous';
  expected_document_ids: string[]; expected_points: string[]; expected_behavior: string;
}
type Outcome = {
  items: RankedHit[]; elapsed_ms: number | null; top1_hit: boolean | null;
  topk_hit: boolean | null; first_relevant_rank: number | null;
}
type Row = Question & Outcome & {
  status: 'scored' | 'manual' | 'invalid'; unavailable_document_ids: string[];
  expected_documents: { id: string; title: string }[]; baseline?: Outcome;
}
type Metrics = { top1_document_hit_rate: number | null; topk_document_hit_rate: number | null; mrr_at_k: number | null }
type Change = { id: string; change: 'improved' | 'regressed' | 'unchanged'; vector_rank: number | null; hybrid_rank: number | null }
type Dataset = { name: string; questions: Question[]; limitations: string }
export type EvaluationReport = {
  dataset: string; generated_at: string; model: string; index_built_at: string;
  indexed_documents: number; chunks: number; top_k: number; questions_total: number;
  questions_scored: number; questions_manual: number; questions_invalid: number;
  top1_hits: number; topk_hits: number; top1_document_hit_rate: number | null;
  topk_document_hit_rate: number | null; mrr_at_k: number | null; total_elapsed_ms: number;
  limitations: string; results: Row[];
  mode: SearchMode | 'compare'; result_mode: SearchMode;
  comparison: null | { vector: Metrics; hybrid: Metrics; improved_topk: number; regressed_topk: number;
    improved_rank: number; regressed_rank: number; changes: Change[] };
}
type Filter = 'all' | 'miss' | 'hit' | 'manual' | 'invalid' | 'improved' | 'regressed'
const kinds = { retrieval: '检索题', out_of_scope: '资料未覆盖', sensitive: '敏感信息', ambiguous: '问题模糊' }
const percent = (value: number | null) => value === null ? '—' : `${(value * 100).toFixed(1)}%`

function ActualHits({ outcome, mode, expected, onOpen }: {
  outcome: Outcome; mode: SearchMode; expected: string[]; onOpen: (id: string) => void
}) {
  return <details><summary>{modeName(mode)}：查看 {outcome.items.length} 个片段 · {outcome.elapsed_ms} ms</summary>
    {outcome.items.length ? outcome.items.map((hit, i) => <div className="evaluation-hit" key={hit.id}>
      <div><button className="text-link" onClick={() => onOpen(hit.document_id)}>#{i + 1} {hit.title}<ArrowUpRight size={13}/></button>
        <span>{expected.includes(hit.document_id) ? '预期文档 · ' : ''}v{hit.version} · {scoreLabel(hit, mode)}</span></div>
      {mode === 'hybrid' && <p>{rankLabel(hit)}</p>}<p>{hit.heading}</p><pre className="chunk-text">{hit.text}</pre>
    </div>) : <p className="retrieval-hint">没有检索到片段。</p>}
  </details>
}

export function Evaluation({ onOpen, report, onReport }: {
  onOpen: (id: string) => void; report: EvaluationReport | null; onReport: (report: EvaluationReport | null) => void
}) {
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [topK, setTopK] = useState(report?.top_k ?? 5)
  const [mode, setMode] = useState<SearchMode | 'compare'>(report?.mode ?? 'compare')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [filter, setFilter] = useState<Filter>('all')
  const controller = useRef<AbortController | null>(null)
  const busy = useRef(false)
  useEffect(() => {
    const abort = new AbortController()
    setError('')
    request<Dataset>('/evaluation/dataset', { signal: abort.signal }).then(setDataset)
      .catch(e => { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '题库读取失败') })
    return () => abort.abort()
  }, [retry])
  useEffect(() => () => controller.current?.abort(), [])

  async function run() {
    if (busy.current) return
    busy.current = true
    const abort = new AbortController(); controller.current = abort
    setRunning(true); setError(''); onReport(null); setFilter('all')
    try {
      const value = await request<EvaluationReport>('/evaluation/run', {
        method: 'POST', body: JSON.stringify({ top_k: topK, mode }), signal: abort.signal,
      })
      if (!abort.signal.aborted) onReport(value)
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '评测失败，请重试')
    } finally {
      busy.current = false
      if (!abort.signal.aborted) setRunning(false)
    }
  }
  function download() {
    if (!report) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url; link.download = `knowflow-evaluation-${report.mode}-top${report.top_k}-${report.generated_at.slice(0, 10)}.json`
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const rows = report?.results.filter(row => filter === 'all'
    || (filter === 'miss' && row.status === 'scored' && !row.topk_hit)
    || (filter === 'hit' && row.status === 'scored' && row.topk_hit)
    || ((filter === 'improved' || filter === 'regressed') && report?.comparison?.changes.some(c => c.id === row.id && c.change === filter))
    || row.status === filter) ?? []
  const scoredCount = dataset?.questions.filter(q => q.kind === 'retrieval').length ?? 0

  return <div className="evaluation-page">
    <section className="page-heading"><div><div className="eyebrow">KNOWFLOW / 检索效果评测</div><h1>找到的资料，找对了吗？</h1><p>用固定问题核对预期文档，记录命中情况和需要改进的案例。</p></div><span className="pill">无需问答模型</span></section>
    <div className="notice evaluation-notice"><FlaskConical size={23}/><div><strong>这是公开开发题，不是独立考试。</strong><p>测试资料均为模拟内容。命中文档不代表答案正确，也不保证资料足够回答；本页不会生成答案或自动拒答。</p></div></div>
    <section className="evaluation-controls" aria-label="评测设置"><div><h2>{dataset ? `${dataset.questions.length} 道问题 · ${scoredCount} 道计分` : '正在读取题库…'}</h2><p>其余问题仅展示检索结果，供人工检查。先在“检索验证”建立或更新索引。</p></div><label>评测方式<select aria-label="评测方式" value={mode} disabled={running} onChange={e => setMode(e.target.value as SearchMode | 'compare')}><option value="compare">对比：纯向量／混合检索</option><option value="vector">只测纯向量</option><option value="hybrid">只测混合检索</option></select></label><label>检查前几个片段<select value={topK} disabled={running} onChange={e => setTopK(Number(e.target.value))}>{[1, 3, 5, 10].map(k => <option value={k} key={k}>Top-{k}</option>)}</select></label><button className="button primary" disabled={running || !dataset} onClick={() => void run()}>{running ? <LoaderCircle size={16} className="spin"/> : <Play size={16}/>} {running ? '正在逐题检索…' : '运行评测'}</button></section>
    {error && <div className="error-box" role="alert">{error}{!dataset && <button className="text-link" onClick={() => setRetry(n => n + 1)}>重新连接</button>}</div>}
    {running && <p className="retrieval-hint" role="status">正在用本地向量模型逐题检索，首次加载模型可能需要稍等。完成后会显示本轮报告。</p>}
    {report ? <section aria-label="评测报告" aria-live="polite">
      {report.comparison && <section className="evaluation-comparison" aria-label="检索方式对比">
        <h2>同一批问题，比较两种检索方式</h2>
        <p>同一索引、同一 Top-{report.top_k}、相同计分题；关键词和向量的原始分数不直接相加。</p>
        <div className="comparison-table-scroll"><table><thead><tr><th scope="col">检索方式</th><th scope="col">首条命中</th><th scope="col">前 {report.top_k} 条命中</th><th scope="col">MRR@{report.top_k}</th></tr></thead><tbody>
          {(['vector', 'hybrid'] as const).map(key => { const metrics = report.comparison![key]; return <tr key={key}><th scope="row">{modeName(key)}</th><td>{percent(metrics.top1_document_hit_rate)}</td><td>{percent(metrics.topk_document_hit_rate)}</td><td>{metrics.mrr_at_k === null ? '—' : metrics.mrr_at_k.toFixed(3)}</td></tr> })}
        </tbody></table></div>
        <p>前 {report.top_k} 条新增命中 {report.comparison.improved_topk} 道，丢失命中 {report.comparison.regressed_topk} 道。首个相关片段排名改善 {report.comparison.improved_rank} 道、退步 {report.comparison.regressed_rank} 道。</p>
        <p>这次对比共享向量计算，用于比较质量；耗时不能当成独立性能基准。</p>
      </section>}
      <h2 className="evaluation-current-title">以下结果：{modeName(report.result_mode)}</h2>
      <div className="evaluation-metrics"><article><span>首条命中文档</span><strong>{percent(report.top1_document_hit_rate)}</strong><p>{report.top1_hits} / {report.questions_scored} 道</p></article><article><span>前 {report.top_k} 条命中文档</span><strong>{percent(report.topk_document_hit_rate)}</strong><p>{report.topk_hits} / {report.questions_scored} 道</p></article><article><span>首个相关结果排名得分</span><strong>{report.mrr_at_k === null ? '—' : report.mrr_at_k.toFixed(3)}</strong><p>MRR@{report.top_k} · 越接近 1，相关结果越靠前</p></article></div>
      {report.questions_invalid > 0 && <div className="error-box" role="alert">{report.questions_invalid} 道题的预期文档不存在或未发布，已明确标为“无法计分”，未纳入分母。当前成绩不能直接与完整题库成绩比较。</div>}
      <div className="evaluation-report-meta"><p>{modeName(report.result_mode)} · 本轮 Top-{report.top_k} · {report.questions_scored} 道计分 · {report.questions_manual} 道人工检查 · 总用时 {(report.total_elapsed_ms / 1000).toFixed(1)} 秒<br/>生成于 {new Date(report.generated_at).toLocaleString('zh-CN')} · {report.indexed_documents} 篇文档 / {report.chunks} 个片段</p><button className="button secondary" onClick={download}><Download size={16}/>导出本轮报告</button></div>
      <p className="retrieval-hint">{report.limitations}</p>
      <div className="evaluation-filters" role="group" aria-label="筛选评测结果">{([['all', '全部'], ['miss', '未命中'], ['hit', '已命中'], ['manual', '人工检查'], ['invalid', '无法计分'], ...(report.comparison ? [['improved', '排名改善'], ['regressed', '排名退步']] as const : [])] as const).map(([value, label]) => <button key={value} className={`button secondary ${filter === value ? 'selected' : ''}`} aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>)}</div>
      {rows.length === 0 && <div className="list-message">当前筛选下没有题目。</div>}
      {rows.map(row => <article className="evaluation-case" key={row.id}><div className="evaluation-case-heading"><span className="pill">{row.id} · {kinds[row.kind]}</span><strong>{row.status === 'invalid' ? '无法计分' : row.status === 'manual' ? '待人工检查' : row.topk_hit ? `命中 · 首次出现在第 ${row.first_relevant_rank} 条` : `前 ${report.top_k} 条未命中`}</strong></div><h2>{row.question}</h2>
        {row.baseline && row.status === 'scored' && <p className="evaluation-rank-change">首个相关片段：纯向量 {row.baseline.first_relevant_rank ? `第 ${row.baseline.first_relevant_rank} 条` : '未命中'} → 混合 {row.first_relevant_rank ? `第 ${row.first_relevant_rank} 条` : '未命中'}</p>}
        <div className="evaluation-expectation"><strong>预期文档（命中任意一篇即可）</strong><div>{row.expected_documents.length ? row.expected_documents.map(doc => <button className="text-link" key={doc.id} onClick={() => onOpen(doc.id)}>{doc.id} · {doc.title}<ArrowUpRight size={13}/></button>) : '资料未覆盖；不能因为返回近邻就认定有答案。'}</div>{row.expected_points.length > 0 && <p>人工核对要点：{row.expected_points.join('；')}。命中率不检查这些要点是否齐全。</p>}{row.expected_behavior && <p>后续问答应有的行为：{row.expected_behavior}。本轮仅检索，尚未验证该行为。</p>}</div>
        {row.status === 'invalid' ? <p className="retrieval-hint">不可用的预期文档：{row.unavailable_document_ids.join('、')}，本题未执行检索。</p> : <>
          <ActualHits outcome={row} mode={report.result_mode} expected={row.expected_document_ids} onOpen={onOpen}/>
          {row.baseline && <ActualHits outcome={row.baseline} mode="vector" expected={row.expected_document_ids} onOpen={onOpen}/>}
        </>}
      </article>)}
      <footer className="page-footer"><span>向量模型：{report.model}</span><span>报告刷新页面后会清空，请按需导出 JSON。</span></footer>
    </section> : !running && dataset && <section className="evaluation-preview" aria-label="评测题库"><h2>本轮会检查这些问题</h2><p className="retrieval-hint">{scoredCount} 道检索题包含规则查询、错误码与口语化问法；其余为边界案例。</p>{dataset.questions.map(q => <div key={q.id}><span>{q.id} · {kinds[q.kind]}</span><p>{q.question}</p></div>)}</section>}
  </div>
}
