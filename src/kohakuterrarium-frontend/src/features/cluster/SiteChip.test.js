import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

vi.mock("@/platform/api/api", () => ({ nodesAPI: { list: vi.fn(), labStatus: vi.fn() } }))

import { useClusterStore } from "@/state/machines/cluster"
import SiteChip from "./SiteChip.vue"

beforeEach(() => setActivePinia(createPinia()))

it("says of a machine that it is away, wherever its name stands", async () => {
  const cluster = useClusterStore()
  cluster.connected = ["_host", "desk"]
  const chip = mount(SiteChip, { props: { nodeId: "desk", alwaysShow: true } })
  const here = mount(SiteChip, { props: { nodeId: "_host", alwaysShow: true } })
  const away = (one) => one.find("[role=img]").exists()
  expect([away(chip), away(here)]).toEqual([false, false])
  cluster.connected = ["_host"]
  await nextTick()
  expect([away(chip), away(here)]).toEqual([true, false])
  expect(chip.text()).toContain("desk")
})
