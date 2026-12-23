import { isLoopback } from "@/platform/hosts/address"

const DEFAULT_LAB_PORT = "8100"

/**
 * The address a worker joins the laboratory at.
 *
 * The laboratory has a port of its own next to the web server and speaks plain
 * ``ws://`` there, also when the page itself comes over https.
 * @param {string} pageUrl address of the web server of the lab host
 * @param {string|null} labBind ``host:port`` the laboratory listens on
 */
export function labJoinAddress(pageUrl, labBind) {
  const port = /:(\d+)$/.exec(labBind || "")?.[1] || DEFAULT_LAB_PORT
  return `ws://${new URL(pageUrl).hostname}:${port}`
}

/**
 * How a worker's connection to an address travels: ``"encrypted"``, ``"unencrypted"``,
 * or ``""`` on this computer alone and for what is no address yet.
 * @param {string} address
 */
export function joinEncryption(address) {
  const url = URL.canParse(address) ? new URL(address) : null
  if (url?.protocol === "wss:") return "encrypted"
  if (url?.protocol !== "ws:" || !url.hostname || isLoopback(url.hostname)) return ""
  return "unencrypted"
}
