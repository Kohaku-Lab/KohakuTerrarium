import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it } from "vitest"
import { nextTick } from "vue"

import { useBuiltinCommands } from "./useBuiltinCommands"
import { useLocaleStore } from "@/platform/i18n/locale"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useShellKind } from "@/platform/device/useShellKind"
import { loadLocale } from "@/platform/i18n/locales"

it("offers the HUD in the language of the page, but not on a phone", async () => {
  setActivePinia(createPinia())
  await loadLocale("de")
  mount({ setup: () => (useBuiltinCommands(), () => null) })
  const palette = usePaletteStore()
  const english = palette.commands[0].label
  useLocaleStore().setLocale("de")
  await nextTick()
  expect(palette.commands).toHaveLength(1)
  expect(palette.commands[0].label).not.toBe(english)

  useShellKind().setOverride("compact")
  await nextTick()
  expect(palette.commands).toEqual([])
  useShellKind().setOverride("auto")
  await nextTick()
  expect(palette.commands).toHaveLength(1)
})
