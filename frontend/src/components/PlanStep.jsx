import { useState } from 'react'
import { Card, H, Tag, Primary, Ghost, field, Download, Title, ghostCls } from './ui'
import { dl } from '../api'

export const OPS = {
  strip_whitespace: 'Trim spaces', convert_numeric: 'Convert to numeric', parse_dates: 'Parse dates', drop_duplicates: 'Remove duplicate rows',
  drop_column: 'Drop column', drop_rows_missing: 'Drop rows with missing values', fill_numeric_median: 'Fill missing (median)',
  fill_categorical_mode: 'Fill missing (most common)', cap_outliers_iqr: 'Cap outliers (IQR)',
}
const tone = { low: 'green', medium: 'amber', high: 'red' }
const Kpi = ({ v, l }) => <div className="min-w-[150px] flex-1 rounded-lg border border-line bg-white px-5 py-4"><div className="text-[13px] text-mute">{l}</div><div className="text-[28px] font-semibold leading-tight text-navy">{v}</div></div>

export default function PlanStep({ analysis, locked, onApprove, onBack }) {
  const { profile, plan } = analysis.data
  const steps = plan.cleaning_steps, ml = plan.ml, cols = profile.column_profiles.map((c) => c.name)
  const [on, setOn] = useState(() => new Set(steps.filter((s) => s.risk !== 'high').map((s) => s.id)))
  const [gone, setGone] = useState(new Set())
  const [custom, setCustom] = useState([])
  const [nop, setNop] = useState('fill_numeric_median')
  const [ncol, setNcol] = useState(cols[0])
  const [mlOn, setMlOn] = useState(ml.enabled)
  const [target, setTarget] = useState(ml.target || ml.targets[0] || '')
  const [models, setModels] = useState(new Set(ml.models))
  const flip = (set, setter, id) => { const n = new Set(set); n.has(id) ? n.delete(id) : n.add(id); setter(n) }
  const outliers = profile.column_profiles.reduce((a, c) => a + (c.outliers || 0), 0)
  const addCustom = () => {
    if (nop !== 'drop_duplicates' && !ncol) return
    const c = { op: nop, column: nop === 'drop_duplicates' ? null : ncol }
    if (!custom.some((x) => x.op === c.op && x.column === c.column)) setCustom([...custom, c])
  }
  const approve = () => onApprove({
    approved_ids: [...on].filter((id) => !gone.has(id)),
    custom_steps: custom.map((c) => ({ op: c.op, column: c.column })),
    ml: { enabled: mlOn, target: target || null, models: [...models] },
  })
  const needsTarget = mlOn && [...models].some((m) => m !== 'kmeans')
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5 p-8">
      <Title>Data overview and plan</Title>
      <div className="flex flex-wrap gap-5">
        <Kpi v={profile.rows.toLocaleString()} l="Rows" /><Kpi v={profile.columns} l="Columns" /><Kpi v={profile.total_missing.toLocaleString()} l="Missing cells" />
        <Kpi v={profile.duplicate_rows.toLocaleString()} l="Duplicate rows" /><Kpi v={outliers.toLocaleString()} l="Outliers" />
      </div>
      <div className="flex flex-col gap-5 lg:flex-row">
        <Card className="flex-1">
          <H>Operations</H>
          {steps.filter((s) => !gone.has(s.id)).map((s) => (
            <div key={s.id} className="flex items-center gap-3 border-b border-[#E8EDF4] py-2.5 text-sm">
              <input type="checkbox" className="h-[17px] w-[17px] accent-[#0B1F3A]" disabled={locked} checked={on.has(s.id)} onChange={() => flip(on, setOn, s.id)} aria-label={`${OPS[s.op]} ${s.column || ''}`} />
              <div className="min-w-0 flex-1"><div>{OPS[s.op]}{s.column && <> · <b>{s.column}</b></>}</div><div className="truncate text-xs text-mute" title={s.reason}>{s.reason}</div></div>
              <Tag tone={tone[s.risk]}>{s.risk}</Tag>
              <button className="text-lg text-mute disabled:opacity-30" disabled={locked} aria-label="Remove operation" onClick={() => setGone(new Set(gone).add(s.id))}>×</button>
            </div>
          ))}
          {custom.map((c, i) => (
            <div key={i} className="flex items-center gap-3 border-b border-[#E8EDF4] py-2.5 text-sm">
              <input type="checkbox" checked readOnly className="h-[17px] w-[17px] accent-[#0B1F3A]" aria-label={OPS[c.op]} />
              <div className="flex-1">{OPS[c.op]}{c.column && <> · <b>{c.column}</b></>}</div><Tag tone="blue">added</Tag>
              <button className="text-lg text-mute" aria-label="Remove added operation" disabled={locked} onClick={() => setCustom(custom.filter((_, k) => k !== i))}>×</button>
            </div>
          ))}
          {steps.length === 0 && custom.length === 0 && <p className="py-3 text-sm text-mute">No cleaning needed.</p>}
          <div className="mt-4 flex flex-wrap gap-2.5">
            <select className={`${field} w-auto flex-1`} aria-label="Operation" disabled={locked} value={nop} onChange={(e) => setNop(e.target.value)}>
              {Object.entries(OPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className={`${field} w-auto flex-1`} aria-label="Column" disabled={locked || nop === 'drop_duplicates'} value={ncol} onChange={(e) => setNcol(e.target.value)}>
              {cols.map((c) => <option key={c}>{c}</option>)}
            </select>
            <Ghost type="button" disabled={locked} onClick={addCustom}>Add</Ghost>
          </div>
        </Card>
        <Card className="lg:w-[420px]">
          <H>Machine learning models</H>
          <label className="mb-1 flex items-center gap-3 border-b border-[#E8EDF4] pb-2.5 text-sm font-semibold">
            <input type="checkbox" className="h-[17px] w-[17px] accent-[#0B1F3A]" disabled={locked} checked={mlOn} onChange={(e) => setMlOn(e.target.checked)} />Enable modelling
          </label>
          {ml.options.map((o) => (
            <label key={o.id} className={`flex items-center gap-3 border-b border-[#E8EDF4] py-2.5 text-sm ${!mlOn || !o.available ? 'opacity-50' : ''}`}>
              <input type="checkbox" className="h-[17px] w-[17px] accent-[#0B1F3A]" disabled={locked || !mlOn || !o.available} checked={models.has(o.id)} onChange={() => flip(models, setModels, o.id)} />
              <span className="flex-1">{o.label}</span>
              {!o.available ? <Tag tone="gray">unavailable</Tag> : o.recommended && <Tag tone="blue">recommended</Tag>}
            </label>
          ))}
          <label htmlFor="tg" className="mb-1.5 mt-4 block text-[13px] font-semibold">Target</label>
          <select id="tg" className={field} disabled={locked || !mlOn} value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">—</option>{ml.targets.map((t) => <option key={t}>{t}</option>)}
          </select>
          <p className="mt-3 text-xs text-mute">{ml.reason}</p>
        </Card>
      </div>
      <div className="flex items-center justify-between">
        <div className="flex gap-3">
          <Ghost onClick={onBack}>Back</Ghost>
          <a href={dl(analysis.id, 'preliminary_pdf')} className={ghostCls}><Download /> Download plan</a>
        </div>
        <Primary disabled={locked || (needsTarget && !target)} onClick={approve}>{locked ? 'Approved' : 'Approve and run'}</Primary>
      </div>
    </div>
  )
}
