import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { handleCallback } from '../lib/auth.js'
import Notice from '../components/Notice.jsx'

/** Cognito redirect target (/auth/callback): exchanges the PKCE code, then returns to the page that asked. */
export default function AuthCallback() {
  const nav = useNavigate()
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    handleCallback()
      .then((returnTo) => { if (alive) nav(returnTo, { replace: true }) })
      .catch((e) => { if (alive) setError(e.message) })
    return () => { alive = false }
  }, [nav])
  if (error) {
    return (
      <div className="card pad">
        <h1>Sign-in did not complete</h1>
        <Notice kind="bad" style={{ marginBottom: 12 }}>{error}</Notice>
        <Link to="/new" className="btn btn-secondary">Back to the appeal form</Link>
      </div>
    )
  }
  return <p className="row muted"><Loader2 size={16} className="spin" aria-hidden="true" /> Signing you in…</p>
}
