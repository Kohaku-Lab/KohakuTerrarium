import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key, describe: (entry) => entry.description || "" }),
}))

const { hasStudio } = await vi.hoisted(async () => ({
  hasStudio: (await import("vue")).ref(true),
}))
vi.mock("@/platform/device/useShellKind", () => ({ useShellKind: () => ({ hasStudio }) }))

import InstalledPackagesAccordion from "./InstalledPackagesAccordion.vue"

beforeEach(() => {
  setActivePinia(createPinia())
  hasStudio.value = true
})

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
      packages: [{ name: "p", version, updates: true }],
      marketplaceByName: () => ({ versions: [{ tag: "v9.0.0", yanked: true }, { tag }] }),
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Item },
    },
  })
  expect(list.text().includes("library.update.to")).toBe(offered)
})

const PACKAGES = [
  {
    name: "",
    manifest_name: "local",
    version: "0.1.0",
    path: "/kt/project",
    editable: true,
    local: true,
  },
  { name: "mine", version: "1.0.0", path: "/code/mine", editable: true, local: false },
  { name: "kept", version: "1.0.0", path: "/kt/packages/kept", editable: false, updates: true },
]

function rows() {
  const list = mount(InstalledPackagesAccordion, {
    props: { packages: PACKAGES, marketplaceByName: () => null, updatingSet: new Set() },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Row },
    },
  })
  const has = (row) =>
    ["open-studio", "edit-files", "uninstall"].filter((name) =>
      row.find(`[data-test=${name}]`).exists(),
    )
  return { list, sections: list.findAll("section"), has }
}

it("says of a linked folder only that something newer is out", () => {
  const list = mount(InstalledPackagesAccordion, {
    props: {
      packages: PACKAGES.slice(1),
      marketplaceByName: () => ({ versions: [{ tag: "v2.0.0" }] }),
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Row },
    },
  })
  const [mine, kept] = list.findAll("section")
  expect(mine.find("[data-test=newer-than-link]").exists()).toBe(true)
  expect(mine.text()).not.toContain("library.update.to")
  expect(kept.find("[data-test=newer-than-link]").exists()).toBe(false)
  expect(kept.text()).toContain("library.update.to")
})

it("offers what the server knows to be newer, a repository without a number", () => {
  const cloned = { ...PACKAGES[2], newer: { version: "", linked: false } }
  const listed = { ...PACKAGES[2], name: "listed", newer: { version: "2.0.0", linked: false } }
  const list = mount(InstalledPackagesAccordion, {
    props: {
      packages: [cloned, listed, PACKAGES[2]],
      marketplaceByName: () => null,
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Row },
    },
  })
  const said = list
    .findAll("section")
    .map((row) => row.find("[data-test=newer]"))
    .map((chip) => (chip.exists() ? chip.text() : ""))
  expect(said).toEqual(["library.update.newerState", "library.update.to", ""])
})

it("the local project is called that, without the marks of a package", () => {
  const [project, mine] = rows().sections
  expect(project.text()).toContain("studioApp.ws.project")
  expect(project.text()).not.toContain("local")
  expect(project.text()).not.toContain("library.editable")
  expect(mine.text()).toContain("mine")
  expect(mine.text()).toContain("library.editable")
})

it("a linked folder opens in Studio, a package in the packages folder shows its files", async () => {
  const { list, sections, has } = rows()
  expect(sections.map(has)).toEqual([
    ["open-studio"],
    ["open-studio", "uninstall"],
    ["edit-files", "uninstall"],
  ])
  await sections[1].find("[data-test=open-studio]").trigger("click")
  expect(list.emitted("open-studio")).toEqual([[PACKAGES[1]]])
})

it("shows what was just installed open, and starts its creatures and terrariums", async () => {
  const pack = {
    name: "letters",
    version: "1.0.0",
    path: "/kt/packages/letters",
    creatures: ["週報", { name: "kid", path: "crew/kid" }, {}],
    terrariums: [{ name: "team" }],
    tools: [{ name: "this_week" }],
  }
  const Fold = { props: ["name"], template: "<section><slot name='title' /><slot /></section>" }
  const list = mount(InstalledPackagesAccordion, {
    props: { packages: [], marketplaceByName: () => null, updatingSet: new Set() },
    global: {
      stubs: {
        "el-collapse": {
          props: ["modelValue"],
          template: "<div :data-open='modelValue.join()'><slot /></div>",
        },
        "el-collapse-item": Fold,
      },
    },
  })
  await list.setProps({ fresh: "letters" })
  await list.setProps({ packages: [...PACKAGES, pack] })
  expect(list.find("[data-open]").attributes("data-open")).toBe("/kt/packages/letters")

  for (const button of list.findAll("[data-test^=package-run-]")) await button.trigger("click")
  expect(list.emitted("run").flat()).toEqual([
    { mode: "creature", config: "@letters/creatures/週報" },
    { mode: "creature", config: "@letters/crew/kid" },
    { mode: "terrarium", config: "@letters/terrariums/team" },
  ])
  await list.setProps({ elsewhere: true })
  expect(list.find("[data-test^=package-run-]").exists()).toBe(false)
})

it("offers an update only where there is one to ask for, and the libraries that are missing", () => {
  const copied = { name: "copied", version: "1.0.0", editable: false, updates: false, lacks: [] }
  const list = mount(InstalledPackagesAccordion, {
    props: {
      packages: [copied, { ...copied, name: "half", lacks: ["rapidfuzz"] }],
      marketplaceByName: () => null,
      updatingSet: new Set(),
    },
    global: {
      stubs: { "el-collapse": { template: "<div><slot /></div>" }, "el-collapse-item": Row },
    },
  })
  const [whole, half] = list.findAll("section")
  expect(whole.find("[data-test=update]").exists()).toBe(false)
  expect(half.find("[data-test=lacks]").exists()).toBe(true)
  expect(half.find("[data-test=update]").text()).toBe("library.lacks.get")
})
