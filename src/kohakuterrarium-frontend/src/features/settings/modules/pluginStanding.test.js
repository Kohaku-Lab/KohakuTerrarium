import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import "@/platform/i18n/settingsTexts"
import PluginStanding from "./PluginStanding.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"

const say = (standing, home = "_host", group = "") => {
  const settings_at = "computer/computer-browser"
  const module = { name: "browser", standing, group, settings_at }
  return mount(PluginStanding, { props: { module, home } })
}

beforeEach(() => setActivePinia(createPinia()))

it("names the machine whose switch counts once there are several", () => {
  expect(say("closed", "attic").text()).not.toContain("attic")
  useClusterStore().$patch({
    mode: "lab-host",
    sites: [{ nodeId: "_host", isHost: true }, { nodeId: "attic" }],
  })
  expect(say("closed", "attic").text()).toContain("attic")
  expect(say("limited", "attic").text()).not.toContain("attic")
})

it("leads to the switch only where something can be turned on", () => {
  const leads = (standing) => say(standing).find("[data-action='open-settings']").exists()
  expect(["closed", "missing", "limited", "shared"].map(leads)).toEqual([true, true, false, false])
  expect(say("of a later version").text()).toBe("")
  // the head of the group leads there
  expect(say("closed", "_host", "screens").find("button").exists()).toBe(false)
})
