import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it } from "vitest"
import { nextTick } from "vue"

import { useBuiltinCommands } from "./useBuiltinCommands"
import { useLocaleStore } from "@/platform/i18n/locale"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { loadLocale } from "@/platform/i18n/locales"

it("offers the HUD in the language of the page", async () => {
  setActivePinia(createPinia())
  await loadLocale("de")
  mount({ setup: () => (useBuiltinCommands(), () => null) })
  const palette = usePaletteStore()
  const english = palette.commands[0].label
  useLocaleStore().setLocale("de")
  await nextTick()
  expect(palette.commands.map((c) => c.id)).toEqual(["hud:toggle", "symbionts:invite"])
  expect(palette.commands[0].label).not.toBe(english)
})
