import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import { useAuthStore } from "@/platform/hosts/auth"
import { visibleSettingsSections } from "@/features/settings/store/settingsSectionRegistry"

const SHARED = ["audit", "mcp", "models", "modules", "providers", "runtime", "storage"]
const shown = () => visibleSettingsSections().map((section) => section.id)

beforeEach(() => {
  setActivePinia(createPinia())
  registerBuiltinSettingsSections()
})

it("shows what all users share only to those who may change it", () => {
  expect(shown()).toEqual(expect.arrayContaining(SHARED))
  const auth = useAuthStore()
  auth.capabilitiesByHost = {
    _same_origin: { multi_user: { enabled: true, mode: "required", registration: "invite_only" } },
  }
  auth.sameOriginUser = { username: "ann", role: "user" }
  expect(shown().filter((id) => SHARED.includes(id))).toEqual([])
  expect(shown()).toEqual(expect.arrayContaining(["account", "appearance", "software"]))
  auth.sameOriginUser = { username: "root", role: "admin" }
  expect(shown()).toEqual(expect.arrayContaining(SHARED))
})
