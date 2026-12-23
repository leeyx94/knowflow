import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUpRight, Download, LoaderCircle, Search } from 'lucide-react'
import { request } from './api'

type Input = { question: string; logs: string; environment: 'test' | 'production'; service: string; request_id: string }
type Example = Input & { name: string }
type KnowledgeHit = { evidence_id: string; document_id: string; title: string; version: number; heading: string; text: string }
type LogRow = { id: string; line: number; timestamp: string; request_id: string; environment: string; service: string;
  level: string; status_code: number | null; error_code: string; message: string }
type APIEvidence = { id: string; operation: string; data: Record<string, string | number | null> }
type AnswerLine = { text: string; evidence_ids: string[] }
type Report = {
  answer?: { method: string; status: string; confirmed: AnswerLine[]; unknowns: string[];
    next_steps: AnswerLine[]; questions: string[]; notice: string };
  id: string; generated_at: string; question: string; context: Omit<Input, 'question' | 'logs'>;
  candidate_request_ids: string[]; warnings: string[]; next_steps: string[]; notice: string;
  findings: { title: string; detail: string; evidence_ids: string[] }[];
  knowledge: { status: string; mode: string; notice: string; items: KnowledgeHit[] };
  logs: { items: LogRow[]; total_lines: number; unparsed_lines: number; unscoped_lines: number; excluded_lines: number };
  api: { status: string; notice: string; items: APIEvidence[] };
}
const initial: Input = { question: '', logs: '', environment: 'test', service: 'release-api', request_id: '' }
const environments = { test: '测试环境', production: '生产环境' }

