import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search, Download, Receipt } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { useT } from '../i18n/index.js'
import Notice from '../components/Notice.jsx'
import Badge, { HeldChip, SimulatedChip } from '../components/ui/Badge.jsx'
import Hash from '../components/ui/Hash.jsx'
import Money from '../components/ui/Money.jsx'
import Button from '../components/ui/Button.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { useToast } from '../components/ui/toastContext.js'

const KIND_TONE = { donation: 'green', sponsor_match: 'blue', tip: 'neutral', payout: 'amber' }
const METHOD_FIXED = { fpx: 'FPX', duitnow: 'DuitNow', ewallet: 'e-wallet' } // product names, not translated
const TYPES = ['all', 'donation', 'sponsor_match', 'tip', 'payout', 'held']
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)
const csvCell = (v) => {
  const s = String(v ?? '')
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export default function Ledger() {
  const { t, money, dateTime } = useT()
  const [params] = useSearchParams()
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [campaigns, setCampaigns] = useState([])
  const [clinics, setClinics] = useState([])
  const [error, setError] = useState('')
  const [q, setQ] = useState(params.get('q') || '')
  const [type, setType] = useState('all')
  const [csv, setCsv] = useState(null)
  useEffect(() => {
    let alive = true
    Promise.all([api.getLedger(), api.listCampaigns(), api.listClinics()])
      .then(([l, c, k]) => {
        if (!alive) return
        setRows(l)
        setCampaigns(c)
        setClinics(k)
      })
      .catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [])
  const byC = useMemo(() => Object.fromEntries(campaigns.map((c) => [c.id, c])), [campaigns])
  const byK = useMemo(() => Object.fromEntries(clinics.map((k) => [k.id, k])), [clinics])
  const view = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (rows || [])
      .map((r) => {
        const c = byC[r.campaignId]
        const item = c?.items.find((i) => i.id === r.itemId)
        const clinic = r.clinicId ? byK[r.clinicId]?.name || r.clinicId : 'PetFinder.my'
        return { r, c, item: item ? item.name : r.kind === 'tip' ? t('ledger.tipItem') : r.kind === 'payout' ? t('ledger.allItems') : '—', clinic }
      })
      .filter(({ r, c, item, clinic }) => {
        if (type === 'held' && !r.held) return false
        if (type !== 'all' && type !== 'held' && r.kind !== type) return false
        if (!needle) return true
        return [c?.name, r.campaignId, item, clinic, r.receiptHash, r.id].some((s) => String(s || '').toLowerCase().includes(needle))
      })
  }, [rows, byC, byK, q, type, t])
  const total = rows ? sum(rows.filter((r) => r.kind === 'donation' || r.kind === 'sponsor_match'), (r) => r.amount_myr) : 0
  const methodLabel = (m) => METHOD_FIXED[m] || (m in { card: 1, sponsor: 1, payout: 1 } ? t(`ledger.method.${m}`) : m)

  const downloadCsv = () => {
    // Header and values stay machine-readable (English keys, raw kinds), whatever the UI language.
    const head = ['date', 'appeal_id', 'appeal', 'item', 'type', 'method', 'held', 'amount_myr', 'clinic', 'receipt_hash']
    const lines = view.map(({ r, c, item, clinic }) => [r.date, r.campaignId, c?.name || '', item, r.kind, r.method, r.held ? 'yes' : 'no', r.amount_myr, clinic, r.receiptHash].map(csvCell).join(','))
    const text = [head.join(','), ...lines].join('\n')
    setCsv(text)
    try {
      const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `pawtrust-ledger-${new Date().toISOString().slice(0, 10)}.csv`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      toast?.(t('ledger.csvToast', { n: view.length }), 'ok')
    } catch {
      toast?.(t('ledger.csvBlocked'), 'bad')
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">{t('ledger.eyebrow')}</span>
          <h1>{t('ledger.title')}</h1>
          <p className="lede">{t('ledger.lede')}{rows ? t('ledger.ledeStats', { n: rows.length, total: money(total) }) : ''}</p>
        </div>
      </div>
      <Notice kind="info" style={{ marginBottom: 16 }}>
        <b>{t('ledger.pdpa')}</b> {t('ledger.pdpaBody')} {isRemote ? <SimulatedChip size="micro">{t('ledger.simRemote')}</SimulatedChip> : <SimulatedChip size="micro">{t('ledger.simAll')}</SimulatedChip>}
      </Notice>

      <div className="toolbar">
        <div className="search">
          <Search size={16} aria-hidden="true" />
          <label htmlFor="ledger-q" className="sr-only">{t('ledger.searchLabel')}</label>
          <input id="ledger-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('ledger.searchPh')} />
        </div>
        <div className="filters" role="group" aria-label={t('ledger.filterLabel')}>
          {TYPES.map((k) => <button key={k} type="button" aria-pressed={type === k} onClick={() => setType(k)}>{t(`ledger.type.${k}`)}</button>)}
        </div>
        <Button variant="secondary" size="sm" icon={<Download size={16} aria-hidden="true" />} onClick={downloadCsv} disabled={!rows || view.length === 0}>{t('ledger.csv', { n: view.length })}</Button>
      </div>
      {csv !== null && (
        <div className="csv-fallback field mb-16">
          <label htmlFor="csv-text">{t('ledger.csvFallback')}</label>
          <textarea id="csv-text" readOnly value={csv} onFocus={(e) => e.target.select()} />
          <div className="row"><Button variant="ghost" size="sm" onClick={() => setCsv(null)}>{t('ledger.hide')}</Button></div>
        </div>
      )}

      {error && <Notice kind="bad">{t('ledger.loadError', { error })}</Notice>}
      {!rows && !error && <div className="card pad" aria-busy="true"><Skeleton count={8} height={20} /></div>}
      {rows && view.length === 0 && <div className="card"><EmptyState icon={<Receipt size={22} aria-hidden="true" />}>{t('ledger.empty')}</EmptyState></div>}
      {rows && view.length > 0 && (
        <div className="card table-wrap" style={{ padding: 0 }}>
          <table className="tbl stacked">
            <thead>
              <tr>
                <th>{t('common.date')}</th>
                <th>{t('common.appeal')}</th>
                <th>{t('ledger.th.item')}</th>
                <th>{t('ledger.th.type')}</th>
                <th className="num">{t('common.amount')}</th>
                <th>{t('ledger.th.clinic')}</th>
                <th>{t('common.receipt')}</th>
              </tr>
            </thead>
            <tbody>
              {view.map(({ r, c, item, clinic }) => {
                const known = r.kind in KIND_TONE
                const label = known ? t(`ledger.kind.${r.kind}`) : r.kind
                const tone = KIND_TONE[r.kind] || 'neutral'
                return (
                  <tr key={r.id}>
                    <td data-label={t('common.date')} className="mono nowrap">{dateTime(r.date)}</td>
                    <td data-label={t('common.appeal')}>{c ? <Link to={`/appeal/${c.id}`}>{c.name}</Link> : r.campaignId}<span className="cell-sub">{r.campaignId}</span></td>
                    <td data-label={t('ledger.th.item')}>{item}</td>
                    <td data-label={t('ledger.th.type')}>
                      <span className="row" style={{ gap: 6, display: 'inline-flex', flexWrap: 'nowrap', whiteSpace: 'nowrap' }}>
                        <Badge tone={tone} size="micro">{label}</Badge>
                        {r.held && <HeldChip size="micro">{t('chip.heldLower')}</HeldChip>}
                        {r.kind === 'donation' && <span className="faint sec">{methodLabel(r.method)}</span>}
                      </span>
                    </td>
                    <td data-label={t('common.amount')} className="num"><Money value={r.amount_myr} /></td>
                    <td data-label={t('ledger.th.clinic')}>{r.clinicId ? clinic : <span className="faint">{clinic}</span>}</td>
                    <td data-label={t('common.receipt')}>
                      <span className="row" style={{ gap: 6, display: 'inline-flex' }}>
                        <Hash value={r.receiptHash} />
                        {r.kind === 'payout' && <Link to={`/payouts/${r.id}`} className="sec">{t('common.receiptLink')}</Link>}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="sec faint mt-16">{isRemote ? t('ledger.footRemote') : t('ledger.footMock')}</p>
    </>
  )
}
