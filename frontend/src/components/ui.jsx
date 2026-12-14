export const Card = ({ className = '', children }) => <div className={`rounded-lg border border-line bg-white p-5 ${className}`}>{children}</div>
export const H = ({ children }) => <h3 className="mb-3 text-sm font-semibold text-navy">{children}</h3>
export const Title = ({ children }) => <h1 className="text-2xl font-semibold text-navy">{children}</h1>
const tones = { green: 'bg-[#E6F2EC] text-[#1F6B4A]', amber: 'bg-[#F8EFD9] text-[#7A5A12]', blue: 'bg-[#E8EEF7] text-[#1F3F7A]', red: 'bg-[#F7E6E6] text-[#8C2A2A]', gray: 'bg-slate-100 text-mute' }
export const Tag = ({ tone = 'green', children }) => <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>
export const primaryCls = 'rounded-md bg-navy px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#16345F] disabled:cursor-not-allowed disabled:opacity-40'
export const ghostCls = 'inline-flex items-center justify-center gap-2 rounded-md border border-[#B8C3D3] bg-white px-4 py-2.5 text-sm font-medium text-navy transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40'
export const Primary = ({ className = '', ...p }) => <button {...p} className={`${primaryCls} ${className}`} />
export const Ghost = ({ className = '', ...p }) => <button {...p} className={`${ghostCls} ${className}`} />
export const field = 'w-full rounded-md border border-[#B8C3D3] bg-white px-3 py-2 text-sm text-ink focus:border-navy focus:outline-none focus:ring-1 focus:ring-navy disabled:bg-slate-50'
export const Label = ({ htmlFor, children }) => <label htmlFor={htmlFor} className="mb-1 block text-[13px] font-medium text-navy">{children}</label>
export const Spinner = () => <div className="h-10 w-10 animate-spin rounded-full border-[3px] border-slate-200 border-t-navy" role="status" aria-label="Loading" />
export const Download = () => <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M12 3v12m0 0l-4-4m4 4l4-4M4 21h16" /></svg>
