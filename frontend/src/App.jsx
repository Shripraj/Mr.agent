import { useState } from 'react'
import * as api from './api'
import { Spinner } from './components/ui'
import DataStep from './components/DataStep'
import PlanStep from './components/PlanStep'
import InsightsStep from './components/InsightsStep'
import ReportStep from './components/ReportStep'
import ChatDrawer from './components/ChatDrawer'
import SavedModal from './components/SavedModal'

const STEPS = ['Data', 'Plan', 'Insights', 'Report']
const stepOf = (a) => ({ awaiting_approval: 1, awaiting_insights: 2, completed: 3 }[a.status] ?? 0)

export default function App() {
  const [analysis, setAnalysis] = useState(null)
  const [step, setStep] = useState(0)
  const [loading, setLoading] = useState('')
  const [error, setError] = useState('')
  const [chat, setChat] = useState(false)
  const [saved, setSaved] = useState(false)
  const reach = analysis ? stepOf(analysis) : 0

  const act = async (label, fn) => {
    setLoading(label); setError('')
    try {
      const a = await fn(); setAnalysis(a)
      if (a.status === 'failed') setError(a.data?.error || 'The analysis failed.')
      else setStep(stepOf(a))
    } catch (e) { setError(e.message) } finally { setLoading('') }
  }
  const open = (id) => act('Opening', () => api.getAnalysis(id)).then(() => setSaved(false))
  const panel = (i, node) => (
    <section key={i} className="h-full w-1/4 shrink-0 overflow-y-auto" aria-hidden={step !== i} {...(step !== i ? { inert: '' } : {})}>{node}</section>
  )
  const has = analysis?.data
  return (
    <div className="h-screen overflow-hidden">
      <header className="flex h-16 items-center justify-between bg-navy px-8 text-white">
        <span className="text-lg font-semibold tracking-wide">Analyst</span>
        <nav className="flex items-center gap-6 text-[13px]" aria-label="Steps">
          {STEPS.map((s, i) => (
            <button key={s} disabled={i > reach} onClick={() => setStep(i)} aria-current={step === i ? 'step' : undefined}
              className={`border-b-2 py-5 transition-colors disabled:cursor-not-allowed ${step === i ? 'border-white font-semibold text-white' : i <= reach ? 'border-transparent text-white/80 hover:text-white' : 'border-transparent text-white/40'}`}>{i + 1}. {s}</button>
          ))}
        </nav>
        <div className="flex gap-2 text-[13px]">
          <button className="rounded-md border border-white/30 px-3.5 py-1.5 hover:bg-white/10" onClick={() => setSaved(true)}>History</button>
          <button className="rounded-md bg-white px-3.5 py-1.5 font-medium text-navy hover:bg-slate-100" onClick={() => setChat(!chat)}>Ask</button>
        </div>
      </header>
      {error && <div role="alert" className="absolute left-1/2 top-20 z-20 -translate-x-1/2 rounded-lg border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-800 shadow">{error} <button className="ml-3 font-bold" aria-label="Dismiss" onClick={() => setError('')}>×</button></div>}
      <main className="h-[calc(100vh-64px)] overflow-hidden">
        <div className="flex h-full transition-transform duration-500 ease-in-out" style={{ width: '400%', transform: `translateX(-${step * 25}%)` }}>
          {panel(0, <DataStep busy={!!loading} onSubmit={(f) => act('Profiling data', () => api.createAnalysis(f))} />)}
          {panel(1, has?.plan ? <PlanStep key={analysis.id} analysis={analysis} locked={analysis.status !== 'awaiting_approval'} onBack={() => setStep(0)}
            onApprove={(p) => act('Cleaning and analysing', () => api.approve(analysis.id, p))} /> : null)}
          {panel(2, has?.narrative ? <InsightsStep key={analysis.id} analysis={analysis} onChange={setAnalysis} onBack={() => setStep(1)}
            onApprove={() => act('Building report', () => api.approveInsights(analysis.id))} /> : null)}
          {panel(3, analysis?.status === 'completed' ? <ReportStep key={analysis.id} analysis={analysis} onChange={setAnalysis} onBack={() => setStep(2)}
            onNew={() => { setAnalysis(null); setStep(0) }} /> : null)}
        </div>
      </main>
      {loading && <div className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-white/80" role="alert" aria-live="assertive"><Spinner /><span className="font-semibold text-navy">{loading}…</span></div>}
      <ChatDrawer open={chat} onClose={() => setChat(false)} analysis={analysis} />
      <SavedModal open={saved} onClose={() => setSaved(false)} onOpen={open} />
    </div>
  )
}
