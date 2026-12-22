import { Component } from 'react'
import { AlertTriangle } from 'lucide-react'
import { I18nContext } from '../i18n/index.js'
import Button from './ui/Button.jsx'

/** Catches render errors inside the page area; the header and footer stay. */
export default class ErrorBoundary extends Component {
  static contextType = I18nContext
  constructor(props) {
    super(props)
    this.state = { error: null }
  }
  static getDerivedStateFromError(error) {
    return { error }
  }
  componentDidCatch(error) {
    if (import.meta.env.DEV) console.error(error)
  }
  render() {
    if (!this.state.error) return this.props.children
    const { t } = this.context
    return (
      <div className="card pad gate">
        <span className="eyebrow">{t('error.eyebrow')}</span>
        <h1 style={{ fontSize: '2rem' }}>{t('error.title')}</h1>
        <p className="muted row" style={{ gap: 8 }}><AlertTriangle size={18} aria-hidden="true" /> <span>{String(this.state.error?.message || this.state.error)}</span></p>
        <div className="row">
          <Button onClick={() => this.setState({ error: null })}>{t('error.retry')}</Button>
          <Button variant="secondary" href="/">{t('common.backToAppeals')}</Button>
        </div>
      </div>
    )
  }
}
