/** Which addresses of the page the extension has to fetch. */

/**
 * The address as the extension takes it: a path for the KT this page shows, a whole
 * `http(s)` address for another one, and "" for what the page loads itself.
 */
export function askedOf(address, here = window.location) {
  let url
  try {
    url = new URL(address, here.href)
  } catch {
    return ''
  }
  if (url.host === here.host && !/^(blob|data):$/.test(url.protocol)) return url.pathname + url.search
  if (!/^(https?|wss?):$/.test(url.protocol)) return ''
  // Files of the extension itself.
  return url.host.endsWith('.vscode-cdn.net') ? '' : url.href
}
