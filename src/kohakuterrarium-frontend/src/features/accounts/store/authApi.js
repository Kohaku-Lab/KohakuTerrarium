/**
 * L4 auth feature HTTP wrappers — thin axios pass-throughs to
 * ``/api/auth/*`` for the *authenticated* surface (account self-service
 * + admin management).
 *
 * Lives separately from platform/api/api.js (same rationale as
 * features/catalog/store/marketplaceApi.js): that file is large and its per-host axios
 * interceptor already routes baseURL + injects the L2/L3/L4 headers, so
 * these wrappers get the right host + credentials for free.  Re-uses the
 * shared axios instance via the default export.
 *
 * NOT covered here (handled in platform/hosts/auth.js via *raw* axios so they
 * bypass the 401-> login-modal interceptor and can set per-host base +
 * client_kind + withCredentials): ``capabilities`` / ``login`` /
 * ``register`` / ``logout`` / ``me``.  Everything below is an ordinary
 * authenticated call that SHOULD ride the shared interceptor — if the
 * session expired mid-action, the 401 -> login prompt is the desired
 * behaviour.
 *
 * Path prefix is ``/auth`` (NOT ``/api/auth``) — api.js prepends ``/api``.
 */

import api from "@/platform/api/api"

const PREFIX = "/auth"

export const authApi = {
  // ── Whether there are accounts, for whoever runs the server ────
  /** `{ on, given, administrators }`; `given`: the start of the server decides. */
  readAccounts: async () => (await api.get(`${PREFIX}/accounts`)).data,

  /** Have everybody log in; answers like a login. What runs is moved first, which may take long. */
  turnAccountsOn: async (administrator) =>
    (await api.post(`${PREFIX}/accounts/on`, administrator, { timeout: 0 })).data,

  turnAccountsOff: async () =>
    (await api.post(`${PREFIX}/accounts/off`, null, { timeout: 0 })).data,

  // ── Account self-service (current user) ────────────────────────
  /** Change the current user's password; a wrong current one is a 401. Every other browser
   *  login ends: `{ ended, left }`, how many, and the programs and tokens that still get in. */
  async changePassword({ currentPassword, newPassword }) {
    const { data } = await api.post(`${PREFIX}/me/password`, {
      current_password: currentPassword,
      new_password: newPassword,
    })
    return data
  },

  /** Where the account is logged in, `[{ id, kind, name, created_at, last_used_at, this }]`;
   *  `kind` is `browser`, `program` or `token`. */
  listLogins: async () => (await api.get(`${PREFIX}/logins`)).data.logins || [],

  endLogin: async (id) => (await api.delete(`${PREFIX}/logins/${encodeURIComponent(id)}`)).data,

  /** List the current user's API tokens (metadata only — no plaintext). */
  async listTokens() {
    const { data } = await api.get(`${PREFIX}/tokens`)
    return data.tokens || []
  },

  /** Create a named API token.  The plaintext ``token`` is returned
   *  ONCE in the response — the DB only keeps a hash. */
  async createToken(name) {
    const { data } = await api.post(`${PREFIX}/tokens`, { name })
    return data
  },

  /** Revoke one of the current user's tokens by id. */
  async revokeToken(tokenId) {
    const { data } = await api.delete(`${PREFIX}/tokens/${tokenId}`)
    return data
  },

  // ── Admin: users (requires the caller's role === "admin") ──────
  async listUsers() {
    const { data } = await api.get(`${PREFIX}/users`)
    return data.users || []
  },

  async createUser({ username, password, role = "user", kind, folders }) {
    const body = { username, password, role, kind, folders }
    const { data } = await api.post(`${PREFIX}/users`, body)
    return data.user
  },

  /** Patch role / is_active / kind / folders / password.  Backend guards the last active admin. */
  async patchUser(userId, { role, isActive, kind, folders, password } = {}) {
    const body = { kind, folders, password }
    if (role !== undefined) body.role = role
    if (isActive !== undefined) body.is_active = isActive
    const { data } = await api.patch(`${PREFIX}/users/${userId}`, body)
    return data.user
  },

  async deleteUser(userId) {
    const { data } = await api.delete(`${PREFIX}/users/${userId}`)
    return data
  },

  /** `{ accounts: [{ id, username, folder, bytes }], free }`; a deleted account has no `username`. */
  accountSpace: async () => (await api.get(`${PREFIX}/users/space`, { timeout: 0 })).data,

  /** New accounts need an invitation, whose link works from now on. */
  inviteOnly: async () =>
    (await api.put(`${PREFIX}/admin/registration`, { mode: "invite_only" })).data,

  /** Whom everybody else is told to ask; empty for nobody by name. */
  setContact: async (contact) => (await api.put(`${PREFIX}/contact`, { contact })).data,

  // ── Admin: invitations ─────────────────────────────────────────
  async listInvitations() {
    const { data } = await api.get(`${PREFIX}/invitations`)
    return data.invitations || []
  },

  /** Create an invitation.  Plaintext ``token`` returned ONCE. */
  async createInvitation({ role = "user", expiresInHours = null, kind, folders } = {}) {
    const body = { role, kind, folders }
    if (expiresInHours != null) body.expires_in_hours = expiresInHours
    const { data } = await api.post(`${PREFIX}/invitations`, body)
    return data
  },

  async revokeInvitation(inviteId) {
    const { data } = await api.delete(`${PREFIX}/invitations/${inviteId}`)
    return data
  },

  // ── Admin: host / admin token status + rotation ────────────────
  /** Masked tails + enabled flags for the L2 host token + L3 admin
   *  token.  Never returns the full secret. */
  async tokenStatus() {
    const { data } = await api.get(`${PREFIX}/admin/token-status`)
    return data
  },

  /** Rotate the L2 host token.  Returns ``{ token, field }`` with the
   *  new plaintext ONCE — the caller MUST update the locally-stored
   *  host token or the next request 401s (rotation is live). */
  async rotateHostToken() {
    const { data } = await api.post(`${PREFIX}/admin/rotate-host-token`)
    return data
  },

  /** Rotate the L3 admin token.  Same one-time-plaintext contract. */
  async rotateAdminToken() {
    const { data } = await api.post(`${PREFIX}/admin/rotate-admin-token`)
    return data
  },
}

export default authApi
