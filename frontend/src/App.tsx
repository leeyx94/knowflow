import { useEffect, useRef, useState, type FormEvent } from 'react'
import { DocumentMarkdown } from './DocumentMarkdown'
import { Retrieval } from './Retrieval'
import { Investigation } from './Investigation'
import { FeedbackInbox } from './FeedbackInbox'
import { Evaluation, type EvaluationReport } from './Evaluation'
import { ArrowLeft, ArrowUpRight, BookOpen, Check, ChevronRight, CircleHelp, FlaskConical, FileText, MessageSquare, FolderOpen, GraduationCap, Layers, LoaderCircle, Pencil, Plus, Search, Sparkles, X } from 'lucide-react'
import { request, type DocumentInput, type DocumentSummary, type KnowledgeDocument, type Stats, type Status } from './api'

const statusNames: Record<Status, string> = { published: '已发布', draft: '草稿', archived: '已归档' }
const date = (value: string) => new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit' }).format(new Date(value))
const selectedFromHash = () => new URLSearchParams(window.location.hash.slice(1)).get('doc') ?? ''

function Editor({ value, categories, onClose, onSaved }: {
  value: KnowledgeDocument | null; categories: string[]; onClose: () => void; onSaved: (doc: KnowledgeDocument) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [saving, setSaving] = useState(false)
  const busy = useRef(false)
  const [error, setError] = useState('')
  useEffect(() => { dialog.current?.showModal() }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy.current) return
    const form = new FormData(event.currentTarget)
    const payload: DocumentInput = {
      title: String(form.get('title')).trim(), summary: String(form.get('summary')).trim(),
      category: String(form.get('category')).trim(), content: String(form.get('content')).trim(),
      status: form.get('status') as Status,
      tags: String(form.get('tags')).split(/[,，]/).map(x => x.trim()).filter(Boolean),
    }
    busy.current = true
    setError(''); setSaving(true)
    try {
      const doc = await request<KnowledgeDocument>(value ? `/documents/${value.id}` : '/documents', {
        method: value ? 'PUT' : 'POST',
        body: JSON.stringify(value ? { ...payload, expected_version: value.version } : payload),
      })
      onSaved(doc)
    } catch (error) { setError(error instanceof Error ? error.message : '保存失败，请重试。') }
    finally { busy.current = false; setSaving(false) }
  }
  return <dialog ref={dialog} className="editor-dialog" aria-labelledby="editor-title" onCancel={event => { event.preventDefault(); if (!saving) onClose() }}>
    <form onSubmit={submit}>
      <div className="dialog-heading"><div><span className="eyebrow">KNOWLEDGE EDITOR</span><h2 id="editor-title">{value ? '编辑知识文档' : '把经验写成知识'}</h2></div>
        <button type="button" className="icon-button" aria-label="关闭编辑器" disabled={saving} onClick={onClose}><X size={20} /></button></div>
      <label>文档标题<input name="title" disabled={saving} autoFocus required minLength={2} maxLength={100} defaultValue={value?.title} placeholder="例如：测试环境发布失败的处理方法" /></label>
      <label>内容摘要<textarea name="summary" disabled={saving} required minLength={5} maxLength={250} rows={2} defaultValue={value?.summary} placeholder="说明它能解决什么问题、适用于哪些情况。" /></label>
      <div className="form-row"><label>分类<input name="category" disabled={saving} required minLength={2} maxLength={30} list="categories" defaultValue={value?.category ?? '问题排查'} /><datalist id="categories">{categories.map(category => <option key={category} value={category} />)}</datalist></label>
        <label>状态<select name="status" disabled={saving} aria-label="文档状态" defaultValue={value?.status ?? 'published'}>{Object.entries(statusNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label></div>
      <label>标签<span className="field-hint">用逗号分隔，最多 8 个</span><input name="tags" disabled={saving} maxLength={250} defaultValue={value?.tags.join('，')} placeholder="发布，权限，排查" /></label>
      <label>正文<span className="field-hint">支持 Markdown，至少 20 字</span><textarea className="markdown-input" name="content" disabled={saving} required minLength={20} maxLength={100000} rows={10} defaultValue={value?.content ?? '## 适用范围\n\n\n## 问题现象\n\n\n## 处理步骤\n\n1. \n\n## 验证方式\n\n\n## 何时转人工\n'} /></label>
      {error && <div className="error-box" role="alert">{error}</div>}
      <div className="dialog-footer"><span>保存到本地知识库</span><button className="button secondary" type="button" disabled={saving} onClick={onClose}>取消</button><button className="button primary" disabled={saving}>{saving ? <LoaderCircle className="spin" size={16} /> : <Check size={16} />}{saving ? '正在保存' : '保存文档'}</button></div>
    </form>
  </dialog>
}

function Learning() {
  const steps = [
    ['页面怎样拿到数据？', '打开浏览器的网络面板，找到 /api/documents 请求。看一看返回的 JSON，找到标题和分类。', 'React 状态、fetch、HTTP GET'],
    ['后端怎样接住请求？', '打开接口说明，调用文档详情接口；把文档编号改成不存在的值，观察 404。', 'Python 函数、FastAPI 路由、路径参数'],
    ['输入为什么要校验？', '创建一篇文档，再在接口说明中发送只有空格的标题，观察 422。比较前端校验和后端校验。', 'Pydantic、请求体、HTTP POST'],
    ['数据为什么不会消失？', '修改一篇文档后刷新页面、重启后端。再用两个页面编辑同一篇文档，观察版本冲突。', 'SQLite、参数化 SQL、持久化、版本控制'],
  ]
  return <div className="learning-page"><div className="eyebrow">WEEK 01 / 从页面到数据库</div><h1>先走通一条真实链路。</h1><p className="lead">你已经会做前端。这周，把一次点击背后的请求、校验和数据存储串起来。</p>
    <div className="flow"><span>页面</span><ChevronRight size={16}/><span>接口</span><ChevronRight size={16}/><span>校验</span><ChevronRight size={16}/><span>数据库</span><ChevronRight size={16}/><span>页面更新</span></div>
    <div className="lesson-grid">{steps.map(([title, description, topics], index) => <article className="lesson" key={title}><span className="lesson-number">0{index + 1}</span><h2>{title}</h2><p>{description}</p><div className="lesson-topics">{topics}</div></article>)}</div>
    <div className="notice"><FlaskConical size={20}/><div><strong>新增：混合检索与效果对比</strong><p>先在“检索验证”切换纯向量与混合检索，再到“检索评测”运行同题对比。检查改善、退步及仍未命中的问题，并展开核对两种结果。</p></div></div><br/><div className="notice"><Search size={20}/><div><strong>第二周：从问题找到原文</strong><p>前往“检索验证”，建立索引 → 自然语言检索 → 查看片段 → 核对原文。学习分段、Embedding、余弦相似度、Top-K 与索引版本更新。</p></div></div><br/><div className="notice"><GraduationCap size={20}/><div><strong>本周验收</strong><p>独立新增一篇知识文档，能解释它如何从表单保存到数据库，再出现在列表中。</p></div><a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer" className="text-link">打开接口说明 <ArrowUpRight size={15}/></a></div>
  </div>
}

export default function App() {
  const [page, setPage] = useState<'knowledge' | 'learning' | 'retrieval' | 'evaluation' | 'feedback' | 'investigation'>('knowledge')
  const [evaluationReport, setEvaluationReport] = useState<EvaluationReport | null>(null)
  const [items, setItems] = useState<DocumentSummary[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')
  const [selected, setSelected] = useState(selectedFromHash)
  const [document, setDocument] = useState<KnowledgeDocument | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [online, setOnline] = useState<boolean | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [editor, setEditor] = useState<{ value: KnowledgeDocument | null } | null>(null)
  const [toast, setToast] = useState('')

  useEffect(() => {
    const listener = () => setSelected(selectedFromHash())
    window.addEventListener('hashchange', listener)
    return () => window.removeEventListener('hashchange', listener)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    const check = () => request('/health', { signal: controller.signal }).then(() => setOnline(true)).catch(() => { if (!controller.signal.aborted) setOnline(false) })
    void check()
    const interval = setInterval(check, 30000)
    return () => { controller.abort(); clearInterval(interval) }
  }, [refresh])
  useEffect(() => {
    const controller = new AbortController()
    request<Stats>('/stats', { signal: controller.signal }).then(setStats).catch(() => { if (!controller.signal.aborted) setStats(null) })
    return () => controller.abort()
  }, [refresh])
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setListError('')
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ q: query, category, ...(status ? { status } : {}) })
      request<{ items: DocumentSummary[] }>(`/documents?${params}`, { signal: controller.signal })
        .then(value => setItems(value.items))
        .catch(() => { if (!controller.signal.aborted) { setItems([]); setListError('暂时无法读取知识库。请确认后端正在运行，然后重试。') } })
        .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    }, 180)
    return () => { clearTimeout(timer); controller.abort() }
  }, [query, category, status, refresh])
  useEffect(() => {
    if (!selected) { setDocument(null); setDetailError(''); return }
    const controller = new AbortController()
    setDetailLoading(true); setDetailError(''); setDocument(null)
    request<KnowledgeDocument>(`/documents/${encodeURIComponent(selected)}`, { signal: controller.signal })
      .then(setDocument)
      .catch(error => { if (!controller.signal.aborted) setDetailError(error.message ?? '读取文档失败') })
      .finally(() => { if (!controller.signal.aborted) setDetailLoading(false) })
    return () => controller.abort()
  }, [selected, refresh])
  useEffect(() => { if (toast) { const timer = setTimeout(() => setToast(''), 3500); return () => clearTimeout(timer) } }, [toast])

  function select(id: string) { window.location.hash = id ? `doc=${encodeURIComponent(id)}` : '' }
  function saved(doc: KnowledgeDocument) {
    setEditor(null); setQuery(''); setCategory(''); setStatus(''); select(doc.id)
    setRefresh(value => value + 1); setToast(`已保存「${doc.title}」`)
  }
  const isFiltered = Boolean(query || category || status)

  return <div className="app-shell">
    <aside className="sidebar"><a className="brand" href="#" onClick={() => setPage('knowledge')}><span className="brand-mark"><Layers size={25}/></span><div>知序<span>让经验成为下一次的答案</span></div></a>
      <div className="workspace"><span className="workspace-icon">研</span><div>研发知识空间<small>个人学习项目</small></div><span className="workspace-dot"/></div>
      <div className="nav-label">工作台</div><nav aria-label="主导航">
        <button className={page === 'knowledge' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('knowledge')}><BookOpen size={18}/>知识文档<span className="nav-count">{stats?.total ?? '—'}</span></button>
        <button className={page === 'investigation' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('investigation')}><Search size={18}/>联合排查<ChevronRight size={15}/></button>
        <button className={page === 'retrieval' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('retrieval')}><Search size={18}/>检索验证<ChevronRight size={15}/></button>
        <button className={page === 'evaluation' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('evaluation')}><FlaskConical size={18}/>检索评测<ChevronRight size={15}/></button>
        <button className={page === 'feedback' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('feedback')}><MessageSquare size={18}/>反馈记录<ChevronRight size={15}/></button>
        <button className={page === 'learning' ? 'nav-item active' : 'nav-item'} onClick={() => setPage('learning')}><GraduationCap size={19}/>本周学习<ChevronRight size={15}/></button>
      </nav>
      <div className="next-card"><Sparkles size={20}/><strong>从知识库，到 AI 助手</strong><p>先让知识有序，再让回答有据。</p><div className="progress-track"><span/></div><small>第二阶段：知识检索</small><div className="next-step">下一步：带引用的 AI 回答</div></div>
      <div className="sidebar-bottom"><CircleHelp size={16}/><span>演示资料均为虚构</span></div>
    </aside>
    <div className="main-shell"><header className="topbar"><div className="breadcrumb">工作台<ChevronRight size={13}/><strong>{page === 'knowledge' ? '知识文档' : page === 'investigation' ? '联合排查' : page === 'retrieval' ? '检索验证' : page === 'evaluation' ? '检索评测' : page === 'feedback' ? '反馈记录' : '本周学习'}</strong></div><div className="connection"><span className={online ? 'dot online' : 'dot'}/>{online === null ? '正在连接' : online ? '本地服务已连接' : '服务未连接'}<span className="avatar">李</span></div></header>
      <main><div hidden={page !== 'investigation'}><Investigation active={page === 'investigation'} onOpen={id => { setPage('knowledge'); select(id) }}/></div><div hidden={page !== 'retrieval'}><Retrieval active={page === 'retrieval'} categories={stats?.categories.map(c => c.name) ?? []} onOpen={id => { setPage('knowledge'); select(id) }}/></div>{page === 'investigation' ? null : page === 'feedback' ? <FeedbackInbox onOpen={id => { setPage('knowledge'); select(id) }}/> : page === 'evaluation' ? <Evaluation report={evaluationReport} onReport={setEvaluationReport} onOpen={id => { setPage('knowledge'); select(id) }}/> : page === 'learning' ? <Learning/> : page === 'retrieval' ? null : <>
        <section className="page-heading"><div><div className="eyebrow">YOUR TEAM’S KNOWLEDGE, ORGANIZED</div><h1>把解决过的问题，留在这里。</h1><p>整理流程、记录排查，让每一份经验都能被再次找到。</p></div><button className="button primary" onClick={() => setEditor({ value: null })}><Plus size={17}/>新建文档</button></section>
        <section className="overview" aria-label="知识库统计"><div><span className="stat-icon blue"><FileText size={20}/></span><div><span>知识文档</span><strong>{stats?.total ?? '—'}<small>篇</small></strong></div></div><div><span className="stat-icon green"><Check size={20}/></span><div><span>已发布</span><strong>{stats?.published ?? '—'}<small>篇</small></strong></div></div><div><span className="stat-icon amber"><FolderOpen size={20}/></span><div><span>知识分类</span><strong>{stats?.categories.length ?? '—'}<small>类</small></strong></div></div><div className="overview-note"><span className="pill">第二周</span><p>知识检索已接入<br/><small>从“检索验证”查找依据</small></p></div></section>
        <div className="library-heading"><h2>知识文档<span>{loading ? '加载中' : `${items.length} 篇`}</span></h2><span className="subtle">文档修改后会自动保存新版本</span></div>
        <section className="toolbar" aria-label="搜索与筛选"><label className="search-field"><Search size={18}/><input aria-label="搜索知识文档" placeholder="搜索标题、摘要或正文…" value={query} maxLength={200} onChange={event => { setQuery(event.target.value); select('') }}/>{query && <button className="icon-button" aria-label="清空搜索" onClick={() => setQuery('')}><X size={15}/></button>}</label><select aria-label="筛选分类" value={category} onChange={event => { setCategory(event.target.value); select('') }}><option value="">全部分类</option>{stats?.categories.map(item => <option key={item.name} value={item.name}>{item.name}</option>)}</select><select aria-label="筛选状态" value={status} onChange={event => { setStatus(event.target.value); select('') }}><option value="">全部状态</option>{Object.entries(statusNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></section>
        <div className={`library-layout ${selected ? 'has-detail' : ''}`}>
          <section className="document-list" aria-label="文档列表" aria-busy={loading}>
            {loading ? <div className="list-message"><LoaderCircle className="spin" size={22}/>正在读取知识文档…</div> : listError ? <div className="list-message" role="alert"><CircleHelp size={25}/><p>{listError}</p><button className="button secondary" onClick={() => setRefresh(value => value + 1)}>重新连接</button></div> : !items.length ? <div className="list-message"><Search size={27}/><h3>这里还没有匹配的文档</h3><p>{isFiltered ? '试试其他关键词，或清除筛选。' : '先写下一个解决过的问题。'}</p><button className="button secondary" onClick={() => isFiltered ? (setQuery(''), setCategory(''), setStatus('')) : setEditor({ value: null })}>{isFiltered ? '清除筛选' : '新建文档'}</button></div> : items.map(item => <button key={item.id} className={`document-card ${selected === item.id ? 'selected' : ''}`} onClick={() => select(item.id)} aria-pressed={selected === item.id}><span className="document-icon"><FileText size={19}/></span><div className="document-info"><div className="document-title"><h3>{item.title}</h3><span className={`status status-${item.status}`}>{statusNames[item.status]}</span></div><p>{item.summary}</p><div className="document-meta"><span>{item.category}</span><span className="meta-divider"/><span>v{item.version}</span><span className="meta-divider"/><span>{date(item.updated_at)} 更新</span>{item.tags.slice(0, 2).map(tag => <span className="tag" key={tag}>{tag}</span>)}</div></div><ChevronRight className="card-arrow" size={16}/></button>)}
          </section>
          {selected ? <section className="reader" aria-label="文档详情"><div className="reader-top"><button className="text-link" onClick={() => select('')}><ArrowLeft size={15}/>返回列表</button><button className="button small secondary" disabled={!document || detailLoading} onClick={() => document && setEditor({ value: document })}><Pencil size={14}/>编辑</button></div>{detailLoading ? <div className="list-message"><LoaderCircle className="spin"/>正在打开文档…</div> : detailError ? <div className="list-message" role="alert"><p>{detailError}</p><button className="button secondary" onClick={() => setRefresh(value => value + 1)}>重试</button></div> : document && <><div className="reader-title"><span className="pill">{document.category}</span><h2>{document.title}</h2><p>{document.source} · v{document.version} · {date(document.updated_at)} 更新</p><span className={`status status-${document.status}`}>{statusNames[document.status]}</span></div><DocumentMarkdown documentId={document.id} content={document.content}/></>}</section> : <aside className="welcome-panel"><span className="welcome-symbol"><BookOpen size={32}/></span><span className="eyebrow">GOOD KNOWLEDGE STARTS HERE</span><h2>一份清楚的文档，<br/>少一次重复的提问。</h2><p>点击左侧文档，查看问题现象、处理步骤和验证方式。</p><div className="welcome-checks"><span><Check size={15}/>保留适用范围</span><span><Check size={15}/>写明处理步骤</span><span><Check size={15}/>给出验证方法</span></div><button className="text-link" onClick={() => setPage('learning')}>看看这周要学什么 <ArrowUpRight size={15}/></button></aside>}
        </div>
        <footer className="page-footer"><span>知序 · 研发平台知识助手</span><span>当前列表为关键词搜索 · 自然语言查找请前往“检索验证”</span></footer>
      </>}</main>
    </div>
    {editor && <Editor value={editor.value} categories={stats?.categories.map(item => item.name) ?? []} onClose={() => setEditor(null)} onSaved={saved}/>}
    {toast && <div className="toast" role="status"><Check size={17}/>{toast}</div>}
  </div>
}
