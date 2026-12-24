import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"

const install = vi.hoisted(() => vi.fn())
vi.mock("@/features/catalog/store/marketplace", () => ({
  useMarketplaceStore: () => ({ install }),
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, args) => (args?.range ? `${key} ${args.range}` : key) }),
}))

import InstallConfirmModal from "./InstallConfirmModal.vue"

const stubs = {
  "el-dialog": { template: "<div><slot /><slot name='footer' /></div>" },
  InstallNotes: {
    props: ["notes"],
    template: "<p data-test='install-notes'>{{ notes.map((n) => n.text).join() }}</p>",
  },
  "el-button": { template: "<button @click=\"$emit('click')\"><slot /></button>" },
}
const version = (tag, fits, framework = "") => ({ tag, fits, framework, yanked: false })
const open = (versions, onNode = "_host") =>
  mount(InstallConfirmModal, {
    props: { open: true, onNode, pkg: { name: "demo", framework: "<3", versions } },
    global: { stubs },
  })
const press = async (w) => {
  await w.findAll("button").at(-1).trigger("click")
  await flushPromises()
}

beforeEach(() => install.mockReset().mockResolvedValue({ name: "demo", notes: [] }))

describe("InstallConfirmModal", () => {
  it("offers the newest version that fits, unpinned, and pins any other", async () => {
    const w = open([version("v3", false, ">=9"), version("v2", true), version("v1", true)])
    expect(w.find("select").element.value).toBe("v2")
    expect(w.text()).not.toContain("untried")
    await press(w)
    expect(install).toHaveBeenLastCalledWith("@demo", { onNode: "_host" })
    await w.setProps({ pkg: { ...w.props("pkg") } })
    await w.find("select").setValue("v3")
    expect(w.text()).toContain("library.confirm.untried >=9")
    await press(w)
    expect(install).toHaveBeenLastCalledWith("@demo@v3", { onNode: "_host" })
  })

  it("installs on the machine whose packages are shown", async () => {
    await press(open([version("v2", true)], "desk"))
    expect(install).toHaveBeenLastCalledWith("@demo", { onNode: "desk" })
  })

  it("stays with what there is to tell about the package", async () => {
    install.mockResolvedValue({ name: "demo", notes: [{ text: "demo needs pots", said: {} }] })
    const w = open([version("v1", true)])
    await press(w)
    expect(w.find("[data-test=install-notes]").text()).toBe("demo needs pots")
  })

  it("still installs when no version fits, with the package's range in the note", async () => {
    const w = open([version("v3", false)])
    expect(w.text()).toContain("library.confirm.untried <3")
    await press(w)
    expect(install).toHaveBeenLastCalledWith("@demo", { onNode: "_host" })
  })
})
