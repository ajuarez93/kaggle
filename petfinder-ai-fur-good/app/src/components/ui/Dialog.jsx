import { useEffect, useRef } from 'react'
import { useT } from '../../i18n/index.js'
import Button from './Button.jsx'

/** In-page confirm dialog (native <dialog>, modal, Escape closes). */
export default function Dialog({ open, title, children, confirmLabel, cancelLabel, onConfirm, onClose, loading = false, danger = false, confirmDisabled = false }) {
  const { t } = useT()
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return undefined
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
    return undefined
  }, [open])
  return (
    <dialog ref={ref} className="dialog" onClose={onClose} onCancel={(e) => { if (loading) e.preventDefault() }} aria-labelledby="dlg-title">
      {open && (
        <>
          <h3 id="dlg-title">{title}</h3>
          <div className="sec muted">{children}</div>
          <div className="actions">
            <Button variant="secondary" onClick={onClose} disabled={loading}>{cancelLabel ?? t('dialog.cancel')}</Button>
            <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm} loading={loading} disabled={confirmDisabled}>{confirmLabel ?? t('dialog.confirm')}</Button>
          </div>
        </>
      )}
    </dialog>
  )
}
