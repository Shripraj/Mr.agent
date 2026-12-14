import { useRef, useState } from 'react'
import { Card, H, Tag, Primary, Ghost, Label, field, Title } from './ui'

export default function DataStep({ onSubmit, busy }) {
  const [file, setFile] = useState(null)
  const [problem, setProblem] = useState('')
  const [context, setContext] = useState('')
  const [qs, setQs] = useState('')
  const [drag, setDrag] = useState(false)
  const input = useRef(null)
  const ok = file && problem.trim() && qs.trim()
  const pick = (f) => f && setFile(f)
  const submit = () => {
    const f = new FormData()
    f.append('file', file); f.append('business_problem', problem); f.append('context', context); f.append('questions', qs)
    onSubmit(f)
  }
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5 p-8">
      <Title>New analysis</Title>
      <div className="flex flex-col gap-5 lg:flex-row">
        <Card className="lg:w-[480px]">
          <H>Dataset</H>
          <div
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]) }}
            className={`flex h-56 flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed ${drag ? 'border-navy bg-slate-50' : 'border-[#9FB3CE] bg-[#FAFBFC]'}`}
          >
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#0B1F3A" strokeWidth="1.8" aria-hidden="true"><path d="M12 16V4m0 0l-4 4m4-4l4 4M4 20h16" /></svg>
            <span className="font-semibold">Drop CSV or Excel file</span>
            <Ghost type="button" onClick={() => input.current.click()}>Browse files</Ghost>
            <input ref={input} type="file" accept=".csv,.xlsx,.xls" className="hidden" aria-label="Dataset file" onChange={(e) => pick(e.target.files[0])} />
          </div>
          {file && (
            <div className="mt-4 flex items-center gap-3 rounded-lg border border-line px-3.5 py-3 text-sm">
              <Tag tone="blue">{file.name.split('.').pop().toUpperCase()}</Tag><span className="truncate">{file.name}</span>
              <span className="text-mute">{(file.size / 1024).toFixed(0)} KB</span>
              <button className="ml-auto text-lg text-mute" aria-label="Remove file" onClick={() => setFile(null)}>×</button>
            </div>
          )}
        </Card>
        <Card className="flex-1">
          <Label htmlFor="p">Business problem</Label>
          <input id="p" className={field} value={problem} onChange={(e) => setProblem(e.target.value)} />
          <div className="mt-4"><Label htmlFor="x">Context</Label>
            <textarea id="x" rows={3} className={field} value={context} onChange={(e) => setContext(e.target.value)} /></div>
          <div className="mt-4"><Label htmlFor="q">Questions</Label>
            <textarea id="q" rows={6} className={field} value={qs} onChange={(e) => setQs(e.target.value)} placeholder={'One per line, e.g.\nWhat is the average revenue?\nIs marketing_spend correlated with revenue?'} /></div>
          <Ghost type="button" className="mt-3 border-dashed" onClick={() => setQs((q) => (q.trim() ? q.replace(/\n*$/, '\n') : ''))}>+ Add question</Ghost>
        </Card>
      </div>
      <div className="flex justify-end"><Primary disabled={!ok || busy} onClick={submit}>Continue</Primary></div>
    </div>
  )
}
