/**
 * The credentials of a remote host, each in its own header.
 *
 * @param {{ token?: string, adminToken?: string, userToken?: string } | null} host
 * @returns {Record<string, string>} empty for the page's own origin
 */
export function hostHeaders(host) {
  const headers = {}
  if (host?.token) headers["X-KT-Host-Token"] = host.token
  if (host?.adminToken) headers["X-Admin-Token"] = host.adminToken
  if (host?.userToken) headers.Authorization = `Bearer ${host.userToken}`
  return headers
}
