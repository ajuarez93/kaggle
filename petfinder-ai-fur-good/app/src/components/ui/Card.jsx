import { Link } from 'react-router-dom'

/** Card: paper-2, hairline, radius-lg. `to` makes it a clickable link card (shadow + lift on hover). */
export default function Card({ as = 'div', pad = true, sunken = false, to, className = '', children, ...rest }) {
  const Tag = as
  const cls = ['card', pad ? 'pad' : '', sunken ? 'sunken' : '', to ? 'clickable' : '', className].filter(Boolean).join(' ')
  if (to) return <Link to={to} className={cls} {...rest}>{children}</Link>
  return <Tag className={cls} {...rest}>{children}</Tag>
}
