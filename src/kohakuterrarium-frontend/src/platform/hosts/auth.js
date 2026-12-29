/**
 * Auth store — caches per-host ``/api/auth/capabilities`` + drives the
 * L4 login / logout flow + remembers the latest L3 admin-prompt request.
 *
 * Why a separate store from ``platform/hosts/hosts``:
 *
 *   - ``hosts`` persists user-typed credentials (L2 host token / L3
 *     admin token) and the L4 session that survives across reloads.
 *   - ``auth`` is the *runtime* layer: what does the active host
 *     ADVERTISE it has enabled (capabilities response)?  Is there a
 *     pending admin-token prompt?  Is the AuthGate visible?  None of
 *     that survives a reload — it's reconstructed on app boot from
 *     the persisted host record + a fresh capabilities probe.
 *
 * Capabilities shape (from the backend ``/api/auth/capabilities``):
 *
 *     {
 *       "host_token":  { "enabled": bool, "loopback_bypass": bool },
 *       "admin_token": { "enabled": bool },
 *       "multi_user":  { "enabled": bool, "mode": "off"|"optional"|"required",
 *                        "registration": "open"|"invite_only"|"admin_only" }
 *     }
 *
 * Mental model: "higher level auth has priority" — the capabilities
 * response tells us which layers are active so the UI knows which
 * prompts to surface.  The api.js interceptor handles the actual
 * header injection per request; this store is the source of truth for
 * "what does the host want from us right now."
 */

import { defineStore } from "pinia"

import { useHostsStore } from "@/platform/hosts/hosts"
import http from "@/platform/api/client"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { probeHost } from "@/platform/hosts/probe"
import { isLeaving } from "@/platform/navigation/touchHistory"
import { forgetUnsentWork } from "@/platform/prefs/unsentWork"

/** What a host asks for; the answer is being typed while one of these is its status. */
const QUESTIONS = ["page", "token", "login"]

/** Default capabilities snapshot — used when no probe has run yet, or
 *  when the probe failed (e.g. host unreachable).  Conservative
 *  defaults treat every layer as ``off`` so the UI doesn't pre-
 *  prompt for credentials before we know the host wants them. */
function _defaultCapabilities() {
  return {
    host_token: { enabled: false, loopback_bypass: true },
    admin_token: { enabled: false },
    multi_user: { enabled: false, mode: "off", registration: "admin_only" },
  }
}

/** The host as requests address it: the page's own server by relative paths. */
const _addressed = (host) => (host.id === null ? { ...host, url: "" } : host)

/** What a request needs before a login: the host token, and the key of an allowed page. */
const _hostTokenHeader = ({ token, pageKey }) => hostHeaders({ token, pageKey })

