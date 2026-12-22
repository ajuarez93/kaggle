import { SearchX } from 'lucide-react'
import { useT } from '../i18n/index.js'
import Button from '../components/ui/Button.jsx'

export default function NotFound() {
  const { t } = useT()
  return (
    <div className="card pad gate">
      <span className="eyebrow">404</span>
      <h1 style={{ fontSize: '2rem' }}>{t('notfound.title')}</h1>
      <p className="muted row" style={{ gap: 8 }}><SearchX size={18} aria-hidden="true" /> <span>{t('notfound.body')}</span></p>
      <Button to="/">{t('common.backToAppeals')}</Button>
    </div>
  )
}
