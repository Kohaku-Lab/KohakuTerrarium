/** The link of an invitation: the page of a server, with the invitation in the part no server sees. */

const PREFIX = "#invite="

export const invitationLink = (server, token) =>
  `${server.replace(/\/+$/, "")}/${PREFIX}${encodeURIComponent(token)}`

/** The invitation in the page's address, which then no longer shows it. Empty without one. */
export function takeInvitation() {
  const { hash, pathname, search } = window.location
  if (!hash.startsWith(PREFIX)) return ""
  window.history.replaceState(window.history.state, "", pathname + search)
  try {
    return decodeURIComponent(hash.slice(PREFIX.length)).trim()
  } catch {
    return ""
  }
}
