import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { handleCallback } from '../lib/auth.js'
import { useT } from '../i18n/index.js'
import Notice from '../components/Notice.jsx'
import Button from '../components/ui/Button.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'

/** Cognito redirect target (/auth/callback): exchanges the PKCE code, then returns to the page that asked. */
export default function AuthCallback() {
  const { t } = useT()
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
      <div className="card pad gate">
        <h1 style={{ fontSize: '2rem' }}>{t('auth.failed')}</h1>
        <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>
        <Button variant="secondary" to="/new">{t('auth.back')}</Button>
      </div>
    )
  }
  return (
    <div className="gate" aria-busy="true" aria-label={t('auth.signingIn')}>
      <p className="muted">{t('auth.signingInDots')}</p>
      <Skeleton count={3} width={['60%', '80%', '40%']} />
    </div>
  )
}
