import { useState } from 'react'
import { Copy, Check } from 'lucide-react'
import { useToast } from './toastContext.js'

/** Hash: mono, first 8 + ellipsis + last 4; copy button; full value in `title` and on click. */
export default function Hash({ value, label = 'Receipt hash' }) {
  const toast = useToast()
  const [full, setFull] = useState(false)
  const [copied, setCopied] = useState(false)
  if (!value) return <span className="faint">—</span>
  const short = value.length > 14 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      toast?.('Hash copied', 'ok')
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setFull(true)
      toast?.('Copy is not available here; the full hash is shown', 'bad')
    }
  }
  return (
    <span className="hash" title={value}>
      <code onClick={() => setFull((f) => !f)} style={{ cursor: 'pointer' }} aria-label={`${label} ${value}`}>{full ? value : short}</code>
      <button type="button" className="icon-btn" onClick={copy} aria-label={`Copy ${label.toLowerCase()}`}>
        {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      </button>
    </span>
  )
}
