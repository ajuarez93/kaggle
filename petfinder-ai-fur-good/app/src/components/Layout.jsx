import { useEffect, useState } from 'react'
import { NavLink, Outlet, Link, useLocation } from 'react-router-dom'
import { PawPrint, X } from 'lucide-react'
import { isRemote } from '../api/index.js'
import { isAdmin, isSignedIn } from '../lib/auth.js'
import { I18nProvider, useT } from '../i18n/index.js'
import ToastProvider from './ui/Toast.jsx'
import ErrorBoundary from './ErrorBoundary.jsx'
import LangSwitch from './LangSwitch.jsx'

const BANNER_KEY = 'pawtrust.banner.dismissed'
const NOTEBOOK_URL = 'https://www.kaggle.com/code/ajuarez93/pawtrust-v1-embeddings-photo-coach-species'

function Banner() {
  const { t } = useT()
  const [shown, setShown] = useState(() => {
    try {
      return sessionStorage.getItem(BANNER_KEY) !== '1'
    } catch {
      return true
    }
  })
  if (!shown) return null
  const dismiss = () => {
    setShown(false)
    try {
      sessionStorage.setItem(BANNER_KEY, '1')
    } catch {
      /* ignore */
    }
  }
  return (
    <div className="demo-banner" role="note">
      <p><strong>{t('layout.banner.title')}</strong> {isRemote ? t('layout.banner.remote') : t('layout.banner.mock')}</p>
      <button type="button" onClick={dismiss} aria-label={t('layout.banner.dismiss')}><X size={16} aria-hidden="true" /></button>
    </div>
  )
}

export function Chrome({ children }) {
  const { t } = useT()
  const location = useLocation()
  // Re-evaluate the group links on every navigation (tokens live in sessionStorage).
  const [groups, setGroups] = useState({ clinic: false, admin: false })
  useEffect(() => {
    setGroups(isRemote ? { clinic: true, admin: isSignedIn() && isAdmin() } : { clinic: true, admin: true }) // the clinic page gates itself
  }, [location.pathname])
  return (
    <>
      <Banner />
      <header className="site-header">
        <nav className="wrap nav" aria-label={t('nav.label')}>
          <Link to="/" className="brand">
            <span className="mark" aria-hidden="true"><PawPrint size={18} /></span>
            PawTrust
          </Link>
          <div className="nav-links">
            <NavLink to="/" end>{t('nav.appeals')}</NavLink>
            <NavLink to="/new">{t('nav.new')}</NavLink>
            <NavLink to="/ledger">{t('nav.ledger')}</NavLink>
            <NavLink to="/sponsor">{t('nav.sponsor')}</NavLink>
            {groups.clinic && <NavLink to="/clinic">{t('nav.clinic')}</NavLink>}
            {groups.admin && <NavLink to="/admin">{t('nav.admin')}</NavLink>}
          </div>
          <LangSwitch />
        </nav>
      </header>
      <main id="main" className="wrap">{children}</main>
      <footer className="site-footer">
        <div className="wrap">
          <div>
            <Link to="/" className="brand"><span className="mark" aria-hidden="true"><PawPrint size={14} /></span>PawTrust</Link>
            <p>{t('footer.tagline')}</p>
            <p>{t('footer.mvp')}</p>
            <LangSwitch size="sm" />
          </div>
          <div>
            <p className="label">{t('footer.privacy')}</p>
            <p>{t('footer.pdpa')}</p>
          </div>
          <div>
            <p className="label">{t('footer.data')}</p>
            <p>{t('footer.credits')}</p>
            <p><a href={NOTEBOOK_URL} target="_blank" rel="noreferrer">{t('footer.notebook')}</a></p>
          </div>
        </div>
      </footer>
    </>
  )
}

export default function Layout() {
  return (
    <I18nProvider>
      <ToastProvider>
        <Chrome>
          <ErrorBoundary>
            <Outlet />
          </ErrorBoundary>
        </Chrome>
      </ToastProvider>
    </I18nProvider>
  )
}
