import { Routes, Route } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import Home from './pages/Home.jsx'
import CreateCampaign from './pages/CreateCampaign.jsx'
import CampaignPage from './pages/CampaignPage.jsx'
import Ledger from './pages/Ledger.jsx'
import Alerts from './pages/Alerts.jsx'
import Clinic from './pages/Clinic.jsx'
import Sponsor from './pages/Sponsor.jsx'
import PayoutReceipt from './pages/PayoutReceipt.jsx'
import NotFound from './pages/NotFound.jsx'
import AuthCallback from './pages/AuthCallback.jsx'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/new" element={<CreateCampaign />} />
        <Route path="/appeal/:id" element={<CampaignPage />} />
        {/* Stripe's success URL (backend/API.md) is /appeal/{id}?session=…; /campaign/{id} is kept for older links. */}
        <Route path="/campaign/:id" element={<CampaignPage />} />
        <Route path="/auth/callback" element={<AuthCallback />} />
        <Route path="/ledger" element={<Ledger />} />
        <Route path="/sponsor" element={<Sponsor />} />
        <Route path="/payouts/:id" element={<PayoutReceipt />} />
        <Route path="/clinic" element={<Clinic />} />
        <Route path="/admin" element={<Alerts />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
