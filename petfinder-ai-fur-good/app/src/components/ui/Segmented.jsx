/** Segmented control (radio group). options: [{value, label, sub?, chip?}]. */
export default function Segmented({ name, value, onChange, options, label }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <label key={o.value}>
          <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} />
          <span>{o.label}</span>
          {o.chip}
        </label>
      ))}
    </div>
  )
}
