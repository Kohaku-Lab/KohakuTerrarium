import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { browseDirectories, makeFolder, pickFolderNative, at, projects } = vi.hoisted(() => ({
  projects: vi.fn(),
  at: vi.fn(),
  browseDirectories: vi.fn(),
  makeFolder: vi.fn(),
  pickFolderNative: vi.fn(),
}))
vi.mock("@/platform/api/api", () => ({
  filesAPI: { browseDirectories, makeFolder, at },
  projectsAPI: { list: projects },
}))
vi.mock("@/platform/desktop/hostBridge", () => ({ pickFolderNative }))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import { useHostsStore } from "@/platform/hosts/hosts"

import DirectoryPickerDialog from "./DirectoryPickerDialog.vue"

function mountPicker(props = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const wrapper = mount(DirectoryPickerDialog, {
    props: { modelValue: false, ...props },
    global: {
      plugins: [pinia],
      stubs: {
        ElDialog: {
          props: ["modelValue"],
          template: '<div><slot /><slot name="footer" /></div>',
        },
        KButton: {
          template: "<button><slot /></button>",
        },
      },
    },
  })
  return wrapper
}

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

const folder = (path) => ({ name: path, path, type: "directory" })
const rootsListing = (...paths) => ({
  current: null,
  parent: null,
  roots: paths.map(folder),
  directories: [],
})
const folderListing = (path, parent, ...children) => ({
  current: folder(path),
  parent,
  roots: [folder("C:\\")],
  directories: children.map(folder),
})

/** Hand every listing request a promise the test settles; requests are kept by path, the roots under "". */
function holdListings() {
  const held = {}
  browseDirectories.mockImplementation((path) => {
    const request = deferred()
    const key = path || ""
    held[key] = [...(held[key] || []), request]
    return request.promise
  })
  return held
}

async function settle(request, data) {
  if (data instanceof Error) request.reject(data)
  else request.resolve(data)
  await flushPromises()
}

const loadingHint = (wrapper) => wrapper.find('[data-testid="picker-loading"]')
const waitForHint = async () => {
  await new Promise((resolve) => setTimeout(resolve, 320))
  await flushPromises()
}
const entry = (wrapper, path) =>
  wrapper.findAll("button").find((button) => button.text().includes(path))
const button = (wrapper, key) =>
  wrapper.findAll("button").find((item) => item.text() === `studio.picker.${key}`)
/** The button that takes the marked folder; it names that one when there is one. */
const choose = (wrapper) => button(wrapper, "use") || button(wrapper, "selectHighlighted")

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  projects.mockResolvedValue({ projects: [] })
  browseDirectories.mockResolvedValue({ current: null, roots: [], directories: [] })
  pickFolderNative.mockResolvedValue(undefined)
})

describe("DirectoryPickerDialog on another machine", () => {
  async function openThere() {
    const wrapper = mountPicker({ onNode: "worker-1", initialPath: "/worker/old" })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    return wrapper
  }

  it("lists the folders of that machine, never those of this computer", async () => {
    const there = { "/worker/old": folderListing("/worker/old", "/worker", "/worker/old/src") }
    browseDirectories.mockImplementation(async (path, { node }) =>
      node === "worker-1" ? there[path] : rootsListing("C:\\"),
    )
    const wrapper = await openThere()
    expect(pickFolderNative).not.toHaveBeenCalled()
    at.mockImplementation((node) => ({
      makeFolder: async (made) =>
        (there[made] = folderListing(`${made} on ${node}`, "/worker/old")),
    }))
    await wrapper.get("[data-testid=picker-new-folder]").trigger("click")
    await wrapper.get("[data-testid=picker-folder-name]").setValue("new")
    await wrapper.get("[data-testid=picker-make-folder]").trigger("click")
    await flushPromises()
    expect(wrapper.get("[data-testid=picker-path]").attributes("title")).toBe(
      "/worker/old/new on worker-1",
    )
    expect(makeFolder).not.toHaveBeenCalled()
    await button(wrapper, "up").trigger("click")
    await flushPromises()
    await entry(wrapper, "/worker/old/src").trigger("click")
    await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["/worker/old/src"]])
  })

  it.each(["enter", "button"])("takes a typed path, by %s, where it lists none", async (by) => {
    browseDirectories.mockRejectedValue(new Error("too old"))
    const wrapper = await openThere()
    const input = wrapper.get('[data-testid="remote-workspace-path"]')
    expect(input.element.value).toBe("/worker/old")
    await input.setValue("/worker/new")
    if (by === "enter") await input.trigger("keydown.enter")
    else await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["/worker/new"]])
  })
})

