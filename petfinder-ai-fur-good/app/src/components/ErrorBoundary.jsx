import { Component } from 'react'
import { AlertTriangle } from 'lucide-react'
import Button from './ui/Button.jsx'

/** Catches render errors inside the page area; the header and footer stay. */
export default class ErrorBoundary extends Component {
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
    return (
      <div className="card pad gate">
        <span className="eyebrow">Something broke</span>
        <h1 style={{ fontSize: '2rem' }}>This page could not be shown</h1>
        <p className="muted row" style={{ gap: 8 }}><AlertTriangle size={18} aria-hidden="true" /> <span>{String(this.state.error?.message || this.state.error)}</span></p>
        <div className="row">
          <Button onClick={() => this.setState({ error: null })}>Try again</Button>
          <Button variant="secondary" href="/">Back to appeals</Button>
        </div>
      </div>
    )
  }
}
