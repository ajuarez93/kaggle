import { useCallback, useMemo, useRef, useState } from 'react'
import { CheckCircle2, AlertCircle, Info } from 'lucide-react'
import { ToastContext } from './toastContext.js'

const ICON = { ok: CheckCircle2, bad: AlertCircle, neutral: Info }
const LIFE_MS = 4000

/** Toast provider: bottom-centre, 4 s. */
export default function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const seq = useRef(0)
  const push = useCallback((message, tone = 'neutral') => {
    const id = ++seq.current
    setItems((xs) => [...xs, { id, message, tone }])
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), LIFE_MS)
  }, [])
  const value = useMemo(() => push, [push])
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toaster" aria-live="polite" aria-atomic="false">
        {items.map((t) => {
          const Icon = ICON[t.tone] || Info
          return (
            <div key={t.id} className={`toast ${t.tone}`} role="status">
              <Icon size={18} aria-hidden="true" />
              <span>{t.message}</span>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}