describe("DirectoryPickerDialog typed path and new folder", () => {
  const at = (wrapper, id) => wrapper.get(`[data-testid="${id}"]`)
  async function openAt(path) {
    browseDirectories.mockImplementation(async (asked) => {
      if (asked === "C:\\gone") throw new Error("No such folder")
      return asked ? folderListing(asked, "C:\\") : rootsListing("C:\\")
    })
    const wrapper = mountPicker({ initialPath: path })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    return wrapper
  }

  it("picks a pasted path at once, without the quotes Windows puts around it", async () => {
    const wrapper = await openAt("")
    await at(wrapper, "picker-path-input").setValue('"C:\\work\\my repo"')
    await choose(wrapper).trigger("click")
    await flushPromises()
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\my repo"]])
  })

  it("picks nothing when the typed folder is not there", async () => {
    const wrapper = await openAt("C:\\work")
    await at(wrapper, "picker-path").trigger("click")
    await at(wrapper, "picker-path-input").setValue("C:\\gone")
    await choose(wrapper).trigger("click")
    await flushPromises()
    expect(wrapper.emitted("pick")).toBeUndefined()
    expect(wrapper.text()).toContain("No such folder")
  })

  it.each([
    ["C:\\", "C:\\new"],
    ["C:\\work", "C:\\work\\new"],
    ["/home/me", "/home/me/new"],
  ])("makes a folder in %s and goes into it", async (path, made) => {
    const wrapper = await openAt(path)
    await at(wrapper, "picker-new-folder").trigger("click")
    await at(wrapper, "picker-folder-name").setValue(" new ")
    await at(wrapper, "picker-make-folder").trigger("click")
    await flushPromises()
    expect(makeFolder).toHaveBeenCalledExactlyOnceWith(made)
    await choose(wrapper).trigger("click")
    await flushPromises()
    expect(wrapper.emitted("pick")).toEqual([[made]])
  })
})

describe("DirectoryPickerDialog native dialog", () => {
  it("emits the folder the OS dialog returned and never shows the web picker", async () => {
    pickFolderNative.mockResolvedValue("C:\\work\\repo")
    const wrapper = mountPicker({ initialPath: "C:\\work" })

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(pickFolderNative).toHaveBeenCalledWith({
      title: "studio.picker.title",
      defaultPath: "C:\\work",
    })
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\repo"]])
    expect(wrapper.emitted("update:modelValue")).toEqual([[false]])
    expect(browseDirectories).not.toHaveBeenCalled()
  })

  it("closes without a pick, and without the web picker, when the user cancels", async () => {
    pickFolderNative.mockResolvedValue(null)
    const wrapper = mountPicker()

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(wrapper.emitted("pick")).toBeUndefined()
    expect(wrapper.emitted("update:modelValue")).toEqual([[false]])
    expect(browseDirectories).not.toHaveBeenCalled()
  })

  it("falls back to the web picker when the shell has no dialog", async () => {
    const wrapper = mountPicker({ initialPath: "/home/me" })

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(pickFolderNative).toHaveBeenCalledTimes(1)
    expect(browseDirectories).toHaveBeenCalledWith("/home/me", expect.anything())
    expect(wrapper.emitted("pick")).toBeUndefined()
  })

  it("keeps the web picker for a remote host, whose filesystem the OS dialog cannot show", async () => {
    pickFolderNative.mockResolvedValue("C:\\wrong")
    const wrapper = mountPicker()
    const hosts = useHostsStore()
    hosts.hosts = [{ id: "h1", url: "https://far.example" }]
    hosts.activeHostId = "h1"

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(pickFolderNative).not.toHaveBeenCalled()
    expect(browseDirectories).toHaveBeenCalled()
  })
})

