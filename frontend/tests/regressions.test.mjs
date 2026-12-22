import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright'

const dist = new URL('../dist/', import.meta.url)
let browser
before(async () => {
  browser = await chromium.launch({
    headless: true,
    ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {}),
  })
})
after(async () => { await browser?.close() })

async function fixture(options = {}) {
  const page = await browser.newPage()
  const document = {
    id: 'kb-001', title: '回归测试文档', summary: '这是用于页面回归检查的摘要', category: '问题排查',
    tags: [], status: 'published', version: 1, source: '模拟资料',
    created_at: '2026-12-22T00:00:00Z', updated_at: '2026-12-22T00:00:00Z',
    content: '## **处理**步骤\n\n这是足够长的模拟正文，验证编辑、检索反馈和文档跳转。\n\n'
      + '## 处理步骤\n\n第二个同名小节。\n\n## 处理步骤-1\n\n带后缀的小节。\n\n'
      + '[第一节](#处理步骤) [第二节](#%E5%A4%84%E7%90%86%E6%AD%A5%E9%AA%A4-1) '
      + '[第三节](#处理步骤-1-1) [其他文档](#doc=kb-002) [外部资料](https://example.com/)',
  }
  const other = { ...document, id: 'kb-002', title: '另一篇文档' }
  const calls = { saves: [], searches: [], feedback: [] }
  let notifySave, releaseSave
  const saveStarted = new Promise(resolve => { notifySave = resolve })
  const saveGate = new Promise(resolve => { releaseSave = resolve })
  await page.addInitScript(() => {
    window.sectionScrolls = []
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (...args) {
      window.sectionScrolls.push(this.id)
      return original.apply(this, args)
    }
  })
  await page.route('http://knowflow.test/**', async route => {
    const url = new URL(route.request().url())
    let value
    if (url.pathname.startsWith('/api/')) {
      if (url.pathname === '/api/health') value = { status: 'ok' }
      else if (url.pathname === '/api/stats') value = {
        total: 2, published: 2, draft: 0, archived: 0, categories: [{ name: '问题排查', count: 2 }],
      }
      else if (url.pathname === '/api/documents') value = { items: [document, other], total: 2 }
      else if (url.pathname === '/api/documents/kb-002') value = other
      else if (url.pathname === '/api/documents/kb-001') {
        if (route.request().method() === 'PUT') {
          const submitted = route.request().postDataJSON()
          calls.saves.push(submitted)
          notifySave()
          if (options.delaySave) await saveGate
          if (options.failFirstSave && calls.saves.length === 1) {
            return route.fulfill({ status: 503, json: { detail: '模拟保存失败，请重试。' } })
          }
          Object.assign(document, submitted, { version: document.version + 1 })
          delete document.expected_version
        }
        value = document
      }
      else if (url.pathname === '/api/retrieval/status') value = {
        state: 'ready', error: '', model: 'test', dimensions: 3, storage: 'test',
        published_documents: 2, indexed_documents: 2, pending_documents: 0,
        chunks: 2, built_at: '2026-12-22', compatible: true,
      }
      else if (url.pathname === '/api/retrieval/search') {
        const submitted = route.request().postDataJSON()
        calls.searches.push(submitted)
        value = {
          query: submitted.query, mode: submitted.mode, model: 'test', elapsed_ms: 1, notice: '模拟检索结果',
          search_id: '11111111-1111-4111-8111-111111111111',
          items: [{ id: 'chunk-1', document_id: document.id, title: document.title, category: document.category,
            version: 1, ordinal: 0, heading: '处理步骤', text: document.content, start: 0, end: 30, score: 1 }],
        }
      }
      else if (url.pathname === '/api/feedback') {
        const submitted = route.request().postDataJSON()
        calls.feedback.push(submitted)
        value = { ...submitted, id: 'feedback-1', search: {},
          created_at: document.created_at, updated_at: document.updated_at }
      }
      else return route.fulfill({ status: 404, json: { detail: `未模拟的接口：${url.pathname}` } })
      return route.fulfill({ json: value })
    }
    const filename = new URL(url.pathname === '/' ? 'index.html' : url.pathname.slice(1), dist)
    const body = await readFile(filename)
    await route.fulfill({ body, contentType: filename.pathname.endsWith('.js') ? 'text/javascript'
      : filename.pathname.endsWith('.css') ? 'text/css' : 'text/html' })
  })
  await page.goto('http://knowflow.test/#doc=kb-001')
  await page.getByRole('heading', { name: document.title, level: 2, exact: true }).waitFor()
  return { page, document, calls, saveStarted, releaseSave,
    close: async () => { releaseSave(); await page.close() } }
}

test('saving disables all editor fields and prevents duplicate submissions', async () => {
  const f = await fixture({ delaySave: true })
  try {
    await f.page.getByRole('button', { name: '编辑', exact: true }).click()
    await f.page.locator('input[name="title"]').fill('本次保存的标题')
    await f.page.getByRole('button', { name: '保存文档' }).click()
    await f.saveStarted
    for (const name of ['title', 'summary', 'category', 'status', 'tags', 'content']) {
      assert.equal(await f.page.locator(`dialog [name="${name}"]`).isDisabled(), true, name)
    }
    await f.page.locator('dialog form').dispatchEvent('submit')
    assert.equal(f.calls.saves.length, 1)
    f.releaseSave()
    await f.page.locator('dialog').waitFor({ state: 'detached' })
    assert.equal(f.document.title, '本次保存的标题')
  } finally { await f.close() }
})

