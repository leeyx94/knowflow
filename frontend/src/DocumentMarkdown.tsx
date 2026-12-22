import { useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'

type HtmlNode = {
  type: string; tagName?: string; value?: string; children?: HtmlNode[];
  properties?: Record<string, unknown>;
}

function headingText(node: HtmlNode): string {
  return node.value ?? node.children?.map(headingText).join('') ?? ''
}

// Keep IDs deterministic across renders, including formatted and duplicate headings.
function headingAnchors() {
  return (tree: HtmlNode) => {
    const used = new Set<string>()
    function visit(node: HtmlNode) {
      if (node.tagName && /^h[1-6]$/.test(node.tagName)) {
        const base = headingText(node).trim().toLowerCase()
          .replace(/[^\p{L}\p{N}\p{M}\p{Pc}\p{Pd}\s]/gu, '').replace(/\s/g, '-')
        let slug = base
        for (let suffix = 1; used.has(slug); suffix++) slug = `${base}-${suffix}`
        used.add(slug)
        node.properties = { ...node.properties, id: `section-${slug}` }
      }
      node.children?.forEach(visit)
    }
    visit(tree)
  }
}

export function DocumentMarkdown({ documentId, content }: { documentId: string; content: string }) {
  const article = useRef<HTMLElement>(null)
  useEffect(() => {
    function scrollToSection() {
      const params = new URLSearchParams(window.location.hash.slice(1))
      const section = params.get('section')
      if (params.get('doc') === documentId && section !== null) {
        const heading = Array.from(article.current?.querySelectorAll('[id]') ?? [])
          .find(node => node.id === `section-${section}`)
        heading?.scrollIntoView({ block: 'start' })
      }
    }
    scrollToSection()
    window.addEventListener('hashchange', scrollToSection)
    return () => window.removeEventListener('hashchange', scrollToSection)
  }, [documentId, content])

  return <article ref={article} className="markdown"><ReactMarkdown rehypePlugins={[headingAnchors]} components={{
    a: ({ href, children }) => {
      let section: string | undefined
      let target = href
      if (href?.startsWith('#') && !href.startsWith('#doc=')) {
        section = href.slice(1)
        try { section = decodeURIComponent(section) } catch { /* Keep malformed escapes literal. */ }
        target = `#${new URLSearchParams({ doc: documentId, section })}`
      }
      return <a href={target} target={href?.startsWith('#') ? undefined : '_blank'} rel="noreferrer"
        onClick={() => {
          if (section !== undefined && window.location.hash === target) {
            Array.from(article.current?.querySelectorAll('[id]') ?? [])
              .find(node => node.id === `section-${section}`)?.scrollIntoView({ block: 'start' })
          }
        }}>{children}</a>
    },
  }}>{content}</ReactMarkdown></article>
}