describe("DirectoryPickerDialog while a listing is slow", () => {
  async function openAtRoots(held, ...paths) {
    const wrapper = mountPicker()
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    if (paths.length) await settle(held[""].at(-1), rootsListing(...paths))
    return wrapper
  }

  it("says it is loading on first open, then shows the roots", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held)

    expect(loadingHint(wrapper).exists()).toBe(false)
    await waitForHint()
    expect(loadingHint(wrapper).text()).toBe("studio.picker.loading")
    expect(wrapper.text()).not.toContain("studio.picker.noRoots")

    await settle(held[""][0], rootsListing("C:\\", "D:\\"))
    expect(loadingHint(wrapper).exists()).toBe(false)
    expect(entry(wrapper, "C:\\")).toBeTruthy()
    expect(entry(wrapper, "D:\\")).toBeTruthy()
  })

  it("says it is loading while a folder opens, from the roots and from another folder", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held, "C:\\")

    await entry(wrapper, "C:\\").trigger("click")
    expect(loadingHint(wrapper).exists()).toBe(false)
    await waitForHint()
    expect(loadingHint(wrapper).exists()).toBe(true)
    await settle(held["C:\\"][0], folderListing("C:\\", null, "C:\\work"))
    expect(loadingHint(wrapper).exists()).toBe(false)

    await entry(wrapper, "C:\\work").trigger("dblclick")
    await waitForHint()
    expect(loadingHint(wrapper).exists()).toBe(true)
    expect(wrapper.text()).not.toContain("studio.picker.noSubdirs")
    await settle(held["C:\\work"][0], folderListing("C:\\work", "C:\\"))
    expect(loadingHint(wrapper).exists()).toBe(false)
    expect(wrapper.text()).toContain("studio.picker.noSubdirs")
  })

  it("lets another root be opened while one does not answer, and ignores its late answer", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held, "C:\\", "X:\\")

    await entry(wrapper, "X:\\").trigger("click")
    expect(entry(wrapper, "C:\\").element.disabled).toBe(false)
    await entry(wrapper, "C:\\").trigger("click")

    await settle(held["X:\\"][0], folderListing("X:\\", null, "X:\\late"))
    await waitForHint()
    expect(loadingHint(wrapper).exists()).toBe(true)
    expect(wrapper.text()).not.toContain("X:\\late")

    await settle(held["C:\\"][0], folderListing("C:\\", null, "C:\\work"))
    expect(loadingHint(wrapper).exists()).toBe(false)
    expect(entry(wrapper, "C:\\work")).toBeTruthy()
  })

  it("ignores an older request that answers, or fails, after the newer one", async () => {
    for (const late of [folderListing("X:\\", null, "X:\\late"), new Error("X: timed out")]) {
      localStorage.clear()
      const held = holdListings()
      const wrapper = await openAtRoots(held, "C:\\", "X:\\")
      await entry(wrapper, "X:\\").trigger("click")
      await entry(wrapper, "C:\\").trigger("click")
      await settle(held["C:\\"][0], folderListing("C:\\", null, "C:\\work"))

      await settle(held["X:\\"][0], late)
      expect(entry(wrapper, "C:\\work")).toBeTruthy()
      expect(wrapper.text()).not.toContain("X:")
      await choose(wrapper).trigger("click")
      expect(wrapper.emitted("pick")).toEqual([["C:\\"]])
    }
  })

  it("cancels the request it no longer needs, and asks only once for repeated clicks", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held, "C:\\", "X:\\")
    await entry(wrapper, "X:\\").trigger("click")
    await entry(wrapper, "X:\\").trigger("click")
    expect(held["X:\\"]).toHaveLength(1)
    const { signal } = browseDirectories.mock.lastCall[1]
    expect(signal.aborted).toBe(false)

    await entry(wrapper, "C:\\").trigger("click")
    expect(signal.aborted).toBe(true)
  })

  async function openFolder(held, path, ...children) {
    const wrapper = await openAtRoots(held, "C:\\")
    await entry(wrapper, "C:\\").trigger("click")
    await settle(held["C:\\"][0], folderListing(path, "C:\\", ...children))
    return wrapper
  }

  it("offers no folder while another one is being opened", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    expect(choose(wrapper).element.disabled).toBe(false)

    await button(wrapper, "roots").trigger("click")
    expect(choose(wrapper).element.disabled).toBe(true)
  })

  it("selects the current folder again when the highlighted folder is clicked again", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    expect(entry(wrapper, "C:\\work\\a").classes()).toContain("border-iolite")

    await entry(wrapper, "C:\\work\\a").trigger("click")
    expect(entry(wrapper, "C:\\work\\a").classes()).not.toContain("border-iolite")
    expect(entry(wrapper, "C:\\work\\b").classes()).not.toContain("border-iolite")
    expect(choose(wrapper).element.disabled).toBe(false)
    await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work"]])
  })

  it("stays in the current folder when a subfolder cannot be opened", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))

    expect(wrapper.text()).toContain("Permission denied")
    expect(wrapper.text()).toContain("C:\\work")
    expect(wrapper.text()).not.toContain("studio.picker.chooseRoot")
    expect(wrapper.text()).not.toContain("studio.picker.allowedRoots")
    const blocked = entry(wrapper, "C:\\work\\a")
    expect(blocked).toBeTruthy()
    expect(blocked.element.disabled).toBe(true)
    expect(blocked.classes()).toContain("opacity-50")
    expect(entry(wrapper, "C:\\work\\b").element.disabled).toBe(false)
    expect(loadingHint(wrapper).exists()).toBe(false)
  })

  it("keeps a folder that could not be opened from being clicked, opened, or picked", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))

    const blocked = entry(wrapper, "C:\\work\\a")
    expect(blocked.element.disabled).toBe(true)
    await blocked.trigger("click")
    await blocked.trigger("dblclick")
    expect(held["C:\\work\\a"]).toHaveLength(1)
    expect(wrapper.emitted("pick")).toBeUndefined()

    await entry(wrapper, "C:\\work\\b").trigger("click")
    expect(choose(wrapper).element.disabled).toBe(false)
    await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\b"]])
  })

  it("selects the current folder again when the folder that failed was selected", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))

    expect(wrapper.text()).toContain("Permission denied")
    expect(choose(wrapper).element.disabled).toBe(false)
    await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work"]])
  })

  it("tries a blocked folder again after leaving the folder and coming back", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))
    expect(entry(wrapper, "C:\\work\\a").element.disabled).toBe(true)

    await button(wrapper, "up").trigger("click")
    await settle(held["C:\\"][1], folderListing("C:\\", null, "C:\\work"))
    await entry(wrapper, "C:\\work").trigger("dblclick")
    await settle(held["C:\\work"][0], folderListing("C:\\work", "C:\\", "C:\\work\\a"))
    expect(entry(wrapper, "C:\\work\\a").element.disabled).toBe(false)
  })

  it("tries a blocked folder again the next time the dialog opens", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))
    expect(entry(wrapper, "C:\\work\\a").element.disabled).toBe(true)

    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true, initialPath: "C:\\work" })
    await flushPromises()
    await settle(held["C:\\work"][0], folderListing("C:\\work", "C:\\", "C:\\work\\a"))
    expect(entry(wrapper, "C:\\work\\a").element.disabled).toBe(false)
  })

  it("starts over when reopened, without the folder or the late answer of the last time", async () => {
    const held = holdListings()
    const wrapper = mountPicker({ initialPath: "X:\\old" })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await wrapper.setProps({ modelValue: false })
    await settle(held["X:\\old"][0], new Error("X: timed out"))
    expect(held[""]).toBeUndefined()

    await wrapper.setProps({ modelValue: true, initialPath: "C:\\work" })
    await flushPromises()
    await settle(held["C:\\work"][0], folderListing("C:\\work", "C:\\", "C:\\work\\a"))
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true, initialPath: "" })
    await flushPromises()

    expect(loadingHint(wrapper).exists()).toBe(false)
    await waitForHint()
    expect(loadingHint(wrapper).exists()).toBe(true)
    expect(wrapper.text()).not.toContain("C:\\work")
  })

  it("falls back to the roots when the starting folder is gone", async () => {
    const held = holdListings()
    const wrapper = mountPicker({ initialPath: "C:\\gone" })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await settle(held["C:\\gone"][0], new Error("Not found"))
    await settle(held[""][0], rootsListing("C:\\"))
    expect(entry(wrapper, "C:\\")).toBeTruthy()
  })

  it("shows the folders of another machine when a listing of this one answers late", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held)
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true, onNode: "worker-1", initialPath: "/worker" })
    await flushPromises()
    await settle(held["/worker"][0], folderListing("/worker", null, "/worker/src"))
    await settle(held[""][0], rootsListing("C:\\"))
    expect(entry(wrapper, "/worker/src")).toBeTruthy()
    expect(entry(wrapper, "C:\\")).toBeUndefined()
  })
})

