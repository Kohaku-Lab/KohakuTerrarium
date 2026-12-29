/**
 * The KT app of a phone, as the page in it sees it.
 *
 * The app shows one KT at a time: the one that runs on this phone, or that of a computer,
 * whose page then comes from the computer's own address. Its Java (`packaging/android`,
 * `MainActivity`) tells where the page is; an address of its own, `ktapp://`, moves it.
 */

const NOWHERE = { phone: "", computer: "", name: "", lost: false, unpaired: false }
const PLACE_MARK = "#place="

const bridge = () => (typeof window === "undefined" ? null : window.KohakuBridge)

/** Whether this page is shown by the app, whatever KT it comes from. */
export const inPhoneApp = () => typeof bridge()?.place === "function"

/**
 * `phone`: the address of the KT on this phone, empty while it has not been shown yet.
 * `computer` and `name`: the computer used last. `lost`: it was wanted and did not answer, or
 * with `unpaired` gave no proof that it knows this phone.
 */
export function appPlace() {
  if (!inPhoneApp()) return NOWHERE
  try {
    return { ...NOWHERE, ...JSON.parse(bridge().place()) }
  } catch {
    return NOWHERE
  }
}

/** Whether the app hands this page the rest of the phone, see `phoneHands.js`; one of before does not. */
export const appHands = () => typeof bridge()?.hand === "function"

/** Whether KT and its creatures run on this very phone. */
export const onThisPhone = () => inPhoneApp() && appPlace().phone === window.location.origin

const ask = (what, values = {}) => window.location.assign(`ktapp://${what}?${toQuery(values)}`)

// Java reads "+" as a space, so a space is written out.
const toQuery = (values) =>
  Object.entries(values)
    .filter(([, value]) => value)
    .map(([name, value]) => `${name}=${encodeURIComponent(value)}`)
    .join("&")

/** Show the page of the computer at `url`, which may carry a pairing code. */
export const openComputer = ({ url, name = "" }) => ask("computer", { url, name })

/** Go on with the computer on the page at another of its addresses, where `path` is shown. */
export const changeOver = ({ address, path = "" }) => ask("over", { address, path })

/** Show the KT of this phone; `show` is a page about places it begins with: `list`, `add`. */
export const openThisPhone = (show = "chosen") => ask("phone", { show })

/** Hand `text` to the share sheet of the phone. */
export const shareText = (text) => ask("share", { text })

/** The text of the phone's clipboard, which its browser view does not give to a page. */
export const readPhoneClipboard = () =>
  new Promise((resolve) => {
    window.addEventListener("kt-clipboard", ({ detail }) => resolve(detail), { once: true })
    ask("paste")
  })

/** Tell the app the colour of the bar of the page, which the bars of the phone take too. */
export function tellGround(colour) {
  if (typeof bridge()?.ground === "function") bridge().ground(colour)
}

/** Tell the app what the computer in use calls itself. */
export function tellComputerName(name) {
  if (name && inPhoneApp()) bridge().nameComputer(name)
}

/** The computer at `url` was removed here: the app keeps nothing of it either. */
export function forgetComputer(url) {
  if (inPhoneApp()) bridge().forgetComputer(url)
}

/** What the app wants this page to begin with, taken out of its address: "" for nothing. */
export function takeShow() {
  const { hash, pathname, search } = window.location
  if (!hash.startsWith(PLACE_MARK)) return ""
  window.history.replaceState(window.history.state, "", pathname + search)
  return decodeURIComponent(hash.slice(PLACE_MARK.length))
}
