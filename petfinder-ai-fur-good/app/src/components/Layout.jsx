import { NavLink, Outlet, Link } from 'react-router-dom'
import { PawPrint } from 'lucide-react'

export default function Layout() {
  return (
    <>
      <div className="demo-banner" role="note">
        <strong>Demo build.</strong> Payments are simulated, no real money moves. Clinics, sponsor and rescuers are fictional.
      </div>
      <header className="site-header">
        <nav className="wrap nav" aria-label="Main">
          <Link to="/" className="brand">
            <span className="mark" aria-hidden="true"><PawPrint size={20} /></span>
            PawTrust
          </Link>
          <div className="nav-links">
            <NavLink to="/" end>Appeals</NavLink>
            <NavLink to="/new">Start an appeal</NavLink>
            <NavLink to="/ledger">Public ledger</NavLink>
            <NavLink to="/admin">Admin</NavLink>
          </div>
        </nav>
      </header>
      <main id="main" className="wrap">
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="wrap">
          <span>PawTrust, a trust layer for rescue appeals. Hackathon MVP, not a licensed fundraising platform.</span>
          <span>Public ledger redacted per PDPA 2010: no donor or rescuer identities.</span>
        </div>
      </footer>
    </>
  )
}
