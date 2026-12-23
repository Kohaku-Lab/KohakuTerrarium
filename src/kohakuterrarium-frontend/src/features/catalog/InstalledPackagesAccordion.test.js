import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import InstalledPackagesAccordion from "./InstalledPackagesAccordion.vue"

beforeEach(() => setActivePinia(createPinia()))

const Row = { template: "<section><slot name='title' /></section>" }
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

it("the local project has a name, and no button for what only an installed package can do", () => {
  const list = mount(InstalledPackagesAccordion, {
    props: {
      packages: [
        {
          name: "",
          manifest_name: "local",
          version: "0.1.0",
          path: "/kt/project",
          editable: true,
          local: true,
        },
        { name: "mine", version: "1.0.0", path: "/code/mine", editable: true, local: false },
      ],
      marketplaceByName: () => null,
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Row },
    },
  })
  const [project, mine] = list.findAll("section")
  expect(project.text()).toContain("studioApp.ws.project")
  expect(project.text()).not.toContain("local")
  expect(project.text()).not.toContain("library.editable")
  expect(project.findAll("button")).toHaveLength(0)
  expect(mine.text()).toContain("mine")
  expect(mine.text()).toContain("library.editable")
  expect(mine.findAll("button")).toHaveLength(2)
})