export const useAuthStore = defineStore("auth", {
  state: () => ({
    /** Capabilities for the currently active host, keyed by hostId
     *  (``"_same_origin"`` for null active host).  We cache so a host
     *  switch keeps what it knew until ``check()`` has asked again. */
    capabilitiesByHost: {},
    /** What the last ``check()`` found per host: a status of ``platform/hosts/probe``. */
    statusByHost: {},
    /** What a host without an administrator says per host: ``"make"`` one here, or ``"ask"``. */
    firstAdminByHost: {},
    /** What each host calls itself. */
    nameByHost: {},
    /** Host → true once this page could use it. */
    openedByHost: {},
    /** Pending host-token prompt: { promise, resolve, reject, hostKey } while
     *  requests wait for the token the gate asks for. */
    pendingHostPrompt: null,
    /** Pending L3 admin-prompt: { resolve, reject, hostId } when an
     *  interceptor is awaiting a fresh adminToken. */
    pendingAdminPrompt: null,
    /** Pending L4 login prompt: { resolve, reject } when an interceptor is
     *  awaiting login. */
    pendingLoginPrompt: null,
    /** Whether the active host is being asked for the first time how it takes logins. */
    learning: false,
    /** Settles once the active host has turned accounts on or off, while it does. */
    changing: null,
    /** True after the first check of a host — components can use this to
     *  hold UI until we know what's on. */
    ready: false,
    /** The invitation of the link this page was opened with. */
    invitation: "",
    /** L4 identity for SAME-ORIGIN mode.  Remote hosts persist the
     *  logged-in user on their host record (``hosts.activeUser``);
     *  same-origin has no host record, so the ``GET /me`` snapshot
     *  lives here in the runtime store.  Reset on logout / 401. */
    sameOriginUser: null,
  }),

  getters: {
    /** Stable key for the active host (or ``_same_origin``). */
    _activeKey() {
      const hosts = useHostsStore()
      return hosts.activeHostId || "_same_origin"
    },

    /** What the active host calls itself, ``""`` until it has said so. */
    hostName() {
      return this.nameByHost[this._activeKey] || ""
    },

    /** Capabilities for the active host — defaults if not yet
     *  probed. */
    capabilities() {
      return this.capabilitiesByHost[this._activeKey] || _defaultCapabilities()
    },

    /** True when the active host has multi-user enabled (any mode). */
    multiUserEnabled() {
      return !!this.capabilities.multi_user?.enabled
    },

    /** ``off`` | ``optional`` | ``required``. */
    multiUserMode() {
      return this.capabilities.multi_user?.mode || "off"
    },

    /** ``open`` | ``invite_only`` | ``admin_only``. */
    registrationMode() {
      return this.capabilities.multi_user?.registration || "admin_only"
    },

    /** Whom to ask, in the words of an administrator, or ``""``. */
    contact() {
      return this.capabilities.contact || ""
    },

    /** ``"make"`` or ``"ask"`` while accounts are on and nobody manages them, else ``""``. */
    firstAdmin() {
      return this.firstAdminByHost[this._activeKey] || ""
    },

    /** True when L3 is configured on the active host. */
    adminTokenEnabled() {
      return !!this.capabilities.admin_token?.enabled
    },

    /** True when L2 is configured on the active host. */
    hostTokenEnabled() {
      return !!this.capabilities.host_token?.enabled
    },

    /** What the page needs before it can show anything of the active host:
     *  ``"token"`` or ``"login"``; for another server also ``"page"`` (it does
     *  not know this website) or why it cannot be used (``"unreachable"``, ``"mixed"``, ``"notKt"``); else ``""``. */
    gate() {
      if (this.changing) return ""
      const status = this.statusByHost[this._activeKey] || "ok"
      if (status === "ok") return ""
      if (status === "token" || status === "login") return status
      return this._activeKey === "_same_origin" ? "" : status
    },

    /** Whether a login is asked for over the page, on a host that also works without one. While
     *  it is not known whether this is one, no form comes: the gate would put its own in its place.
     *  Nor does one on a page that is being loaded again. */
    asksOverPage() {
      return !!this.pendingLoginPrompt && !this.gate && !this.learning && !isLeaving.value
    },

    /** The logged-in user for the active host, or ``null``.  Remote
     *  hosts persist this on the host record; same-origin (cookie)
     *  keeps it in ``sameOriginUser`` since there's no host record to
     *  attach to.  Populated by ``check`` on boot + after login. */
    currentUser() {
      const hosts = useHostsStore()
      if (hosts.activeHostId) return hosts.activeUser
      return this.sameOriginUser
    },

    /** Whether the server of this page did not answer, so that nobody said who is logged in there. */
    sameOriginUnknown() {
      return !this.sameOriginUser && this.statusByHost._same_origin === "unreachable"
    },

    /** True when the active host has multi-user enabled AND the current
     *  user's role is ``admin``.  This is the ONLY gate for the admin
     *  portal — the backend enforces the same (``_require_admin`` on the
     *  current user); the L3 admin token does NOT unlock user
     *  management. */
    isAdmin() {
      return this.multiUserEnabled && this.currentUser?.role === "admin"
    },

    /** Whether the active host has said what logins it asks for. */
    hostKnown() {
      return !!this.capabilitiesByHost[this._activeKey]
    },

    /** Whether this page may change what every user of the host shares: keys,
     *  models, packages, MCP servers and updates. */
    mayChangeHost() {
      return !this.multiUserEnabled || this.isAdmin || !!useHostsStore().activeAdminToken
    },

    /** Whether the host refuses those changes and takes no admin token for them either. */
    refusedForGood() {
      return !this.mayChangeHost && !this.capabilities.admin_token?.enabled
    },
  },

  actions: {
    /** Ask the active host whether it answers, what it advertises and whether
     *  the saved logins are good, and keep the answer: capabilities, status,
     *  and who is logged in. Without an answer the known user stays, and so does
     *  a question the page asks. Returns the probe's answer. */
    async check() {
      const hosts = useHostsStore()
      const key = this._activeKey
      const answer = await probeHost(_addressed(hosts.loginHost))
      if (key !== this._activeKey) return answer
      this.ready = true
      if (answer.status === "unreachable" && QUESTIONS.includes(this.statusByHost[key]))
        return answer
      this.capabilitiesByHost = {
        ...this.capabilitiesByHost,
        [key]: answer.capabilities || this.capabilitiesByHost[key] || _defaultCapabilities(),
      }
      this.firstAdminByHost = { ...this.firstAdminByHost, [key]: answer.firstAdmin || "" }
      if (answer.name) this.nameByHost = { ...this.nameByHost, [key]: answer.name }
      if (answer.user !== undefined) this._keepUser(hosts.activeHost, answer.user)
      this._setStatus(key, answer.status)
      return answer
    },

    _keepUser(active, user) {
      const hosts = useHostsStore()
      if (!active) this.sameOriginUser = user
      else if (user) hosts.setUserSession(active.id, { userToken: active.userToken, user })
      else if (active.userToken) hosts.clearUserSession(active.id)
    },

    /** The active host refused a request because it does not know this website (any more). */
    notePageRefused() {
      if (this._activeKey !== "_same_origin") this._setStatus(this._activeKey, "page")
    },

    /** Whoever waits for a login of this host goes on or gives up with it. */
    _setStatus(key, status) {
      this.statusByHost = { ...this.statusByHost, [key]: status }
      if (status === "ok") this.openedByHost = { ...this.openedByHost, [key]: true }
      const pending = this.pendingHostPrompt
      if (!pending || (pending.hostKey === key && status === "token")) return
      this.pendingHostPrompt = null
      if (pending.hostKey === key && status !== "unreachable") pending.resolve()
      else pending.reject(new Error("host token prompt cancelled"))
    },

    /** Test ``token`` with the active host and save it when it is right.
     *  Returns the probe's answer; ``status: "token"`` means it is not. */
    async submitHostToken(token) {
      const hosts = useHostsStore()
      const answer = await probeHost({ ..._addressed(hosts.loginHost), token })
      if (answer.status !== "ok" && answer.status !== "login") return answer
      hosts.updateHost(hosts.activeHostId, { token })
      await this.check()
      return answer
    },

    /** Wait until the gate got the host token. ``sent`` is the token of the
     *  refused request; one saved since then is tried at once. */
    requestHostToken(sent = "") {
      const hosts = useHostsStore()
      if ((hosts.loginHost.token || "") !== sent) return Promise.resolve()
      if (!this.pendingHostPrompt) {
        const pending = { hostKey: this._activeKey }
        pending.promise = new Promise((resolve, reject) =>
          Object.assign(pending, { resolve, reject }),
        )
        this.pendingHostPrompt = pending
        this.statusByHost = { ...this.statusByHost, [this._activeKey]: "token" }
      }
      return this.pendingHostPrompt.promise
    },

    /** L4 login.  Posts to ``/api/auth/login`` with
     *  ``client_kind: "api"`` when talking to a remote host (CORS
     *  forbids cookies under ``allow_origins=["*"]`` so we MUST get
     *  the credential in the response body).  Same-origin requests
     *  use ``"browser"`` so we don't pollute the DB with unused
     *  auto-tokens — the cookie alone gates same-origin subsequent
     *  requests.  On success, stores the token + user on the active
     *  host record (remote case only — same-origin has no host
     *  record to attach to).
     *
     *  ``host`` logs in to another host than the active one. For a host
     *  without an id, one that is not saved yet, the caller keeps the token.
     *
     *  Returns ``{ user, expires_at, token? }`` on success; throws on
     *  failure.  Callers (LoginPane) format the error via
     *  ``error.response.data.detail``.
     */
    async login({ username, password, host = null }) {
      const hosts = useHostsStore()
      const target = _addressed(host || hosts.loginHost)
      const remote = target.id !== null
      const clientKind = remote ? "api" : "browser"
      const url = `${target.url}/api/auth/login`
      // L2 must still pass during the login call — capabilities is
      // ungated, but ``/login`` is not.
      const headers = _hostTokenHeader(target)
      const config = { headers, timeout: 30000 }
      const { data } = await http.post(url, { username, password, client_kind: clientKind }, config)
      this._keepLogin(target, data)
      if (target.id === hosts.activeHostId) this._loggedIn()
      return data
    },

    /** L4 registration.  Same shape as ``login`` plus optional
     *  ``invitationToken`` for invite-only hosts. */
    register({ username, password, invitationToken = "", host = null }) {
      const account = { username, password, invitation_token: invitationToken }
      return this._makeAccount("register", host, account)
    },

    /** Make the first administrator of a server that says ``firstAdmin: "make"``. */
    makeFirstAdmin({ username, password, host = null }) {
      return this._makeAccount("first-admin", host, { username, password })
    },

    async _makeAccount(route, host, account) {
      const hosts = useHostsStore()
      const target = _addressed(host || hosts.loginHost)
      const remote = target.id !== null
      const clientKind = remote ? "api" : "browser"
      const url = `${target.url}/api/auth/${route}`
      const headers = {
        ...hostHeaders({ adminToken: target.adminToken }),
        ..._hostTokenHeader(target),
      }
      const body = { ...account, client_kind: clientKind }
      const config = { headers, timeout: 30000 }
      const { data } = await http.post(url, body, config)
      this._keepLogin(target, data)
      this.invitation = ""
      if (target.id === hosts.activeHostId) this._loggedIn()
      return data
    },

    /** Keep a login a server answered with: on the saved host, else here, where the cookie carries it. */
    _keepLogin(target, data) {
      if (target.id === null) this.sameOriginUser = data?.user || null
      else if (data?.token)
        useHostsStore().setUserSession(target.id, { userToken: data.token, user: data.user })
    },

    /** Turn accounts of the active host on or off with `turn(clientKind)`. Until it has
     *  answered nobody is asked for a login: the page gets its own with the answer. */
    async changeAccounts(turn) {
      const hosts = useHostsStore()
      const target = _addressed(hosts.loginHost)
      let changed
      this.changing = new Promise((resolve) => (changed = resolve))
      try {
        const data = await turn(target.id === null ? "browser" : "api")
        if (data?.user) this._keepLogin(target, data)
        else this._keepUser(hosts.activeHost, null)
      } finally {
        this.changing = null
        changed()
      }
    },

    /** Ask for the new account an invitation link is for. */
    async openInvitation() {
      if (!this.invitation || this.gate || this.currentUser || !this.multiUserEnabled) return
      if (useHostsStore().activeHostId) return
      await this.requestLogin().catch(() => {})
    },

    /** The gate opens and whoever waits for the login goes on. */
    _loggedIn() {
      this.firstAdminByHost = { ...this.firstAdminByHost, [this._activeKey]: "" }
      this._setStatus(this._activeKey, "ok")
      this.resolveLoginPrompt()
    },

    /** L4 logout.  Best-effort call to ``/api/auth/logout`` so the
     *  server invalidates its session row (the cookie path), then
     *  clears the locally stored bearer + user record so subsequent
     *  requests go anonymous.  Errors are swallowed — local state
     *  always clears. ``host`` logs out of another host than the active one.
     *  After a logout of the active host the page has to be loaded again. */
    async logout(host = null) {
      const hosts = useHostsStore()
      const target = _addressed(host || hosts.loginHost)
      const remote = target.id !== null
      // Same-origin always calls (cookie session drop); remote only when
      // we hold a bearer.
      if (!remote || target.userToken) {
        const headers = _hostTokenHeader(target)
        if (target.userToken) headers.Authorization = `Bearer ${target.userToken}`
        const config = { headers, timeout: 10000 }
        try {
          await http.post(`${target.url}/api/auth/logout`, {}, config)
        } catch (_err) {
          // Best-effort — local clear below always happens.
        }
      }
      if (remote) hosts.clearUserSession(target.id)
      else this.sameOriginUser = null
      if (target.id !== hosts.activeHostId) return
      await forgetUnsentWork(target.id)
      if (this.multiUserMode === "required")
        this.statusByHost = { ...this.statusByHost, [this._activeKey]: "login" }
    },

    /** Record an L3 admin token.  Stored on the active host so future
     *  config-mutating requests carry it. */
    setAdminToken(token) {
      const hosts = useHostsStore()
      hosts.updateHost(hosts.activeHostId, { adminToken: token })
    },

    /** Save ``token`` as the admin token of the active host, unless the host
     *  says it is wrong; returns whether it was saved. */
    async submitAdminToken(token) {
      const hosts = useHostsStore()
      const answer = await probeHost({ ..._addressed(hosts.loginHost), adminToken: token })
      if (answer.adminToken === "wrong") return false
      this.setAdminToken(token)
      return true
    },

    /** Open an admin-token prompt.  Returns a promise the caller
     *  awaits.  ``AdminTokenModal`` calls ``submitAdminToken`` then
     *  ``resolveAdminPrompt`` to release the awaiter; cancel resolves
     *  with a rejection. */
    requestAdminToken() {
      const hosts = useHostsStore()
      const activeId = hosts.activeHostId
      if (this.pendingAdminPrompt) {
        // Coalesce concurrent prompts — one modal, every awaiter
        // shares the resolution.
        return this.pendingAdminPrompt.promise
      }
      let resolveFn, rejectFn
      const promise = new Promise((resolve, reject) => {
        resolveFn = resolve
        rejectFn = reject
      })
      this.pendingAdminPrompt = {
        promise,
        resolve: resolveFn,
        reject: rejectFn,
        hostId: activeId,
      }
      // Return via the stored slot so both the first caller and any
      // coalesced subsequent callers get the SAME object reference —
      // Pinia proxies the value once it lands in state, and returning
      // the raw ``promise`` here would diverge from the proxied
      // ``this.pendingAdminPrompt.promise`` future callers receive.
      return this.pendingAdminPrompt.promise
    },

    /** Resolve the pending admin prompt — called by the modal after
     *  ``setAdminToken``. */
    resolveAdminPrompt() {
      if (!this.pendingAdminPrompt) return
      this.pendingAdminPrompt.resolve()
      this.pendingAdminPrompt = null
    },

    /** Reject the pending admin prompt — modal cancelled. */
    rejectAdminPrompt() {
      if (!this.pendingAdminPrompt) return
      const reject = this.pendingAdminPrompt.reject
      this.pendingAdminPrompt = null
      reject(new Error("admin token prompt cancelled"))
    },

    async _learnAccounts() {
      if (this.learning) return
      this.learning = true
      try {
        await this.check()
      } finally {
        this.learning = false
      }
    },

    /** Open the login prompt (used by AuthGate / 401 interceptor). */
    requestLogin() {
      if (this.changing) return this.changing
      // Accounts are new to this page, which then has to know how they are made.
      if (!this.multiUserEnabled) this._learnAccounts()
      // Without a login nothing of this host works, so the gate asks for it.
      if (this.multiUserMode === "required")
        this.statusByHost = { ...this.statusByHost, [this._activeKey]: "login" }
      if (this.pendingLoginPrompt) {
        return this.pendingLoginPrompt.promise
      }
      let resolveFn, rejectFn
      const promise = new Promise((resolve, reject) => {
        resolveFn = resolve
        rejectFn = reject
      })
      this.pendingLoginPrompt = { promise, resolve: resolveFn, reject: rejectFn }
      // See ``requestAdminToken`` — return via the stored slot so the
      // ref identity matches subsequent coalesced calls.
      return this.pendingLoginPrompt.promise
    },

    /** Resolve the pending login prompt without going through
     *  ``login`` (e.g. the user dismissed the modal after a cookie
     *  session already became valid).  Normally ``login``/``register``
     *  resolve it themselves on success. */
    resolveLoginPrompt() {
      if (!this.pendingLoginPrompt) return
      this.pendingLoginPrompt.resolve()
      this.pendingLoginPrompt = null
    },

    /** Reject the pending login prompt — modal cancelled.  Lets the
     *  awaiting api.js interceptor reject the original request instead
     *  of hanging forever. */
    rejectLoginPrompt() {
      if (!this.pendingLoginPrompt) return
      const reject = this.pendingLoginPrompt.reject
      this.pendingLoginPrompt = null
      reject(new Error("login prompt cancelled"))
    },
  },
})
