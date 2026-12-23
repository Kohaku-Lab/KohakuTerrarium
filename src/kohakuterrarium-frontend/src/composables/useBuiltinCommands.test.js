import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it } from "vitest"
import { nextTick } from "vue"

import { useBuiltinCommands } from "./useBuiltinCommands"
import { useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { useLayoutStore } from "@/stores/layout"
import { usePaletteStore } from "@/stores/palette"

const { setUiVersion } = useUiVersion()
beforeEach(() => setActivePinia(createPinia()))
afterEach(() => setUiVersion("v2"))

it("offers the workbench commands only while v1 is the session shell", async () => {
  setUiVersion("v2")
  useLayoutStore().registerBuiltinPreset({
    id: "workspace",
    label: "Workspace",
    zones: {},
    slots: [],
  })
  mount({ setup: () => (useBuiltinCommands(), () => null) })
  const palette = usePaletteStore()
  const ids = () => palette.commands.map((c) => c.id)
  expect(ids()).toEqual(["hud:toggle", "symbionts:invite"])

  setUiVersion("v1")
  await nextTick()
  expect(ids()).toEqual(expect.arrayContaining(["hud:toggle", "layout:edit", "debug:open-logs"]))
  expect(ids().some((id) => id.startsWith("mode:"))).toBe(true)

  setUiVersion("v2")
  await nextTick()
  expect(ids()).toEqual(["hud:toggle", "symbionts:invite"])
})
