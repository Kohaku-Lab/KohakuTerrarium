/**
 * The credentials of a host, each in its own header.
 *
 * @param {{ token?: string, adminToken?: string, userToken?: string, pageKey?: string } | null} host
 * @returns {Record<string, string>} empty for a host with no saved login
 */
export function hostHeaders(host) {
  const headers = {}
  if (host?.token) headers["X-KT-Host-Token"] = host.token
  if (host?.pageKey) headers["X-KT-Page-Key"] = host.pageKey
  if (host?.adminToken) headers["X-Admin-Token"] = host.adminToken
  if (host?.userToken) headers.Authorization = `Bearer ${host.userToken}`
  return headers
}
