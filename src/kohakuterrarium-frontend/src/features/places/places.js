/**
 * Places of the app that a link names: `/?open=settings/models`,
 * `/?open=settings/setup/approvals`, `/?open=library/installed`, `/?open=guide/cost`,
 * `/?open=session/<id>`, `/?open=talk/<saved name>`, `/?open=history/<saved name>`, `/?open=waiting/<question>/<session>`,
 * `/?open=pearl/<session>/<creature>/<pearl>`, which is also the address while that is shown.
 *
 * A click on such a link in the app goes there without loading the page again; opened in
 * a new window the app starts there. With `&point=ID` a manager's guide begins there.
 * The managers of a KT write these links (`studio/manage/know/settings`). An unknown place
 * opens nothing.
 */

import { readPearlTab } from "@/state/tabs/pearlTab"
import { useGemsStore } from "@/state/gems/gems"
import { takeGuide } from "@/features/places/wanted"
import { openSaved } from "@/state/sessions/saved/openSaved"
import { openSettingsPage, openSettingsSection } from "@/state/settings/settingsNav"
import { setAppMode } from "@/state/tabs/useAppMode"
import { goStudio } from "@/state/tabs/useStudioRoute"
import { oldPlace } from "@/features/places/oldAddresses"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useTabsStore } from "@/state/tabs/tabs"
import { parseTabId } from "@/state/tabs/tabsUrl"
import { useLocaleStore } from "@/platform/i18n/locale"
import { ANSWERS, openConnect } from "@/state/connect/openConnect"
import { guideUrl } from "@/platform/links/guide"
import { openExternal } from "@/platform/links/openLinks"

const PARAM = "open"
const POINT = "point"
const PLAIN = /^[a-z0-9][a-z0-9.-]{0,63}$/
// The id of a session or the name it is saved under.
const NAME = /^(?!\.+$)[^/\\?#%\p{Cc}]{1,200}$/u
const NAMED = { session: 2, talk: 2, history: 2, waiting: 3 }
const LIBRARY = ["browse", "installed", "modules"]

const pearlAt = ([, ...names]) => readPearlTab(`pearl:${names.join("/")}`)

/** The place a link of this page names, as its parts; null for every other link. */
export function placeOf(href, base = window.location.href) {
  let url
  try {
    url = new URL(href, base)
  } catch {
    return null
  }
  if (url.origin !== new URL(base).origin || url.pathname !== "/") return null
  const parts = (url.searchParams.get(PARAM) || "").split("/")
  if (parts[0] === "pearl") return pearlAt(parts) && parts
  if (parts.length === NAMED[parts[0]])
    return parts.slice(1).every((part) => NAME.test(part)) ? parts : null
  return parts.every((part) => PLAIN.test(part)) ? parts : null
}

/** The guide a link of this page asks for (`/?open=PLACE&point=ID`); empty for none. */
function guideIn(href) {
  const id = new URL(href, window.location.href).searchParams.get(POINT) || ""
  return /^[\w-]{1,40}$/.test(id) ? id : ""
}

/** Go to a place; false when there is none like it. */
export function openPlace([place, ...rest]) {
  if (!Object.hasOwn(PLACES, place)) return false
  if (place !== "guide") setAppMode(place === "studio" ? "studio" : "terrarium")
  PLACES[place](useTabsStore(), ...rest)
  return true
}

const PLACES = {
  settings: (_tabs, section, card = "") =>
    section ? openSettingsSection(section, { anchor: card }) : openSettingsPage(),
  // `library/pearls` is an older name of the page of the pearls.
  library: (tabs, view) =>
    view === "pearls"
      ? PLACES.pearls(tabs)
      : tabs.openTab({ kind: "catalog", id: "catalog", view: LIBRARY.includes(view) ? view : "" }),
  graph: (tabs) => tabs.openTab({ kind: "graph", id: "graph" }),
  lab: (tabs) => tabs.openTab({ kind: "dashboard", id: "dashboard" }),
  // Without an `id` the one that was open last; there may be none to go to.
  session: async (tabs, id) => {
    // That of a Gems opens on its page, which a page that has just begun does not know yet.
    const gems = useGemsStore()
    if (id && !gems.loaded && !gems.missing) await gems.load({ join: true })
    if (id) return tabs.openSurface(id, "chat")
    if (tabs.activeTab?.kind === "attach") return
    const open = tabs.tabs.filter((tab) => tab.kind === "attach")
    if (open.length) tabs.activateTab(open.at(-1).id)
  },
  /** The conversation of a saved session, which goes on if it slept. */
  talk: (tabs, name) =>
    import("@/features/places/talk").then(({ openTalk }) =>
      openTalk(name, (id) => PLACES.session(tabs, id)),
    ),
  history: (tabs, name) =>
    name
      ? openSaved({ key: name, label: name })
      : tabs.openTab({ kind: "saved-sessions", id: "saved-sessions" }),
  /** The tabs of an older address, and the one of them it showed. */
  tabs: (tabs, shown, ...ids) => {
    for (const id of [...ids.filter((id) => id !== shown), shown]) {
      const tab = parseTabId(id)
      if (tab) tabs.openTab(tab)
    }
  },
  pearls: (tabs) => tabs.openTab({ kind: "pearls", id: "pearls" }),
  /** With a question that one; its session once it is over. */
  waiting: (tabs, question, session) =>
    question
      ? useWaiting().openQuestion(question, session)
      : tabs.openTab({ kind: "waiting", id: "waiting" }),
  /** One pearl by itself, by the parts of its tab. */
  pearl: (tabs, ...names) => {
    const { kind, id } = pearlAt(["pearl", ...names])
    tabs.openTab({ kind, id })
  },
  /** With an id that one, else the first. */
  gems: (tabs, id) =>
    id
      ? useGemsStore().open({ id, name: useGemsStore().byId(id)?.name })
      : useGemsStore().openFirst(),
  /** Claude Code, Codex, agy and others, with what they shall do chosen. */
  connect: (_tabs, answer) => openConnect(ANSWERS.includes(answer) ? answer : ""),
  symbionts: () => openConnect("manage"),
  admin: (tabs) => tabs.openTab({ kind: "admin", id: "admin" }),
  /** Where it was left, or with `start` its first page. */
  studio: (_tabs, view) => view === "start" && goStudio({ view: "overview" }),
  guide: (_tabs, ...page) =>
    openExternal(guideUrl(page.join("/") || "README", useLocaleStore().locale)),
}

/** The place in the page's own address, which then no longer shows it; null without one. */
export function takePlace() {
  const url = new URL(window.location.href)
  const place = placeOf(url.href) || oldPlace(url)
  if (!place) return null
  takeGuide(guideIn(url.href))
  url.pathname = "/"
  for (const param of [PARAM, POINT, "tabs", "active"]) url.searchParams.delete(param)
  window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash)
  return place
}

/** Have clicks on links to a place open it here. Returns what ends that. */
export function installPlaceLinks(root = document) {
  const onClick = (event) => {
    if (event.defaultPrevented || event.button !== 0) return
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    const href = event.target?.closest?.("a[href]")?.getAttribute("href")
    const place = href && placeOf(href)
    if (!place) return
    event.preventDefault()
    openPlace(place)
    takeGuide(guideIn(href))
  }
  root.addEventListener("click", onClick, true)
  return () => root.removeEventListener("click", onClick, true)
}
