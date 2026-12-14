import { useEffect, useState } from 'react'
import { Tag, Primary } from './ui'
import * as api from '../api'

export default function SavedModal({ open, onClose, onOpen }) {
  const [rows, setRows] = useState([])
  const [err, setErr] = useState('')
  useEffect(() => { if (open) api.listReports().then(setRows).catch((e) => setErr(e.message)) }, [open])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-navy/50 p-4" role="dialog" aria-modal="true" aria-label="History">
      <div className="max-h-[80vh] w-full max-w-xl overflow-y-auto rounded-lg bg-white p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between"><h2 className="text-lg font-semibold">History</h2><button className="text-xl text-mute" aria-label="Close" onClick={onClose}>×</button></div>
        {err && <p className="text-sm text-red-700">{err}</p>}
        {rows.length === 0 && !err && <p className="text-sm text-mute">Nothing here yet.</p>}
        {rows.map((r) => (
          <div key={r.id} className="flex items-center gap-3 border-b border-[#E8EDF4] py-3 text-sm">
            <div className="min-w-0 flex-1"><div className="truncate font-semibold">{r.saved_name || r.filename}</div><div className="text-xs text-mute">{new Date(r.created_at).toLocaleString()}</div></div>
            <Tag tone={r.status === 'completed' ? 'green' : 'amber'}>{r.status.replace('_', ' ')}</Tag>
            <Primary className="!px-3.5 !py-1.5" onClick={() => onOpen(r.id)}>Open</Primary>
          </div>
        ))}
      </div>
    </div>
  )
}
