/**
 * useDensity: how much of the desktop fits, on top of `useShellKind`.
 *
 *   - compact   → the phone layout (one panel)
 *   - regular   → the desktop, up to 1279 px wide
 *   - expansive → the desktop from 1280 px
 *
 * `useShellKind` decides between phone and desktop; the width splits the rest.
 * Every consumer shares one reactive cell.
 */

import { computed } from "vue"

import {
  SHELL_OVERRIDES,
  _resetShellKindForTests,
  useShellKind,
} from "@/platform/device/useShellKind"

const REGULAR_MAX = 1280
const VALID_DENSITIES = ["compact", "regular", "expansive"]

const byWidth = (width) => (width < REGULAR_MAX ? "regular" : "expansive")

export function useDensity() {
  const shell = useShellKind()
  const { compact, automaticCompact, byFinger, width, override, setOverride } = shell
  const density = computed(() => {
    if (compact.value) return "compact"
    return VALID_DENSITIES.includes(override.value) ? override.value : byWidth(width.value)
  })
  return {
    density,
    viewportDensity: computed(() => (automaticCompact.value ? "compact" : byWidth(width.value))),
    override,
    setOverride,
    isCompact: compact,
    columns: shell.columns,
    phoneByItself: shell.phoneByItself,
    byFinger,
    isRegular: computed(() => density.value === "regular"),
    isExpansive: computed(() => density.value === "expansive"),
  }
}

/** Numeric rank for comparing densities (compact < regular < expansive). */
export function densityRank(density) {
  const i = VALID_DENSITIES.indexOf(density)
  return i < 0 ? 0 : i
}

/** True iff `current` density is at least `required`. */
export function meetsDensity(current, required) {
  return densityRank(current) >= densityRank(required)
}

export const DENSITIES = VALID_DENSITIES
export const DENSITY_OVERRIDES = SHELL_OVERRIDES
export const _resetDensityForTests = _resetShellKindForTests
