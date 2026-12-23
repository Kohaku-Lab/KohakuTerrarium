import { getHostPref, rejectHostPrefWrite } from '../hostLocale.mjs'

export const translate = (_language, key) => key
export const readLocalJsonPref = (_key, fallback) => fallback
export const writeLocalJsonPref = () => {}
export const wsUrl = (route) => `bridge://${route}`
export const openSocket = (route, protocols) => new WebSocket(wsUrl(route), protocols)

// Local draft seam: shared stores keep raw (non-JSON) chat drafts under
// kt.chat.draft keys. The webview owns no local persistence, so reads yield
// null and writes are no-ops; drafts simply live only in the Dashboard host.
export const readLocalPref = (_key) => null
export const writeLocalPref = () => {}

// Preference seam: the host language is the one pref the webview reads, resolved
// against the real dictionaries by the shared locale store. The webview owns no
// persistence, so a write or a remove is rejected explicitly instead of silently
// succeeding and being discarded on the next reload.
export const getHybridPrefSync = (key, fallback = null) => getHostPref(key, fallback)
export const setHybridPref = (key) => rejectHostPrefWrite(key)
export const removeHybridPref = (key) => rejectHostPrefWrite(key)
