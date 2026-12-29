/**
 * Hosts store — saved backend hosts + currently active host + auth
 * credentials per host (L2 host token / L3 admin token / L4 user token).
 *
 * Each host entry:
 *   { id, name, url, token?, adminToken?, userToken?, pageKey?, currentUser? }
 *
 *   - ``id``          stable random key for list operations
 *   - ``name``        user-visible label (e.g. "Home server")
 *   - ``url``         ``http(s)://host:port`` — NO trailing slash, NO ``/api`` suffix.
 *                     ``api.js`` appends ``/api`` itself; ws helpers append ``/api/ws/...``.
 *   - ``token``       L2 host token sent as ``X-KT-Host-Token``.  Empty
 *                     when the host runs without ``host_token`` set.
 *   - ``adminToken``  L3 admin token sent as ``X-Admin-Token`` on config-
 *                     mutating routes.  Only meaningful when the host has
 *                     ``admin_token`` enabled.
 *   - ``userToken``   L4 user API token sent as ``Authorization: Bearer``.
 *                     Set on successful login; cleared on logout.
 *   - ``pageKey``     proves that the host allowed this page, sent as
 *                     ``X-KT-Page-Key``.  Only a host without a login that
 *                     lies at another address than the page asks for it.
 *   - ``ownPage``     a computer that the app of a phone opens at its own
 *                     address (``platform/device/phoneApp.js``).  It is never
 *                     the active host: this page sends it no requests.
 *   - ``currentUser`` { id, username, role } snapshot of the logged-in
 *                     user.  Mirrored from ``GET /api/auth/me`` for the
 *                     user menu / AuthGate; cleared on logout.
 *
 * The store persists to localStorage under ``kt.hosts.v1``.  The
 * shape carries an integer ``schema`` so future migrations can
 * detect and upgrade.
 *
 *   schema 1 → 2: added adminToken / userToken / currentUser fields.
 *     Migration is lossless — missing fields default to ``""`` / null.
 *
 * ``page`` holds the host and admin token of the server the page came
 * from. It is an extra field of schema 2, as ``pageKey`` and ``ownPage``
 * are: older pages ignore it.
 *
 * Active host semantics:
 *
 *   - ``activeHostId === null`` means **same-origin mode** — the
 *     frontend talks to its own origin via relative ``/api``, with the
 *     tokens of ``page`` and the login cookie of the browser.
 *   - ``activeHostId === <id>`` means **remote mode** — requests and
 *     WebSocket helpers route to that host's URL.
 *
 * Auth credential precedence (higher level wins for the Authorization
 * slot):
 *
 *   - ``userToken`` present → sent as ``Authorization: Bearer``
 *     (L4 user identity).  L2 host token continues to be sent in its
 *     dedicated ``X-KT-Host-Token`` header.
 *   - no ``userToken`` → ``Authorization`` is omitted; L2 alone gates
 *     the request via ``X-KT-Host-Token``.
 *   - ``adminToken`` is orthogonal — sent on its own ``X-Admin-Token``
 *     header when present, regardless of L4 state.
 */

import { defineStore, getActivePinia } from "pinia"

import { pageOrigin } from "@/platform/hosts/pageOrigin"

export const HOSTS_KEY = "kt.hosts.v1"
const STORAGE_SCHEMA = 2

/** Generate a stable random host id (no crypto-randomness needed
 *  — it's a client-local key, not a security boundary). */
function _newId() {
  return "h_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36)
}

/** Normalise a user-typed URL: trim, strip trailing slash, strip
 *  trailing ``/api``.  We append ``/api`` in api.js, so the stored
 *  form is the bare origin. */
export function normaliseHostUrl(input) {
  if (!input) return ""
  let u = String(input).trim()
  // Strip trailing slashes
  while (u.endsWith("/")) u = u.slice(0, -1)
  // Strip a trailing /api if the user pasted it (common confusion)
  if (u.endsWith("/api")) u = u.slice(0, -4)
  return u
}

