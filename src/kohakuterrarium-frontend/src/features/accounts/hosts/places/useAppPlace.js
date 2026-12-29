/** Keeps the app of a phone and this page agreed about the computers the user has. */

import { ref, shallowRef, watch } from "vue"

import {
  appPlace,
  computersOfApp,
  forgetComputer,
  hand,
  inPhoneApp,
  onHand,
  onThisPhone,
  openThisPhone,
  tellComputerName,
} from "@/platform/device/phoneApp"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"

/** The computer this phone wanted to show and could not, as `{ url, name, unpaired }`; null for none. */
export const lostComputer = ref(null)

/** Whether the user has read or typed where the app is to go: nothing else moves it then. */
export const leadsOn = ref(false)

/** What leads on while this address does not, as `{ go, text }` with the key of its words; null for none. */
export const wayOn = shallowRef(null)

const CHOSEN = "kt.place.phone"

function wasChosen() {
  try {
    return localStorage.getItem(CHOSEN) !== null
  } catch {
    return false
  }
}

/** Whether the user has said on this phone that KT runs here. */
export const phoneChosen = ref(wasChosen())

export function choosePhone() {
  phoneChosen.value = true
  try {
    localStorage.setItem(CHOSEN, "1")
  } catch {
    // It is asked again at the next start.
  }
}

/** The saved computers that open at their own page. */
export const computersOf = (hosts) => hosts.hosts.filter((host) => host.ownPage)

/** The page of the phone shows the computers that the app keeps. */
function followApp() {
  const { computers } = hand("computers")
  if (computers) useHostsStore().followApp(computers)
}

/**
 * An app of before keeps only the computer that was open last, which joins the list of the
 * phone here once it has said its name: one that never let this phone in is not kept.
 */
function keepComputer() {
  const hosts = useHostsStore()
  const { computer: url, name, lost, unpaired } = appPlace()
  const appKeeps = computersOfApp() !== undefined
  if (appKeeps) {
    followApp()
    onHand("computers", followApp)
  }
  if (!url) return
  const saved = hosts.hosts.find((host) => host.url === url)
  if (!saved && name && !appKeeps) hosts.addHost({ name, url, ownPage: true })
  if (lost) lostComputer.value = { url, name: saved?.name || name || url, unpaired }
}

/** For the page as a whole, once. */
export function useAppPlace() {
  if (!inPhoneApp()) return
  if (onThisPhone()) return keepComputer()
  // Loaded while the computer answers: it is needed when that is over.
  void import("@/features/accounts/hosts/places/otherAddress").then((it) => it.useOtherAddress())
  const auth = useAuthStore()
  watch(() => auth.hostName, tellComputerName, { immediate: true })
}

/** The user goes on with the KT of this phone although a computer was wanted. */
export function stayOnPhone() {
  lostComputer.value = null
  choosePhone()
  openThisPhone()
}

/** The user calls a computer `name`. */
export function callComputer(host, name) {
  useHostsStore().updateHost(host.id, { name })
  if (host.ownPage) hand("called", { url: host.url, name })
}

/** Take a computer out of the list. */
export function removeComputer(host) {
  useHostsStore().removeHost(host.id)
  forgetComputer(host.url)
}
