import { Loader2 } from 'lucide-react'
import { Link } from 'react-router-dom'

/**
 * Button: variant primary | secondary | ghost | danger; size md (44 px) | sm.
 * `loading` swaps the icon for a spinner and keeps the width (aria-busy). `to` renders a router Link.
 */
export default function Button({ variant = 'primary', size = 'md', loading = false, icon = null, to, href, block = false, className = '', children, disabled, type = 'button', ...rest }) {
  const cls = ['btn', `btn-${variant}`, size === 'sm' ? 'btn-sm' : '', block ? 'btn-block' : '', className].filter(Boolean).join(' ')
  const content = (
    <>
      {loading ? <Loader2 className="spin" aria-hidden="true" /> : icon}
      {children}
    </>
  )
  if (to) return <Link to={to} className={cls} aria-disabled={disabled || undefined} {...rest}>{content}</Link>
  if (href) return <a href={href} className={cls} {...rest}>{content}</a>
  return (
    <button type={type} className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {content}
    </button>
  )
}
