import { useT } from '../../i18n/index.js'

/** Money: tabular nums; size md | lg | xl (display face). Formatted with the locale of the active language. */
export default function Money({ value, cents = false, sign = false, size = 'md', className = '', ...rest }) {
  const { money } = useT()
  return (
    <span className={['money', size !== 'md' ? size : '', className].filter(Boolean).join(' ')} {...rest}>
      {money(value, { cents, sign })}
    </span>
  )
}
