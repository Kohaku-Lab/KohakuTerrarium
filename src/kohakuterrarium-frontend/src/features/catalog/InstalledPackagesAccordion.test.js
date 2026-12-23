import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import InstalledPackagesAccordion from "./InstalledPackagesAccordion.vue"

beforeEach(() => setActivePinia(createPinia()))

const Item = { template: "<div><slot name='title' /></div>" }

it.each([
  ["4.1.1", "v4.1.1", false],
  ["v4.1.1", "4.1.1", false],
  ["4.1.0", "v4.1.1", true],
  ["?", "v4.1.1", false],
  ["4.1.0", "main", false],
])("version %s with %s in the marketplace offers an update: %s", (version, tag, offered) => {
  const list = mount(InstalledPackagesAccordion, {
    props: {
      packages: [{ name: "p", version }],
      marketplaceByName: () => ({ versions: [{ tag: "v9.0.0", yanked: true }, { tag }] }),
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Item },
    },
  })
  expect(list.text().includes("library.update.to")).toBe(offered)
})
