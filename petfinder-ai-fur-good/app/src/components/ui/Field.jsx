/**
 * Field: label above, 44-px control, help or error below. Children get the id via render prop or
 * are rendered as-is; `prefix` adds an affix slot ("RM").
 */
export default function Field({ id, label, help, error, prefix, children, className = '', hideLabel = false }) {
  const helpId = help ? `${id}-help` : undefined
  const errId = error ? `${id}-err` : undefined
  const describedBy = [helpId, errId].filter(Boolean).join(' ') || undefined
  const control = typeof children === 'function' ? children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined }) : children
  return (
    <div className={`field ${className}`}>
      <label htmlFor={id} className={hideLabel ? 'sr-only' : undefined}>{label}</label>
      {prefix ? (
        <div className="input-affix">
          <span className="affix" aria-hidden="true">{prefix}</span>
          {control}
        </div>
      ) : control}
      {help && <span className="help" id={helpId}>{help}</span>}
      {error && <span className="error" id={errId} role="alert">{error}</span>}
    </div>
  )
}
