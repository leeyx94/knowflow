import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Check, LoaderCircle, ThumbsDown, ThumbsUp } from 'lucide-react'
import { request } from './api'
import type { FeedbackRecord } from './feedback'

export function SearchFeedback({ searchId, query }: { searchId: string; query: string }) {
  const [helpful, setHelpful] = useState<boolean | null>(null)
  const [comment, setComment] = useState('')
  const [saved, setSaved] = useState<FeedbackRecord | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const busy = useRef(false)
  const dirty = helpful !== null && (!saved || helpful !== saved.helpful || comment.trim() !== saved.comment)
  useEffect(() => () => controller.current?.abort(), [])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy.current || helpful === null || !dirty) return
    const abort = new AbortController(); controller.current = abort
    busy.current = true; setSaving(true); setError('')
    try {
      const value = await request<FeedbackRecord>('/feedback', {
        method: 'POST', signal: abort.signal,
        body: JSON.stringify({ search_id: searchId, helpful, comment: comment.trim() }),
      })
      if (!abort.signal.aborted) { setSaved(value); setComment(value.comment) }
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '反馈未保存，请重试。')
    } finally {
      busy.current = false
      if (!abort.signal.aborted) setSaving(false)
    }
  }

  return <form className="search-feedback" aria-label="搜索反馈" onSubmit={submit}>
    <fieldset disabled={saving}><legend>这些资料对你有帮助吗？</legend>
      <p className="feedback-query">评价本次搜索：{query}</p>
      <div className="feedback-choices"><button type="button" className={`button secondary ${helpful === true ? 'selected' : ''}`} aria-pressed={helpful === true} onClick={() => setHelpful(true)}><ThumbsUp size={16}/>有帮助</button><button type="button" className={`button secondary ${helpful === false ? 'selected' : ''}`} aria-pressed={helpful === false} onClick={() => setHelpful(false)}><ThumbsDown size={16}/>没帮助</button></div>
      <label htmlFor="feedback-comment">补充说明（可选）</label>
      <textarea id="feedback-comment" value={comment} onChange={e => setComment(e.target.value)} rows={3} maxLength={1000} placeholder="例如：资料没有覆盖问题、处理步骤不完整，或找到的文档已经过时。"/>
      <div className="feedback-submit"><span>{comment.length} / 1000 字 · 可在“反馈记录”查看</span><button className="button primary" disabled={saving || !dirty} type="submit">{saving ? <LoaderCircle className="spin" size={16}/> : <Check size={16}/>} {saving ? '正在保存…' : saved ? '更新反馈' : '提交反馈'}</button></div>
    </fieldset>
    {error && <div className="error-box" role="alert">{error}</div>}
    {saved && !dirty && <p className="feedback-success" role="status"><Check size={16}/>反馈已保存：{saved.helpful ? '有帮助' : '没帮助'}。你可以继续修改后更新。</p>}
  </form>
}