/** Coerce a persisted host record into the current schema, filling in
 *  any missing optional fields with their empty defaults.  Used both
 *  on load (schema migration) and on add (defensive shape). */
function _normaliseHost(h) {
  return {
    id: String(h.id),
    name: String(h.name || ""),
    url: String(h.url || ""),
    token: typeof h.token === "string" ? h.token : "",
    adminToken: typeof h.adminToken === "string" ? h.adminToken : "",
    userToken: typeof h.userToken === "string" ? h.userToken : "",
    pageKey: typeof h.pageKey === "string" ? h.pageKey : "",
    ownPage: h.ownPage === true,
    currentUser: h.currentUser && typeof h.currentUser === "object" ? h.currentUser : null,
  }
}

const _normalisePage = (page) => ({
  token: typeof page?.token === "string" ? page.token : "",
  adminToken: typeof page?.adminToken === "string" ? page.adminToken : "",
})

const _nothingPersisted = () => ({ hosts: [], activeHostId: null, page: _normalisePage(null) })

// The server this window is on, "" being the page's own: another window may be on another one.
const WINDOW_KEY = "kt.hosts.window"

function _hostOfWindow() {
  try {
    return sessionStorage.getItem(WINDOW_KEY)
  } catch (_err) {
    return null
  }
}

function _keepHostOfWindow(id) {
  try {
    sessionStorage.setItem(WINDOW_KEY, id || "")
  } catch (_err) {
    // After a reload the window is on the server that was chosen last.
  }
}

function _loadPersisted() {
  if (typeof localStorage === "undefined") return _nothingPersisted()
  try {
    const raw = localStorage.getItem(HOSTS_KEY)
    if (!raw) return _nothingPersisted()
    const parsed = JSON.parse(raw)
    // Accept schemas 1 and 2; both share the same field layout, only
    // optional auth fields differ — ``_normaliseHost`` fills in the
    // missing ones with empty defaults.
    if (!parsed || !(parsed.schema === 1 || parsed.schema === 2)) return _nothingPersisted()
    const hosts = Array.isArray(parsed.hosts)
      ? parsed.hosts.filter(_isValidHost).map(_normaliseHost)
      : []
    const wanted = _hostOfWindow() ?? parsed.activeHostId
    const activeHostId = hosts.some((h) => h.id === wanted) ? wanted : null
    return { hosts, activeHostId, page: _normalisePage(parsed.page) }
  } catch (_err) {
    return _nothingPersisted()
  }
}

function _isValidHost(h) {
  return h && typeof h.id === "string" && typeof h.url === "string" && typeof h.name === "string"
}

// Whether this browser holds what the page last wanted to keep.
let _kept = true

function _persist(state) {
  if (typeof localStorage === "undefined") return
  try {
    localStorage.setItem(
      HOSTS_KEY,
      JSON.stringify({
        schema: STORAGE_SCHEMA,
        hosts: state.hosts,
        activeHostId: state.activeHostId,
        page: state.page,
      }),
    )
    _kept = true
  } catch (_err) {
    _kept = false
    // Quota exceeded / private mode — best-effort only.  The store
    // remains usable in-memory for the current session.
  }
}

/** The server in use, also before the page has its stores; null is the one it came from. */
export function activeHostNow() {
  return getActivePinia() ? useHostsStore().activeHostId : _loadPersisted().activeHostId
}

