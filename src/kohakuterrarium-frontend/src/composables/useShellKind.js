/**
 * useShellKind: which shell this device gets.
 *
 * A finger needs the touch shell whatever the screen's width; a mouse gets the
 * desktop unless the window is narrow. The user may choose instead, for this
 * browser only (`kt.density.override`): `auto`, `compact` (the phone layout),
 * `desktop`, or a desktop density (`regular`, `expansive`).
 */

import { computed, ref } from "vue"

import { readLocalPref, writeLocalPref } from "@/utils/uiPrefs"

const DESKTOP_MIN = 768
const TWO_COLUMNS_MIN = 700
const FLAT_MAX = 480

const OVERRIDE_KEY = "kt.density.override"
export const SHELL_OVERRIDES = ["auto", "compact", "desktop", "regular", "expansive"]

/** Map a pointer and a viewport to `{ kind: "touch" | "desktop", columns }`. */
export function shellFor({ coarse, width, height }) {
  if (!coarse && width >= DESKTOP_MIN) return { kind: "desktop", columns: 1 }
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

const automatic = computed(() => shellFor({ coarse: coarse.value, ...viewport.value }))
const shell = computed(() => {
  if (override.value === "auto") return automatic.value
  if (override.value !== "compact") return { kind: "desktop", columns: 1 }
  return { ...automatic.value, kind: "touch" }
})
// Until the touch shell can lay out two columns, a tablet wide enough for the desktop shows that.
const isPhone = (s) => s.kind === "touch" && (s.columns === 1 || viewport.value.width < DESKTOP_MIN)
const compact = computed(() => override.value === "compact" || isPhone(shell.value))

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
    /** Whether the one-column phone layout is shown. */
    compact,
    /** The same, had the user chosen nothing. */
    automaticCompact: computed(() => isPhone(automatic.value)),
    width: computed(() => viewport.value.width),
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
