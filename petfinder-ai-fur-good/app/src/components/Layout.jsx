import { useEffect, useState } from 'react'
import { NavLink, Outlet, Link, useLocation } from 'react-router-dom'
import { PawPrint, X } from 'lucide-react'
import { isRemote } from '../api/index.js'
import { isAdmin, isSignedIn } from '../lib/auth.js'
import ToastProvider from './ui/Toast.jsx'
import ErrorBoundary from './ErrorBoundary.jsx'

const BANNER_KEY = 'pawtrust.banner.dismissed'
const NOTEBOOK_URL = 'https://www.kaggle.com/code/ajuarez93/pawtrust-v1-embeddings-photo-coach-species'

function Banner() {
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
      <p><strong>Demo build.</strong> {isRemote
        ? 'Card payments use Stripe test mode; other methods are simulated; clinics, sponsor and rescuers are fictional. No real money moves.'
        : 'Payments simulated, no real money moves; clinics, sponsor and rescuers are fictional.'}</p>
      <button type="button" onClick={dismiss} aria-label="Dismiss this notice for the session"><X size={16} aria-hidden="true" /></button>
    </div>
  )
}

export function Chrome({ children }) {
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
        <nav className="wrap nav" aria-label="Main">
          <Link to="/" className="brand">
            <span className="mark" aria-hidden="true"><PawPrint size={18} /></span>
            PawTrust
          </Link>
          <div className="nav-links">
            <NavLink to="/" end>Appeals</NavLink>
            <NavLink to="/new">Start an appeal</NavLink>
            <NavLink to="/ledger">Ledger</NavLink>
            <NavLink to="/sponsor">Sponsor</NavLink>
            {groups.clinic && <NavLink to="/clinic">Clinic</NavLink>}
            {groups.admin && <NavLink to="/admin">Admin</NavLink>}
          </div>
        </nav>
      </header>
      <main id="main" className="wrap">{children}</main>
      <footer className="site-footer">
        <div className="wrap">
          <div>
            <Link to="/" className="brand"><span className="mark" aria-hidden="true"><PawPrint size={14} /></span>PawTrust</Link>
            <p>A trust layer for rescue appeals: itemised vet costs, explainable checks, money earmarked to a verified clinic, public ledger.</p>
            <p>Hackathon MVP, simulated payments. Not a licensed fundraising platform.</p>
          </div>
          <div>
            <p className="label">Privacy</p>
            <p>Public ledger redacted under the Personal Data Protection Act 2010: no donor or rescuer identities, rescuers by alias.</p>
          </div>
          <div>
            <p className="label">Data and code</p>
            <p>Photos and labels: PetFinder.my Adoption Prediction and Pawpularity datasets (Kaggle), used with permission for the demo.</p>
            <p><a href={NOTEBOOK_URL} target="_blank" rel="noreferrer">Open source notebook</a></p>
          </div>
        </div>
      </footer>
    </>
  )
}

export default function Layout() {
  return (
    <ToastProvider>
      <Chrome>
        <ErrorBoundary>
          <Outlet />
        </ErrorBoundary>
      </Chrome>
    </ToastProvider>
  )
}
