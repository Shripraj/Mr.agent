import { useEffect, useRef, useState } from 'react'
import { Tag, Primary } from './ui'
import * as api from '../api'

const SOURCES = ['Dataset profile', 'Cleaning log', 'Analysis results', 'Insights']

export default function ChatDrawer({ open, onClose, analysis }) {
  const ready = !!analysis?.data?.results
  const [msgs, setMsgs] = useState([])
  const [q, setQ] = useState('')
  const [src, setSrc] = useState(new Set(SOURCES))
  const [busy, setBusy] = useState(false)
  const end = useRef(null)
  useEffect(() => { setMsgs([]) }, [analysis?.id])
  useEffect(() => { end.current?.scrollIntoView?.({ behavior: 'smooth' }) }, [msgs, busy])
  const send = async () => {
    const question = q.trim(); if (!question || !ready) return
    setMsgs((m) => [...m, { who: 'u', text: question }]); setQ(''); setBusy(true)
    try { const r = await api.chat(analysis.id, question, [...src]); setMsgs((m) => [...m, { who: 'a', text: r.answer, sources: r.sources }]) }
    catch (e) { setMsgs((m) => [...m, { who: 'a', text: e.message, sources: [] }]) }
    finally { setBusy(false) }
  }
  const flip = (s) => { const n = new Set(src); n.has(s) ? n.delete(s) : n.add(s); setSrc(n) }
  return (
    <aside className={`fixed right-0 top-16 z-30 flex h-[calc(100vh-64px)] w-full max-w-[440px] flex-col border-l border-line bg-white shadow-lg transition-transform duration-300 ${open ? 'translate-x-0' : 'translate-x-full'}`} aria-hidden={!open} {...(open ? {} : { inert: '' })}>
      <div className="flex items-center justify-between border-b border-line px-5 py-3"><h2 className="font-semibold text-navy">Questions about this analysis</h2><button className="text-xl text-mute" aria-label="Close assistant" onClick={onClose}>×</button></div>
      <div className="flex flex-wrap gap-3 border-b border-line px-5 py-3 text-xs">
        {SOURCES.map((s) => <label key={s} className="flex items-center gap-1.5"><input type="checkbox" className="accent-[#0B1F3A]" checked={src.has(s)} onChange={() => flip(s)} />{s}</label>)}
      </div>
      <div className="flex flex-1 flex-col gap-4 overflow-y-auto bg-[#F5F6F8] p-5">
        {msgs.map((m, i) => (
          <div key={i} className={`flex flex-col gap-1.5 ${m.who === 'u' ? 'items-end' : 'items-start'}`}>
            <div className={`max-w-[92%] rounded-lg border border-line px-3.5 py-3 text-sm leading-relaxed ${m.who === 'u' ? 'bg-navy text-white' : 'bg-white'}`}>{m.text}</div>
            {m.sources?.length > 0 && <div className="flex flex-wrap gap-1.5">{m.sources.map((s, k) => <Tag key={k} tone="blue">{s.title.length > 28 ? s.title.slice(0, 28) + '…' : s.title}</Tag>)}</div>}
          </div>
        ))}
        {busy && <div className="text-xs text-mute" role="status">…</div>}
        <div ref={end} />
      </div>
      <div className="flex gap-2.5 border-t border-line p-4">
        <input className="w-full rounded-lg border border-[#C5D0DF] px-3 py-2.5 text-sm focus:border-navy focus:outline-none disabled:bg-slate-50" aria-label="Message" disabled={!ready}
          placeholder={ready ? 'Ask a question' : 'Available after the analysis runs'} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()} />
        <Primary disabled={!ready || busy || !q.trim()} onClick={send}>Send</Primary>
      </div>
    </aside>
  )
}
