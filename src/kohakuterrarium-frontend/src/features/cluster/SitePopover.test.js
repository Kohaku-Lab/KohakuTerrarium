import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ nodesAPI: {} }))

import SitePopover from "./SitePopover.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"

it("lists the machines that are there with how they answer, then the ones that are away", () => {
  setActivePinia(createPinia())
  const cluster = useClusterStore()
  cluster.sites = [
    { nodeId: "lab-pc", isHost: false, status: "online", creatures: 1 },
    { nodeId: "workshop", isHost: false, status: "unreachable", creatures: null },
  ]
  cluster.away = [{ nodeId: "desk", since: null, sessions: [] }]
  const rows = mount(SitePopover, { props: { open: true } })
    .findAll("li")
    .map((row) => row.text())
  expect(rows).toHaveLength(3)
  expect(rows[0]).toMatch(/lab-pc.*connected/)
  expect(rows[1]).toMatch(/workshop.*does not answer/)
  expect(rows[2]).toMatch(/desk.*away/)
})
