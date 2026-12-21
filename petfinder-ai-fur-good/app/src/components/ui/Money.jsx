import { money } from './formatMoney.js'

/** Money: tabular nums; size md | lg | xl (display face). */
export default function Money({ value, cents = false, sign = false, size = 'md', className = '', ...rest }) {
  return (
    <span className={['money', size !== 'md' ? size : '', className].filter(Boolean).join(' ')} {...rest}>
      {money(value, { cents, sign })}
    </span>
  )
}
