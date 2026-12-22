import { Check } from 'lucide-react'
import { useT } from '../../i18n/index.js'

/** Stepper: numbered steps; done = green check. `canGo(i)` decides whether a step is clickable. */
export default function Stepper({ steps, current, done = [], onGo, canGo = () => true }) {
  const { t } = useT()
  return (
    <ol className="stepper" aria-label={t('stepper.label')}>
      {steps.map((name, i) => {
        const isDone = done[i] && i !== current
        const cls = i === current ? 'current' : isDone ? 'done' : ''
        return (
          <li key={name} className={cls} aria-current={i === current ? 'step' : undefined}>
            <button type="button" onClick={() => onGo?.(i)} disabled={!canGo(i)} aria-label={`${t('stepper.step', { n: i + 1, name })}${isDone ? t('stepper.done') : ''}`}>
              <span className="n" aria-hidden="true">{isDone ? <Check size={14} /> : i + 1}</span>
              <span className="name">{name}</span>
            </button>
            <span className="bar" aria-hidden="true" />
          </li>
        )
      })}
    </ol>
  )
}
