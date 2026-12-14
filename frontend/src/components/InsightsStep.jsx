import { useEffect, useState } from 'react'
import { Card, H, Tag, Primary, Ghost, field, Label, Title } from './ui'
import Chart from './Chart'
import * as api from '../api'

const FIELDS = [['answer', 'Answer'], ['insight', 'Insight'], ['recommendation', 'Recommendation']]

export default function InsightsStep({ analysis, onChange, onApprove, onBack }) {
  const d = analysis.data, id = analysis.id
  const locked = analysis.status !== 'awaiting_insights'
  const [draft, setDraft] = useState(d.narrative)
  const [dirty, setDirty] = useState(false)
  const [instruction, setInstruction] = useState('')
  const [msg, setMsg] = useState('')
  const [warn, setWarn] = useState([])
  const [busy, setBusy] = useState(false)
  const nv = (d.insight_versions || []).length
  useEffect(() => { setDraft(d.narrative); setDirty(false) }, [nv]) // eslint-disable-line
  const set = (i, f, v) => { setDraft((x) => ({ ...x, items: x.items.map((it, k) => (k === i ? { ...it, [f]: v } : it)) })); setDirty(true) }
  const run = async (fn) => { setBusy(true); setMsg(''); try { await fn() } catch (e) { setMsg(e.message) } finally { setBusy(false) } }
  const save = async () => { const r = await api.saveInsights(id, draft); onChange(r); setWarn(r.warnings || []); return r }
  const revise = () => run(async () => { const r = await api.reviseInsights(id, instruction); onChange(r); setMsg(r.revision.message); if (r.revision.changed) setInstruction('') })
  const restore = (v) => run(async () => { const r = await api.saveInsights(id, v.narrative); onChange(r); setWarn(r.warnings || []) })
  const approve = () => run(async () => { if (dirty) { const r = await save(); if ((r.warnings || []).length && !window.confirm('Some edited numbers do not match the computed results. Approve anyway?')) return } onApprove() })
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5 p-8">
      <Title>Insights</Title>
      <div className="flex flex-col gap-5 lg:flex-row">
        <div className="flex flex-1 flex-col gap-4">
          {draft.items.map((it, i) => {
            const r = d.results[i]
            return (
              <Card key={i}>
                <div className="mb-2 flex items-center gap-2"><Tag tone="blue">Q{i + 1}</Tag>{r.status !== 'ok' && <Tag tone="amber">insufficient data</Tag>}
                  <span className="text-[15px] font-semibold">{it.question}</span></div>
                {FIELDS.map(([f, l]) => (r.status !== 'ok' && f !== 'answer' ? null : (
                  <div key={f} className="mb-2"><Label htmlFor={`${f}${i}`}>{l}</Label>
                    <textarea id={`${f}${i}`} rows={f === 'answer' ? 3 : 2} disabled={locked} className={`${field} bg-[#FAFBFC]`} value={it[f]} onChange={(e) => set(i, f, e.target.value)} /></div>
                )))}
                {r.caveats.length > 0 && <p className="text-xs text-mute">Caveats: {r.caveats.join(' ')}</p>}
                {r.chart && <Chart figure={d.figures[r.chart.id]} height={260} />}
              </Card>
            )
          })}
        </div>
        <div className="flex flex-col gap-4 lg:w-[340px]">
          <Card>
            <H>Request changes</H>
            <Label htmlFor="rc">Describe the change</Label>
            <textarea id="rc" rows={4} disabled={locked} className={field} value={instruction} onChange={(e) => setInstruction(e.target.value)} placeholder="e.g. Make Q2 shorter" />
            <Primary className="mt-3 w-full" disabled={locked || busy || instruction.trim().length < 3} onClick={revise}>Apply changes</Primary>
            {msg && <p className="mt-3 text-xs text-mute" role="status">{msg}</p>}
            {warn.length > 0 && <div className="mt-3 rounded-lg bg-[#FFF1D6] p-3 text-xs text-[#8A5A00]">Numbers not found in the computed results:{warn.map((w, k) => <div key={k}>{w.question.slice(0, 40)} · {w.field}</div>)}</div>}
            {dirty && !locked && <Ghost className="mt-3 w-full" disabled={busy} onClick={() => run(save)}>Save edits</Ghost>}
          </Card>
          <Card>
            <H>Versions</H>
            {[...(d.insight_versions || [])].reverse().map((v, k) => (
              <div key={v.version} className="flex items-center gap-2 border-b border-[#E8EDF4] py-2 text-sm">
                <span>Version {v.version}</span><span className="text-xs text-mute">{({ initial: 'Original', edit: 'Edited', revision: 'Revised' })[v.source] || v.source}</span>
                {k === 0 ? <Tag tone="blue">current</Tag> : <button className="ml-auto text-xs font-semibold text-navy underline disabled:opacity-40" disabled={locked || busy} onClick={() => restore(v)}>Restore</button>}
              </div>
            ))}
          </Card>
        </div>
      </div>
      <div className="flex items-center justify-between">
        <Ghost onClick={onBack}>Back</Ghost>
        <Primary disabled={locked || busy} onClick={approve}>{locked ? 'Approved' : 'Approve insights'}</Primary>
      </div>
    </div>
  )
}