test('a failed save preserves input, unlocks the form, and allows retry', async () => {
  const f = await fixture({ failFirstSave: true })
  try {
    await f.page.getByRole('button', { name: '编辑', exact: true }).click()
    await f.page.locator('input[name="title"]').fill('失败后仍保留的标题')
    await f.page.getByRole('button', { name: '保存文档' }).click()
    await f.page.getByRole('alert').waitFor()
    assert.equal(await f.page.locator('input[name="title"]').isEnabled(), true)
    assert.equal(await f.page.locator('input[name="title"]').inputValue(), '失败后仍保留的标题')
    await f.page.locator('input[name="title"]').fill('重试后保存的标题')
    await f.page.getByRole('button', { name: '保存文档' }).click()
    await f.page.locator('dialog').waitFor({ state: 'detached' })
    assert.equal(f.calls.saves.length, 2)
    assert.equal(f.document.title, '重试后保存的标题')
  } finally { await f.close() }
})

test('source navigation preserves search settings, results, and draft and saved feedback', async () => {
  const f = await fixture()
  try {
    const p = f.page
    await p.getByRole('button', { name: '检索验证' }).click()
    await p.getByLabel('你想查找什么？').fill('超时后怎么排查？')
    await p.getByLabel('检索方式', { exact: true }).selectOption('hybrid')
    await p.getByLabel('检索分类').selectOption('问题排查')
    await p.getByLabel('返回片段数量').selectOption('3')
    await p.getByRole('button', { name: '查找依据' }).click()
    await p.getByRole('button', { name: '没帮助', exact: true }).click()
    await p.getByLabel('补充说明（可选）').fill('核对原文后再提交这条反馈')
    async function visitSource() {
      await p.getByRole('button', { name: '查看原文', exact: true }).click()
      await p.getByRole('heading', { name: f.document.title, level: 2, exact: true }).waitFor()
      assert.equal(await p.getByRole('form', { name: '搜索反馈' }).count(), 0)
      await p.getByRole('button', { name: '检索验证' }).click()
    }
    await visitSource()
    assert.equal(await p.getByLabel('你想查找什么？').inputValue(), '超时后怎么排查？')
    assert.equal(await p.getByLabel('检索方式', { exact: true }).inputValue(), 'hybrid')
    assert.equal(await p.getByLabel('检索分类').inputValue(), '问题排查')
    assert.equal(await p.getByLabel('返回片段数量').inputValue(), '3')
    assert.equal(await p.getByRole('region', { name: '检索结果' }).count(), 1)
    assert.equal(await p.getByLabel('补充说明（可选）').inputValue(), '核对原文后再提交这条反馈')
    assert.equal(await p.getByRole('button', { name: '没帮助', exact: true }).getAttribute('aria-pressed'), 'true')
    await p.getByRole('button', { name: '提交反馈' }).click()
    await p.getByRole('status').filter({ hasText: '反馈已保存' }).waitFor()
    await visitSource()
    assert.equal(await p.getByRole('button', { name: '更新反馈' }).isDisabled(), true)
    await p.getByLabel('补充说明（可选）').fill('修改原来的反馈')
    await p.getByRole('button', { name: '更新反馈' }).click()
    await p.getByRole('status').filter({ hasText: '反馈已保存' }).waitFor()
    assert.equal(f.calls.searches.length, 1)
    assert.equal(f.calls.feedback.length, 2)
    assert.equal(f.calls.feedback[0].search_id, f.calls.feedback[1].search_id)
  } finally { await f.close() }
})

test('Chinese and duplicate heading links preserve the document and browser history', async () => {
  const f = await fixture()
  try {
    const p = f.page
    const ids = await p.locator('.markdown h2').evaluateAll(nodes => nodes.map(node => node.id))
    assert.deepEqual(ids, ['section-处理步骤', 'section-处理步骤-1', 'section-处理步骤-1-1'])
    for (const [label, section] of [['第一节', '处理步骤'], ['第二节', '处理步骤-1'], ['第三节', '处理步骤-1-1']]) {
      await p.getByRole('link', { name: label, exact: true }).click()
      await p.waitForFunction(s => new URLSearchParams(location.hash.slice(1)).get('section') === s, section)
      const params = new URLSearchParams(new URL(p.url()).hash.slice(1))
      await p.waitForFunction(s => window.sectionScrolls.includes(`section-${s}`), section)
      assert.equal(params.get('doc'), 'kb-001')
      assert.equal(await p.getByRole('region', { name: '文档详情' }).count(), 1)
    }
    await p.goBack()
    assert.equal(new URLSearchParams(new URL(p.url()).hash.slice(1)).get('section'), '处理步骤-1')
    await p.goForward()
    assert.equal(new URLSearchParams(new URL(p.url()).hash.slice(1)).get('section'), '处理步骤-1-1')
    await p.reload()
    await p.getByRole('link', { name: '第三节', exact: true }).waitFor()
    assert.equal(await p.getByRole('region', { name: '文档详情' }).count(), 1)
    assert.equal(await p.getByRole('link', { name: '外部资料' }).getAttribute('target'), '_blank')
    await p.getByRole('link', { name: '其他文档', exact: true }).click()
    await p.getByRole('heading', { name: '另一篇文档', level: 2, exact: true }).waitFor()
    assert.equal(new URLSearchParams(new URL(p.url()).hash.slice(1)).get('doc'), 'kb-002')
    await p.goBack()
    await p.getByRole('heading', { name: f.document.title, level: 2, exact: true }).waitFor()
  } finally { await f.close() }
})
