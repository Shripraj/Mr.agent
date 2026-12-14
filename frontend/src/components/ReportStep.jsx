import { useState } from 'react'
import { Card, H, Tag, Primary, Ghost, field, Label, Download, Title, ghostCls } from './ui'
import * as api from '../api'

const FILES = [['final_pdf', 'Final report (PDF)'], ['cleaned_csv', 'Cleaned data (CSV)'], ['cleaned_xlsx', 'Cleaned data (Excel)'], ['charts_zip', 'Charts (ZIP)'], ['preliminary_pdf', 'Preliminary report (PDF)']]
const FORMATS = { package: { label: 'Full package (ZIP)', kind: 'package', ext: 'zip', mime: 'application/zip', desc: 'ZIP archive' }, pdf: { label: 'Report only (PDF)', kind: 'final_pdf', ext: 'pdf', mime: 'application/pdf', desc: 'PDF document' } }

// Opens the system "Save as" dialog where supported (Chrome/Edge); otherwise downloads to the browser's folder.
export async function saveToComputer(url, fileName, fmt) {
  const res = await fetch(url)
  if (!res.ok) throw new Error('Could not prepare the file.')
  const blob = await res.blob()
  if (window.showSaveFilePicker) {
    try {
      const h = await window.showSaveFilePicker({ suggestedName: fileName, types: [{ description: fmt.desc, accept: { [fmt.mime]: ['.' + fmt.ext] } }] })
      const w = await h.createWritable(); await w.write(blob); await w.close()
      return `Saved as ${h.name}`
    } catch (e) { if (e.name === 'AbortError') return null; throw e }
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = fileName; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
  return `Downloaded as ${fileName}`
}

export default function ReportStep({ analysis, onChange, onBack, onNew }) {
  const [name, setName] = useState(analysis.data.saved_name || 'Analysis report')
  const [fmt, setFmt] = useState('package')
  const [msg, setMsg] = useState({ text: '', ok: true })
  const [busy, setBusy] = useState(false)
  const save = async () => {
    const f = FORMATS[fmt], clean = name.trim().replace(/[\\/:*?"<>|]+/g, '-') || 'analysis'
    setBusy(true); setMsg({ text: '', ok: true })
    try {
      const done = await saveToComputer(api.dl(analysis.id, f.kind), `${clean}.${f.ext}`, f)
      if (done) { setMsg({ text: done, ok: true }); api.saveReport(analysis.id, name.trim()).then(onChange).catch(() => {}) }
    } catch (e) { setMsg({ text: e.message, ok: false }) } finally { setBusy(false) }
  }
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 p-8">
      <Title>Final report</Title>
      <div className="flex flex-col gap-6 lg:flex-row">
        <Card className="h-[660px] p-2 lg:w-[480px]"><iframe title="Final report preview" src={`${api.dl(analysis.id, 'final_pdf')}?inline=1`} className="h-full w-full rounded" /></Card>
        <div className="flex flex-1 flex-col gap-5">
          <Card>
            <H>Save to computer</H>
            <Label htmlFor="rn">File name</Label>
            <input id="rn" className={field} value={name} onChange={(e) => setName(e.target.value)} />
            <div className="mt-4 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Format">
              {Object.entries(FORMATS).map(([k, f]) => (
                <button key={k} role="radio" aria-checked={fmt === k} onClick={() => setFmt(k)}
                  className={`rounded-md border px-3 py-2.5 text-sm font-semibold transition ${fmt === k ? 'border-navy bg-slate-50 text-navy' : 'border-[#B8C3D3] text-mute hover:border-navy'}`}>{f.label}</button>
              ))}
            </div>
            <div className="mt-4 flex items-center gap-3">
              <Primary disabled={!name.trim() || busy} onClick={save}>{busy ? 'Saving…' : 'Save to computer'}</Primary>
              {msg.text && <Tag tone={msg.ok ? 'green' : 'red'}>{msg.text}</Tag>}
            </div>
            <p className="mt-3 text-xs text-mute">The package includes the PDF, cleaned CSV and Excel files, and all charts.</p>
          </Card>
          <Card>
            <H>Individual downloads</H>
            {FILES.map(([k, l]) => (
              <div key={k} className="flex items-center border-b border-[#EDF1F7] py-2.5 text-sm last:border-0"><span>{l}</span>
                <a href={api.dl(analysis.id, k)} className={`${ghostCls} ml-auto !px-3.5 !py-1.5 text-[13px]`}><Download /> Download</a></div>
            ))}
          </Card>
        </div>
      </div>
      <div className="flex justify-between"><Ghost onClick={onBack}>Back</Ghost><Primary onClick={onNew}>New analysis</Primary></div>
    </div>
  )
}