export const useHostsStore = defineStore("hosts", {
  state: () => {
    const persisted = _loadPersisted()
    return {
      hosts: persisted.hosts,
      activeHostId: persisted.activeHostId,
      page: persisted.page,
    }
  },

  getters: {
    /** Currently active host object, or null for same-origin mode. */
    activeHost: (state) =>
      state.activeHostId ? state.hosts.find((h) => h.id === state.activeHostId) || null : null,

    /** The page's own server as a host with the tokens saved for it. */
    pageHost: (state) => ({
      id: null,
      name: "",
      url: typeof window === "undefined" ? "" : pageOrigin(),
      token: state.page.token,
      adminToken: state.page.adminToken,
      userToken: "",
      currentUser: null,
    }),

    /** The host whose tokens go with each request: the active one or the page's own. */
    loginHost() {
      return this.activeHost || this.pageHost
    },

    /** Base URL of requests — ``""`` (same-origin) or ``http(s)://host:port``. */
    activeBaseURL() {
      return this.activeHost ? this.activeHost.url : ""
    },

    /** L2 host token for the active host, or ``""``. */
    activeToken() {
      return this.loginHost.token || ""
    },

    /** L3 admin token for the active host, or ``""``. */
    activeAdminToken() {
      return this.loginHost.adminToken || ""
    },

    /** L4 user API token for the active host, or ``""``. */
    activeUserToken() {
      return this.activeHost ? this.activeHost.userToken || "" : ""
    },

    /** Logged-in user dict for the active host, or ``null``. */
    activeUser() {
      return this.activeHost ? this.activeHost.currentUser || null : null
    },

    /** True when we're talking to the frontend's own origin (default
     *  for ``kt serve`` and the bundled-with-its-own-backend case). */
    isSameOrigin: (state) => state.activeHostId === null,
  },

  actions: {
    /** Whether the login this page uses on the active host is still the saved one. */
    loginIsSaved() {
      const saved = _loadPersisted().hosts.find((host) => host.id === this.activeHostId)
      return !this.activeHostId || saved?.userToken === this.activeUserToken
    },

    /** Adopt credentials already persisted by another window without writing them back. */
    reloadFromStorage() {
      this._adopt(_loadPersisted())
    },
    _adopt({ hosts, activeHostId, page }) {
      const next = { hosts, activeHostId, page }
      const known = { hosts: this.hosts, activeHostId: this.activeHostId, page: this.page }
      if (JSON.stringify(next) !== JSON.stringify(known)) this.$patch(next)
    },
    /** Take over what another window saved since; the host of this window stays its own. */
    _takeSaved() {
      if (!_kept || typeof localStorage === "undefined" || !localStorage.getItem(HOSTS_KEY)) return
      const { hosts, page } = _loadPersisted()
      const active = hosts.some((h) => h.id === this.activeHostId) ? this.activeHostId : null
      this._adopt({ hosts, activeHostId: active, page })
    },
    /** Add a host.  Returns the new host's id.  Duplicates (same
     *  normalised URL) replace the existing entry's name/token but
     *  keep the same id, so a re-add via QR doesn't accumulate.
     *
     *  ``adminToken`` and ``userToken`` are accepted on add too —
     *  they're optional and default to empty strings.  We do NOT
     *  clobber existing user-token state on a duplicate-URL add
     *  unless the caller explicitly passes a new value (e.g. via
     *  ``login()``), since re-adding a host shouldn't silently log
     *  out the existing session. */
    addHost({ name, url, token, adminToken, userToken, pageKey, ownPage }) {
      const normUrl = normaliseHostUrl(url)
      if (!normUrl) throw new Error("Host URL is required")
      const trimmedName = (name || "").trim() || normUrl
      const trimmedToken = (token || "").trim()
      const trimmedAdmin = (adminToken || "").trim()
      const trimmedUser = (userToken || "").trim()
      this._takeSaved()
      const existing = this.hosts.find((h) => h.url === normUrl)
      if (existing) {
        existing.name = trimmedName
        existing.token = trimmedToken
        if (adminToken !== undefined) existing.adminToken = trimmedAdmin
        if (userToken !== undefined) existing.userToken = trimmedUser
        if (pageKey) existing.pageKey = pageKey
        existing.ownPage = Boolean(ownPage)
        _persist(this.$state)
        return existing.id
      }
      const id = _newId()
      this.hosts.push({
        id,
        name: trimmedName,
        url: normUrl,
        token: trimmedToken,
        adminToken: trimmedAdmin,
        userToken: trimmedUser,
        pageKey: pageKey || "",
        ownPage: Boolean(ownPage),
        currentUser: null,
      })
      _persist(this.$state)
      return id
    },

    /** Remove a host by id.  Clears active selection if it was
     *  pointing at the removed host. */
    removeHost(id) {
      this._takeSaved()
      const idx = this.hosts.findIndex((h) => h.id === id)
      if (idx === -1) return false
      this.hosts.splice(idx, 1)
      if (this.activeHostId === id) this.activeHostId = null
      _persist(this.$state)
      return true
    },

    /** The app of the phone keeps the computers, as `[{ url, name }]`: this list follows it. */
    followApp(computers) {
      this._takeSaved()
      const known = new Map(this.hosts.filter((h) => h.ownPage).map((h) => [h.url, h]))
      this.hosts = [
        ...computers.map(({ url, name }) =>
          _normaliseHost({ id: _newId(), url, ownPage: true, ...known.get(url), name }),
        ),
        ...this.hosts.filter((h) => !h.ownPage),
      ]
      _persist(this.$state)
    },

    /** Switch active host.  Passing ``null`` reverts to same-origin
     *  mode.  Unknown ids are coerced to ``null`` for safety. */
    setActive(id) {
      this._takeSaved()
      if (id === null || id === undefined) {
        this.activeHostId = null
      } else if (this.hosts.some((h) => h.id === id)) {
        this.activeHostId = id
      } else {
        this.activeHostId = null
      }
      this.stay()
      _persist(this.$state)
    },

    /** Keep this window on its server over a reload, whatever another one chooses. */
    stay() {
      _keepHostOfWindow(this.activeHostId)
    },

    /** Replace name / token / adminToken / pageKey on an existing host (URL is
     *  immutable — to "rename a URL" the user removes + re-adds).
     *  User token + currentUser are managed via the dedicated
     *  ``setUserSession`` / ``clearUserSession`` actions so the login
     *  flow's intent is explicit. A ``null`` id is the page's own
     *  server, which has tokens but no name of its own. */
    updateHost(id, { name, token, adminToken, pageKey }) {
      this._takeSaved()
      if (id === null) {
        if (typeof token === "string") this.page.token = token.trim()
        if (typeof adminToken === "string") this.page.adminToken = adminToken.trim()
        _persist(this.$state)
        return true
      }
      const host = this.hosts.find((h) => h.id === id)
      if (!host) return false
      if (typeof name === "string") host.name = name.trim() || host.url
      if (typeof token === "string") host.token = token.trim()
      if (typeof adminToken === "string") host.adminToken = adminToken.trim()
      if (typeof pageKey === "string") host.pageKey = pageKey
      _persist(this.$state)
      return true
    },

    /** Record a successful L4 login on the given host.  Stores the
     *  bearer token plus a snapshot of the user dict so the user
     *  menu can render without a per-mount ``GET /api/auth/me`` call.
     *  Passing ``id=null`` updates the same-origin pseudo-host
     *  semantics: we cannot persist a same-origin login (there's no
     *  host record), so callers must hold that in the auth store
     *  instead.  Returns true when persisted. */
    setUserSession(id, { userToken, user }) {
      this._takeSaved()
      const host = this.hosts.find((h) => h.id === id)
      if (!host) return false
      host.userToken = typeof userToken === "string" ? userToken.trim() : ""
      host.currentUser = user && typeof user === "object" ? { ...user } : null
      _persist(this.$state)
      return true
    },

    /** Clear the L4 session on the given host. */
    clearUserSession(id) {
      this._takeSaved()
      const host = this.hosts.find((h) => h.id === id)
      if (!host) return false
      host.userToken = ""
      host.currentUser = null
      _persist(this.$state)
      return true
    },
  },
})

/** Test-only escape hatch — clears localStorage so each test starts
 *  with a fresh persisted state. */
export function _resetHostsStorageForTests() {
  if (typeof localStorage === "undefined") return
  try {
    localStorage.removeItem(HOSTS_KEY)
  } catch (_err) {
    // ignore
  }
}
