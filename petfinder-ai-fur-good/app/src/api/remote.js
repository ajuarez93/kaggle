// fetch client for the S4 API (backend/API.md). Same function names and shapes as the mock in
// index.js, plus the photo upload/analyze pair and the Stripe session poll that only exist here.
import { getIdToken } from '../lib/auth.js'

export class ApiError extends Error {
  constructor(status, message, body) {
    super(message)
    this.status = status
    this.body = body
  }
}
export const isAuthError = (e) => e instanceof ApiError && (e.status === 401 || e.status === 403)
/** snake_case error code from the API body, or null. */
export const errorCode = (e) => (e instanceof ApiError && e.body && typeof e.body === 'object' ? e.body.error || null : null)

export function createRemoteApi(baseUrl) {
  const base = baseUrl.replace(/\/$/, '')

  async function call(method, path, { body, auth = false } = {}) {
    const headers = { Accept: 'application/json' }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (auth) {
      const token = await getIdToken()
      if (!token) throw new ApiError(401, 'Sign in to continue.')
      headers.Authorization = `Bearer ${token}`
    }
    const res = await fetch(base + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
    const text = await res.text()
    let data = null
    try {
      data = text ? JSON.parse(text) : null
    } catch {
      data = text
    }
    if (!res.ok) {
      const msg = (data && typeof data === 'object' && (data.message || data.error)) || `${method} ${path} answered ${res.status}`
      throw new ApiError(res.status, msg, data)
    }
    return data
  }

  return {
    mode: 'remote',
    /** GET /clinics */
    listClinics: () => call('GET', '/clinics'),
    /** GET /sponsor */
    getSponsor: () => call('GET', '/sponsor'),
    /** GET /procedures */
    listProcedures: () => call('GET', '/procedures'),
    /** GET /campaigns (newest first, blocked ones are never listed) */
    listCampaigns: () => call('GET', '/campaigns'),
    /** GET /campaigns/{id} -> Campaign | null */
    getCampaign: (id) =>
      call('GET', `/campaigns/${encodeURIComponent(id)}`).catch((e) => {
        if (e instanceof ApiError && e.status === 404) return null
        throw e
      }),
    /** The published-photo index lives on the server: the browser only hashes for the instant preview. */
    getPhotoIndex: async () => [],
    /** GET /me (auth) */
    getMe: () => call('GET', '/me', { auth: true }),
    /** PATCH /me (auth, DEMO_MODE only) */
    setAccountAgeDays: (days) => call('PATCH', '/me', { auth: true, body: { accountAgeDays: Number(days) } }),
    /** POST /photos/upload-url (auth) -> {photoId, uploadUrl, key} */
    requestUploadUrl: (file) => call('POST', '/photos/upload-url', { auth: true, body: { contentType: file.type, bytes: file.size } }),
    /** PUT the original file to the presigned URL (no auth header: the signature is in the URL). */
    async uploadToUrl(uploadUrl, file) {
      const res = await fetch(uploadUrl, { method: 'PUT', headers: { 'Content-Type': file.type }, body: file })
      if (!res.ok) throw new ApiError(res.status, `Upload failed (${res.status})`)
    },
    /** POST /photos/analyze (auth) -> PhotoAnalysis */
    analyzePhoto: (photoId) => call('POST', '/photos/analyze', { auth: true, body: { photoId } }),
    /** upload-url -> PUT -> analyze, in one call. */
    async uploadAndAnalyze(file) {
      const { photoId, uploadUrl } = await this.requestUploadUrl(file)
      await this.uploadToUrl(uploadUrl, file)
      return this.analyzePhoto(photoId)
    },
    /** POST /campaigns (auth) body: CreateCampaign -> Campaign with server trust */
    createCampaign: (payload) => call('POST', '/campaigns', { auth: true, body: payload }),
    /** POST /donations -> {checkoutUrl, sessionId} (card + Stripe) or {receiptHash, entries} (simulated) */
    donate: ({ campaignId, allocations, tipMyr = 0, method, sponsorMatch = false }) =>
      // returnOrigin: where Stripe sends the donor back; the server uses it only when it is on its allowed list (API.md).
      call('POST', '/donations', { body: { campaignId, allocations, tipMyr, method, sponsorMatch, returnOrigin: window.location.origin } }),
    /** GET /donations/{sessionId} -> {status, receiptHash, entries} */
    getDonation: (sessionId) => call('GET', `/donations/${encodeURIComponent(sessionId)}`),
    /** GET /ledger (redacted) */
    getLedger: () => call('GET', '/ledger'),
    /** POST /admin/reset (auth, admin group, DEMO_MODE only) */
    resetDemo: () => call('POST', '/admin/reset', { auth: true }),
    /** GET /admin/alerts (auth, admin) -> [{campaign summary, trust}] for review + blocked appeals */
    adminAlerts: () => call('GET', '/admin/alerts', { auth: true }),

    // ---- S5: clinic panel, payouts, public payout receipt ----
    /** POST /clinic/claim (auth) {registration} -> {clinic, verified}; 404 registration_unknown */
    clinicClaim: ({ registration }) => call('POST', '/clinic/claim', { auth: true, body: { registration } }),
    /** POST /clinic/verify (auth, clinic) {registration} -> {clinic, released}; 422 registration_not_in_registry */
    clinicVerify: ({ registration }) => call('POST', '/clinic/verify', { auth: true, body: { registration } }),
    /** GET /clinic/me (auth, clinic) -> {clinic, appeals, payouts}; null when the caller has no clinic (403/404) */
    clinicMe: () =>
      call('GET', '/clinic/me', { auth: true }).catch((e) => {
        if (e instanceof ApiError && (e.status === 404 || errorCode(e) === 'clinic_not_claimed')) return null
        throw e
      }),
    /** POST /clinic/payouts (auth, clinic) {campaignId} -> Payout; 409 clinic_unverified | nothing_to_pay_out */
    clinicPayout: ({ campaignId }) => call('POST', '/clinic/payouts', { auth: true, body: { campaignId } }),
    /** GET /payouts/{id} -> Payout | null */
    getPayout: (id) =>
      call('GET', `/payouts/${encodeURIComponent(id)}`).catch((e) => {
        if (e instanceof ApiError && e.status === 404) return null
        throw e
      }),
  }
}