describe("DirectoryPickerDialog where it begins", () => {
  const parents = {
    "D:\\work": "D:\\",
    "D:\\work\\shop": "D:\\work",
    "E:\\": null,
    "E:\\lab": "E:\\",
  }
  const shown = (wrapper) => wrapper.find('[data-testid="picker-path"]').attributes("title")

  beforeEach(() => {
    const project = (path, last_active, more) => ({ path, last_active, exists: true, ...more })
    projects.mockResolvedValue({
      projects: [
        project("E:\\films", "2026-10-01"),
        project("D:\\work\\shop", "2026-12-30"),
        project("D:\\work\\blog", "2026-12-20"),
        project("/srv/a", "2026-12-31", { node: "worker-1" }),
      ],
    })
    browseDirectories.mockImplementation(async (path) => {
      if (!path) return rootsListing("D:\\", "E:\\")
      if (!(path in parents)) throw new Error("Not found")
      const inside = Object.keys(parents).filter((one) => parents[one] === path)
      return folderListing(path, parents[path], ...inside)
    })
  })

  async function open(props) {
    const wrapper = mountPicker(props)
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    return wrapper
  }

  it("begins beside the newest projects, and the next time where something was chosen", async () => {
    const wrapper = await open({ purpose: "project" })
    expect(shown(wrapper)).toBe("D:\\work")
    await button(wrapper, "roots").trigger("click")
    await flushPromises()
    await entry(wrapper, "E:\\").trigger("click")
    await flushPromises()
    await entry(wrapper, "E:\\lab").trigger("click")
    await choose(wrapper).trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["E:\\lab"]])

    expect(shown(await open({ purpose: "project" }))).toBe("E:\\")
    expect(shown(await open({ purpose: "gems" }))).toBe("D:\\work")
    expect(shown(await open({ purpose: "project", initialPath: "D:\\work" }))).toBe("D:\\work")
  })

  it("goes on where one looked around, and leaves a place that is gone", async () => {
    const wrapper = await open({ purpose: "project" })
    await entry(wrapper, "D:\\work\\shop").trigger("dblclick")
    await flushPromises()
    await wrapper.setProps({ modelValue: false })
    expect(shown(await open({ purpose: "project" }))).toBe("D:\\work\\shop")

    delete parents["D:\\work\\shop"]
    const again = await open({ purpose: "project" })
    parents["D:\\work\\shop"] = "D:\\work"
    expect(shown(again)).toBe("D:\\work")
    expect(again.text()).not.toContain("Not found")
  })
})
