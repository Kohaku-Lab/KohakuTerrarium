/**
 * useShellKind: which shell this device gets.
 *
 * A finger needs the touch shell whatever the screen's width; a mouse gets the
 * desktop unless the window is narrow. The user may choose instead, for this
 * browser only (`kt.density.override`): `auto`, `compact` (the phone layout),
 * `desktop`, or a desktop density (`regular`, `expansive`).
 *
 * A page the user made larger has less room on the same screen, and is laid out for that
 * room. Made smaller, a phone stays a phone.
 */

import { computed, ref } from "vue"

import { ownPx } from "@/platform/device/pageZoom"
import { isTouchScreen } from "@/platform/device/shellRule"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const TWO_COLUMNS_MIN = 700
const FLAT_MAX = 480

const OVERRIDE_KEY = "kt.density.override"
export const SHELL_OVERRIDES = ["auto", "compact", "desktop", "regular", "expansive"]

/** Map a pointer and the room of the page to `{ kind: "touch" | "desktop", columns }`. */
export function shellFor({ coarse, width, height }) {
  if (!isTouchScreen({ coarse, width })) return { kind: "desktop", columns: 1 }
  const one = !coarse || width < TWO_COLUMNS_MIN || height <= FLAT_MAX
  return { kind: "touch", columns: one ? 1 : 2 }
}

const viewport = ref({ width: 1280, height: 800 })
const coarse = ref(false)
const override = ref("auto")

let initialized = false
let pointer = null

/** The keyboard makes the page lower, not the screen, so a height only counts when it grows or the width changes. */
function measure() {
  const { innerWidth: width, innerHeight: height } = window
  const same = width === viewport.value.width
  viewport.value = { width, height: same ? Math.max(height, viewport.value.height) : height }
}

function readOverride() {
  const stored = readLocalPref(OVERRIDE_KEY)
  override.value = SHELL_OVERRIDES.includes(stored) ? stored : "auto"
}

const readPointer = () => (coarse.value = Boolean(pointer?.matches))

function initialize() {
  if (initialized || typeof window === "undefined") return
  initialized = true
  viewport.value = { width: window.innerWidth, height: window.innerHeight }
  pointer = window.matchMedia?.("(pointer: coarse)")
  readPointer()
  pointer?.addEventListener?.("change", readPointer)
  readOverride()
  window.addEventListener("resize", measure)
  window.addEventListener("storage", (e) => e.key === OVERRIDE_KEY && readOverride())
}

const least = (px) => Math.min(px, ownPx(px))
const automatic = computed(() => {
  const { width, height } = viewport.value
  return shellFor({ coarse: coarse.value, width: least(width), height: least(height) })
})
const shell = computed(() => {
  if (override.value === "auto") return automatic.value
  if (override.value !== "compact") return { kind: "desktop", columns: 1 }
  return { ...automatic.value, kind: "touch" }
})
const compact = computed(() => shell.value.kind === "touch")
// Told by the screen alone: what it depended on the size of the page would change it again.
const phoneSized = computed(() => {
  if (override.value !== "auto") return override.value === "compact"
  return isTouchScreen({ coarse: coarse.value, width: viewport.value.width })
})

function setOverride(value) {
  if (!SHELL_OVERRIDES.includes(value)) return
  initialize()
  override.value = value
  writeLocalPref(OVERRIDE_KEY, value === "auto" ? null : value)
}

export function useShellKind() {
  initialize()
  return {
    kind: computed(() => shell.value.kind),
    columns: computed(() => shell.value.columns),
    /** Whether the touch shell is shown: every page is laid out for a finger and one column. */
    compact,
    /** The same, had the user chosen nothing. */
    automaticCompact: computed(() => automatic.value.kind === "touch"),
    /** Whether the touch shell is used with a finger, whose keyboard is on the screen; a narrow window has a real one. */
    byFinger: computed(() => compact.value && coarse.value),
    /** Whether the page has the size the user chose for a phone, not the one for a desktop. */
    phoneSized,
    /** The width of the page in pixels of its own. */
    width: computed(() => ownPx(viewport.value.width)),
    override,
    setOverride,
  }
}

export function _resetShellKindForTests() {
  initialized = false
  override.value = "auto"
  coarse.value = false
  viewport.value = { width: window.innerWidth, height: window.innerHeight }
}
