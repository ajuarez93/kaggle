// Cognito hosted UI with PKCE, no SDK: Web Crypto for the verifier/challenge, fetch for the token
// endpoint, sessionStorage for the tokens. Only used when VITE_API_BASE is set (remote mode); the
// mock never asks anyone to sign in. Donors never sign in either: only rescuers and admins.
const DOMAIN = (import.meta.env.VITE_COGNITO_DOMAIN || '').replace(/\/$/, '')
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || ''
const SCOPE = 'openid email profile'
const TOKENS_KEY = 'pawtrust.auth.tokens'
const PKCE_KEY = 'pawtrust.auth.pkce'
const SKEW_MS = 60_000

export const redirectUri = () => import.meta.env.VITE_COGNITO_REDIRECT || `${window.location.origin}/auth/callback`
export const isAuthConfigured = () => Boolean(DOMAIN && CLIENT_ID)

const b64url = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const randomString = (n = 64) => b64url(crypto.getRandomValues(new Uint8Array(n)))
const sha256 = async (text) => crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))

const store = {
  get(key) {
    try {
      const raw = sessionStorage.getItem(key)
      return raw ? JSON.parse(raw) : null
    } catch {
      return null
    }
  },
  set(key, value) {
    try {
      if (value === null) sessionStorage.removeItem(key)
      else sessionStorage.setItem(key, JSON.stringify(value))
    } catch {
      /* private mode: the session simply does not persist */
    }
  },
}

/** Decode the payload of a JWT without verifying it (the API verifies; this is for display only). */
export function decodeJwt(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    return JSON.parse(atob(part.padEnd(part.length + ((4 - (part.length % 4)) % 4), '=')))
  } catch {
    return null
  }
}

function saveTokens(body, previous = null) {
  const tokens = {
    id_token: body.id_token,
    access_token: body.access_token,
    refresh_token: body.refresh_token || previous?.refresh_token || null,
    expires_at: Date.now() + Number(body.expires_in || 3600) * 1000,
  }
  store.set(TOKENS_KEY, tokens)
  return tokens
}

async function tokenRequest(params) {
  const res = await fetch(`${DOMAIN}/oauth2/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_id: CLIENT_ID, ...params }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body.error_description || body.error || `Token endpoint answered ${res.status}`)
  return body
}

/** Redirects to the hosted UI. `returnTo` is the in-app path to come back to after the callback. */
export async function signIn(returnTo = '/new') {
  if (!isAuthConfigured()) throw new Error('Sign-in is not configured (VITE_COGNITO_DOMAIN / VITE_COGNITO_CLIENT_ID).')
  const verifier = randomString(64)
  const state = randomString(16)
  store.set(PKCE_KEY, { verifier, state, returnTo })
  const q = new URLSearchParams({
    response_type: 'code',
    client_id: CLIENT_ID,
    redirect_uri: redirectUri(),
    scope: SCOPE,
    state,
    code_challenge_method: 'S256',
    code_challenge: b64url(await sha256(verifier)),
  })
  window.location.assign(`${DOMAIN}/oauth2/authorize?${q}`)
}

/** Called on /auth/callback. Exchanges the code and returns the path to go back to. */
export async function handleCallback(search = window.location.search) {
  const q = new URLSearchParams(search)
  if (q.get('error')) throw new Error(q.get('error_description') || q.get('error'))
  const code = q.get('code')
  const pkce = store.get(PKCE_KEY)
  store.set(PKCE_KEY, null)
  if (!code || !pkce) throw new Error('Missing authorization code or session; start the sign-in again.')
  if (q.get('state') !== pkce.state) throw new Error('State mismatch; start the sign-in again.')
  const body = await tokenRequest({ grant_type: 'authorization_code', code, redirect_uri: redirectUri(), code_verifier: pkce.verifier })
  saveTokens(body)
  return pkce.returnTo || '/new'
}

let refreshing = null
/** ID token for `Authorization: Bearer`; refreshes it when it is about to expire. Null when signed out. */
export async function getIdToken() {
  const t = store.get(TOKENS_KEY)
  if (!t?.id_token) return null
  if (t.expires_at - SKEW_MS > Date.now()) return t.id_token
  if (!t.refresh_token) {
    store.set(TOKENS_KEY, null)
    return null
  }
  refreshing ||= tokenRequest({ grant_type: 'refresh_token', refresh_token: t.refresh_token })
    .then((body) => saveTokens(body, t).id_token)
    .catch(() => {
      store.set(TOKENS_KEY, null)
      return null
    })
    .finally(() => { refreshing = null })
  return refreshing
}

export const isSignedIn = () => Boolean(store.get(TOKENS_KEY)?.id_token)
export const claims = () => {
  const t = store.get(TOKENS_KEY)
  return t?.id_token ? decodeJwt(t.id_token) : null
}
export const hasGroup = (g) => (claims()?.['cognito:groups'] || []).includes(g)
export const isAdmin = () => hasGroup('admin')
export const isClinic = () => hasGroup('clinic')

/** Clears the session and ends it at Cognito too. */
export function signOut() {
  store.set(TOKENS_KEY, null)
  store.set(PKCE_KEY, null)
  if (!isAuthConfigured()) return
  const q = new URLSearchParams({ client_id: CLIENT_ID, logout_uri: window.location.origin })
  window.location.assign(`${DOMAIN}/logout?${q}`)
}