export function Investigation({ active, onOpen }: { active: boolean; onOpen: (id: string) => void }) {
  const [input, setInput] = useState<Input>(initial)
  const [examples, setExamples] = useState<Example[]>([])
  const [exampleError, setExampleError] = useState('')
  const [exampleRetry, setExampleRetry] = useState(0)
  const [report, setReport] = useState<Report | null>(null)
  const [submitted, setSubmitted] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const busy = useRef(false)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => {
    if (!active || examples.length) return
    const abort = new AbortController()
    request<{ items: Example[] }>('/investigations/examples', { signal: abort.signal })
      .then(value => { if (!abort.signal.aborted) { setExamples(value.items); setExampleError('') } })
      .catch(() => { if (!abort.signal.aborted) setExampleError('演示案例暂时无法加载，你仍可以填写日志进行排查。') })
    return () => abort.abort()
  }, [active, examples.length, exampleRetry])
  useEffect(() => () => controller.current?.abort(), [])
  function update<K extends keyof Input>(key: K, value: Input[K]) {
    setInput(previous => ({ ...previous, [key]: value }))
  }
  async function run(event: FormEvent) {
    event.preventDefault()
    if (busy.current) return
    const abort = new AbortController(); controller.current = abort
    busy.current = true; setRunning(true); setError(''); setReport(null)
    try {
      const value = await request<Report>('/investigations', {
        method: 'POST', body: JSON.stringify(input), signal: abort.signal,
      })
      if (!abort.signal.aborted) { setReport(value); setSubmitted(JSON.stringify(input)) }
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '联合排查失败，请保留输入后重试。')
    } finally {
      busy.current = false
      if (!abort.signal.aborted) setRunning(false)
    }
  }
  function download() {
    if (!report) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url; link.download = `knowflow-investigation-${report.id}.json`; link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  function evidence(id: string) {
    window.document.getElementById(`investigation-${report?.id}-${id}`)?.scrollIntoView({ block: 'start' })
  }
  const evidenceId = (id: string) => `investigation-${report?.id}-${id}`

  return <div className="investigation-page">
    <section className="page-heading"><div><div className="eyebrow">KNOWFLOW / 联合排查</div><h1>把线索放在一起，核对问题。</h1><p>结合知识库、粘贴日志与模拟只读接口，逐条查看依据和还缺少的信息。</p></div><span className="pill">本地演示</span></section>
    <div className="notice"><Search size={22}/><div><strong>先从一个模拟案例开始</strong><p>接口只查询固定模拟数据，不连接真实系统。日志仅在本次请求中处理，请先脱敏再粘贴；报告保留在当前页面，刷新后清空。</p></div></div>
    <form className="investigation-form" aria-label="联合排查表单" onSubmit={run}>
      <fieldset disabled={running}>
        <legend>问题与现场信息</legend>
        <div className="investigation-examples">{examples.map(example => <button type="button" className="button secondary" key={example.request_id} onClick={() => {
          const { name: _name, ...value } = example
          setInput(value); setReport(null); setError('')
        }}>{example.name}</button>)}</div>
        {exampleError && <p role="alert">{exampleError}<button type="button" className="text-link" onClick={() => setExampleRetry(n => n + 1)}>重试加载案例</button></p>}
        <label>排查问题<textarea aria-label="排查问题" required minLength={2} maxLength={300} rows={2} value={input.question} onChange={e => update('question', e.target.value)} placeholder="例如：发布返回 504，可以直接重新发布吗？"/></label>
        <div className="investigation-context">
          <label>排查环境<select value={input.environment} onChange={e => update('environment', e.target.value as Input['environment'])}><option value="test">测试环境</option><option value="production">生产环境（暂无模拟记录）</option></select></label>
          <label>服务名称<input required maxLength={80} pattern="[a-zA-Z0-9][a-zA-Z0-9_.:\-]*" value={input.service} onChange={e => update('service', e.target.value)}/></label>
          <label>请求编号<input maxLength={80} pattern="[a-zA-Z0-9][a-zA-Z0-9_.:\-]*" value={input.request_id} onChange={e => update('request_id', e.target.value)} placeholder="留空时从日志中识别唯一编号"/></label>
        </div>
        <label>粘贴日志<textarea aria-label="粘贴日志" className="investigation-log-input" maxLength={50000} rows={7} value={input.logs} onChange={e => update('logs', e.target.value)} placeholder={'支持逐行 JSON 或 key=value。每行请保留 environment、service 和 request_id。\nenvironment=test service=release-api request_id=req-demo-timeout level=ERROR status_code=504 message="网关超时"'}/></label>
        <div className="investigation-submit"><span>{input.logs.length} / 50000 字符 · 按所选环境、服务和请求编号关联</span><button type="submit" className="button primary" disabled={running || input.question.trim().length < 2}>{running ? <LoaderCircle className="spin" size={16}/> : <Search size={16}/>} {running ? '正在核对线索…' : '开始联合排查'}</button></div>
      </fieldset>
    </form>
    {error && <div className="error-box" role="alert">{error}</div>}
    {report && <section className="investigation-report" aria-label="联合排查报告" aria-live="polite">
      <div className="page-heading"><div><h2>本轮排查结果</h2><p>{report.question}</p><p>{environments[report.context.environment]} · {report.context.service} · 请求：{report.context.request_id || '待补充'}</p></div><button className="button secondary" onClick={download}><Download size={16}/>导出报告</button></div>
      {submitted !== JSON.stringify(input) && <p className="retrieval-hint">输入已修改，下方仍是上一次结果；请重新排查以更新报告。</p>}
      <div className="investigation-overview"><div><strong>知识库检索</strong><span>{report.knowledge.status === 'unavailable' ? '暂不可用' : `${report.knowledge.items.length} 个候选片段`}</span></div><div><strong>日志分析</strong><span>{report.logs.items.length} 行符合所选范围</span></div><div><strong>模拟只读接口</strong><span>{report.api.status === 'found' ? `${report.api.items.length} 条状态记录` : report.api.status === 'needs_input' ? '需要请求编号' : report.api.status === 'unavailable' ? '暂不可用' : '未找到记录'}</span></div></div>
      {report.warnings.length > 0 && <div className="investigation-warnings"><h3>还需要核对</h3><ul>{report.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>{!report.context.request_id && report.candidate_request_ids.length > 1 && <p>可填写的请求编号：{report.candidate_request_ids.join('、')}</p>}</div>}
      {report.answer && <section className="investigation-findings" aria-label="带引用的排查回答"><h3>排查回答</h3><p>{({answered: '已形成有据回答', partial: '证据不完整', conflict: '证据存在冲突', needs_clarification: '需要补充信息'} as Record<string, string>)[report.answer.status]}</p>
        <h4>已确认事实</h4>{report.answer.confirmed.map((line, index) => <article key={index}><p>{line.text}</p>{line.evidence_ids.map(id => <button className="text-link" key={id} onClick={() => evidence(id)} aria-label={`回答引用 ${id}`}>[{id}]</button>)}</article>)}
        <h4>尚未确认</h4><ul>{report.answer.unknowns.map(text => <li key={text}>{text}</li>)}</ul>
        <h4>下一步核对</h4>{report.answer.next_steps.map((line, index) => <article key={index}><p style={{whiteSpace: 'pre-wrap'}}>{line.text}</p>{line.evidence_ids.map(id => <button className="text-link" key={id} onClick={() => evidence(id)} aria-label={`回答引用 ${id}`}>[{id}]</button>)}</article>)}
        {report.answer.questions.length > 0 && <><h4>请补充</h4><ul>{report.answer.questions.map(text => <li key={text}>{text}</li>)}</ul></>}
        <p className="retrieval-hint">{report.answer.notice}</p></section>}
      <section className="investigation-findings"><h3>证据归纳</h3>{report.findings.map(finding => <article key={finding.title}><h4>{finding.title}</h4><p>{finding.detail}</p><div>{finding.evidence_ids.map(id => <button key={id} className="text-link" onClick={() => evidence(id)} aria-label={`查看证据 ${id}`}>[{id}]</button>)}</div></article>)}<p className="retrieval-hint">规则归纳仅描述已观察到的证据，不是根因确认。</p></section>
      <section aria-label="知识库依据"><h3>知识库依据</h3><p className="retrieval-hint">{report.knowledge.notice}</p>{report.knowledge.items.length ? report.knowledge.items.map(hit => <article className="investigation-evidence" key={hit.evidence_id} id={evidenceId(hit.evidence_id)}><h4>[{hit.evidence_id}] {hit.title} · v{hit.version}</h4><p>{hit.heading}</p><pre className="chunk-text">{hit.text}</pre><button className="text-link" onClick={() => onOpen(hit.document_id)}>查看知识原文<ArrowUpRight size={14}/></button></article>) : <p>本轮没有知识片段可供核对，不能据此判断问题已有答案。</p>}</section>
      <section aria-label="日志依据"><h3>日志依据</h3><p className="retrieval-hint">按粘贴顺序展示，L 编号对应输入行号。缺少环境或服务的行不参与关联；不同请求不会合并为同一条故障证据。</p>{report.logs.items.length ? report.logs.items.map(row => <article className="investigation-evidence" key={row.id} id={evidenceId(row.id)}><h4>[{row.id}] {row.level} · HTTP {row.status_code ?? '—'} {row.error_code}</h4><p>{row.timestamp || '未提供时间'} · {row.request_id || '未提供有效请求编号'}</p><pre className="chunk-text">{row.message || '未提供消息正文'}</pre></article>) : <p>没有匹配的有效日志，请检查输入格式与筛选范围。</p>}</section>
      <section aria-label="模拟接口依据"><h3>模拟接口依据</h3><p className="retrieval-hint">{report.api.notice}</p>{report.api.items.map(item => <article className="investigation-evidence" key={item.id} id={evidenceId(item.id)}><h4>[{item.id}] {item.operation}</h4><pre className="chunk-text">{JSON.stringify(item.data, null, 2)}</pre></article>)}</section>
      <section className="investigation-findings"><h3>接下来怎么核对</h3><ol>{report.next_steps.map(step => <li key={step}>{step}</li>)}</ol></section>
      <p className="retrieval-hint">{report.notice}</p>
    </section>}
  </div>
}
