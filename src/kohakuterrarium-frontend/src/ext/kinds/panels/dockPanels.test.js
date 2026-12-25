import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { dockPanelList } from "@/ext/kinds/panels/dockPanels"
import { registerPackageContributions, unregisterAllContributions } from "@/ext/host/registry"
import { extState } from "@/ext/kinds/state"

function declare(contributes) {
  const rec = { package: "alpha", enabled: true, status: "idle", contributes }
  extState.packages = [rec]
  registerPackageContributions(rec)
}

describe("dock panels", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    unregisterAllContributions()
  })

  it("docks every panel in order, a button only for the ones that ask", () => {
    declare([
      { kind: "panel", id: "b", label: "B", owner: "plugin:p", order: 2, dock: true },
      { kind: "panel", id: "a", label: "A", owner: "plugin:p", order: 1, dock: true, icon: "i-a" },
      { kind: "panel", id: "side", label: "Side", owner: "plugin:p" },
    ])
    expect(dockPanelList().map((p) => [p.label, p.button])).toEqual([
      ["A", true],
      ["B", true],
      ["Side", false],
    ])
    expect(dockPanelList()[0].icon).toBe("i-a")

    unregisterAllContributions()
    expect(dockPanelList()).toEqual([])
  })
})
