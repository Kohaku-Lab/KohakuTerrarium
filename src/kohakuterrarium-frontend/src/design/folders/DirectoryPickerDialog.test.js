import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { browseDirectories, makeFolder, pickFolderNative } = vi.hoisted(() => ({
  browseDirectories: vi.fn(),
  makeFolder: vi.fn(),
  pickFolderNative: vi.fn(),
}))
const made = []
vi.mock("@/platform/api/api", () => ({
  filesAPI: {
    browseDirectories,
    makeFolder,
    at: (node) => ({ makeFolder: async (path) => made.push([node, path]) }),
  },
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

beforeEach(() => {
  vi.clearAllMocks()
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
    await entry(wrapper, "/worker/old/src").trigger("click")
    await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["/worker/old/src"]])
  })

  it.each(["enter", "button"])("takes a typed path, by %s, where it lists none", async (by) => {
    browseDirectories.mockRejectedValue(new Error("too old"))
    const wrapper = await openThere()
    const input = wrapper.get('[data-testid="remote-workspace-path"]')
    expect(input.element.value).toBe("/worker/old")
    await input.setValue("/worker/new")
    if (by === "enter") await input.trigger("keyup.enter")
    else await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["/worker/new"]])
  })

  it("makes a new folder on that machine", async () => {
    browseDirectories.mockImplementation(async (path) => ({
      current: { name: path, path },
      parent: "/worker",
      directories: [],
    }))
    const wrapper = mountPicker({ onNode: "worker-1", initialPath: "/worker/old" })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await wrapper.get('[data-testid="picker-new-folder"]').trigger("click")
    await wrapper.get('[data-testid="picker-folder-name"]').setValue("new")
    await wrapper.get('[data-testid="picker-make-folder"]').trigger("click")
    await flushPromises()
    expect(made).toEqual([["worker-1", "/worker/old/new"]])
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
    await button(wrapper, "selectHighlighted").trigger("click")
    await flushPromises()
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\my repo"]])
  })

  it("picks nothing when the typed folder is not there", async () => {
    const wrapper = await openAt("C:\\work")
    await at(wrapper, "picker-path").trigger("click")
    await at(wrapper, "picker-path-input").setValue("C:\\gone")
    await button(wrapper, "selectHighlighted").trigger("click")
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
    await button(wrapper, "selectHighlighted").trigger("click")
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

  it("never shows the loading hint when a listing answers quickly", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held, "C:\\")
    await entry(wrapper, "C:\\").trigger("click")
    await settle(held["C:\\"][0], folderListing("C:\\work", "C:\\", "C:\\work\\a"))
    await new Promise((resolve) => setTimeout(resolve, 320))
    expect(loadingHint(wrapper).exists()).toBe(false)
  })

  it("drops the hint for the empty text and for an error", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held)
    await settle(held[""][0], rootsListing())
    expect(loadingHint(wrapper).exists()).toBe(false)
    expect(wrapper.text()).toContain("studio.picker.noRoots")

    await button(wrapper, "roots").trigger("click")
    await settle(held[""][1], new Error("server is away"))
    expect(loadingHint(wrapper).exists()).toBe(false)
    expect(wrapper.text()).toContain("server is away")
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
      const held = holdListings()
      const wrapper = await openAtRoots(held, "C:\\", "X:\\")
      await entry(wrapper, "X:\\").trigger("click")
      await entry(wrapper, "C:\\").trigger("click")
      await settle(held["C:\\"][0], folderListing("C:\\", null, "C:\\work"))

      await settle(held["X:\\"][0], late)
      expect(entry(wrapper, "C:\\work")).toBeTruthy()
      expect(wrapper.text()).not.toContain("X:")
      await button(wrapper, "selectHighlighted").trigger("click")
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
    expect(button(wrapper, "selectHighlighted").element.disabled).toBe(false)

    await button(wrapper, "roots").trigger("click")
    expect(button(wrapper, "selectHighlighted").element.disabled).toBe(true)
  })

  it("does not repeat the current folder in a separate button", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")

    expect(button(wrapper, "useThisFolder")).toBeUndefined()
    expect(wrapper.text()).not.toContain("studio.picker.useThisFolder")
  })

  it("shows the whole path on hover and clips its beginning", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    const bar = wrapper.get('[data-testid="picker-path"]')
    const head = wrapper.get('[data-testid="picker-path-head"]')
    const tail = wrapper.get('[data-testid="picker-path-tail"]')

    expect(bar.attributes("title")).toBe("C:\\work")
    expect(head.text()).toBe("C:\\")
    expect(head.attributes("dir")).toBe("rtl")
    expect(head.classes()).toContain("truncate")
    expect(tail.text()).toBe("work")
    expect(bar.text()).toBe("C:\\work")
  })

  it("never clips the last segment of the path", async () => {
    const held = holdListings()
    const longName = "最后一个文件夹的名字再长也要显示完整".repeat(2)
    const full = `C:\\work\\${longName}`
    const wrapper = await openFolder(held, full, "C:\\work\\a")

    expect(wrapper.get('[data-testid="picker-path"]').attributes("title")).toBe(full)
    const head = wrapper.get('[data-testid="picker-path-head"]')
    expect(head.text()).toBe("C:\\work\\")
    expect(head.classes()).toContain("truncate")
    const tail = wrapper.get('[data-testid="picker-path-tail"]')
    expect(tail.text()).toBe(longName)
    expect(tail.classes()).not.toContain("truncate")
    expect(tail.classes()).toContain("break-words")
  })

  it("keeps a long folder name whole and lets its path shrink", async () => {
    const held = holdListings()
    const longName = "这是一个非常非常长的文件夹名字".repeat(3)
    const full = `C:\\work\\${longName}`
    const wrapper = await openAtRoots(held, "C:\\")
    await entry(wrapper, "C:\\").trigger("click")
    await settle(held["C:\\"][0], {
      current: folder("C:\\work"),
      parent: "C:\\",
      roots: [folder("C:\\")],
      directories: [{ name: longName, path: full, type: "directory" }],
    })
    const name = wrapper.get('[data-testid="entry-name"]')
    expect(name.text()).toBe(longName)
    expect(name.classes()).not.toContain("truncate")
    expect(name.classes()).toContain("break-words")
    await wrapper.get('[data-testid="entry-open"]').trigger("click")
    expect(held[full]).toHaveLength(1)
  })

  it("keeps a long root name whole too", async () => {
    const held = holdListings()
    const root = "C:\\一个同样很长的根目录名字".repeat(3)
    const wrapper = await openAtRoots(held, root)
    const name = wrapper.get('[data-testid="entry-name"]')
    expect(name.text()).toBe(root)
    expect(name.classes()).not.toContain("truncate")
    expect(name.classes()).toContain("break-words")
  })

  it("selects the current folder again when the highlighted folder is clicked again", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    expect(entry(wrapper, "C:\\work\\a").classes()).toContain("border-iolite")

    await entry(wrapper, "C:\\work\\a").trigger("click")
    expect(entry(wrapper, "C:\\work\\a").classes()).not.toContain("border-iolite")
    expect(entry(wrapper, "C:\\work\\b").classes()).not.toContain("border-iolite")
    expect(button(wrapper, "selectHighlighted").element.disabled).toBe(false)
    await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work"]])
  })

  it("keeps a folder highlighted while another one was being opened", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await entry(wrapper, "C:\\work\\b").trigger("click")
    expect(loadingHint(wrapper).exists()).toBe(false)

    await settle(held["C:\\work\\a"][0], folderListing("C:\\work\\a", "C:\\work"))
    await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\b"]])
  })

  it("keeps opening a folder whose second click of the double click comes late", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await waitForHint()
    expect(loadingHint(wrapper).exists()).toBe(true)
  })

  it("does not offer a folder that could not be opened", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("timed out"))
    expect(wrapper.text()).toContain("timed out")
    expect(entry(wrapper, "C:\\work\\a").element.disabled).toBe(true)
    await button(wrapper, "selectHighlighted").trigger("click")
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
    expect(button(wrapper, "selectHighlighted").element.disabled).toBe(false)
    await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work\\b"]])
  })

  it("selects the current folder again when the folder that failed was selected", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a", "C:\\work\\b")
    await entry(wrapper, "C:\\work\\a").trigger("click")
    await entry(wrapper, "C:\\work\\a").trigger("dblclick")
    await settle(held["C:\\work\\a"][0], new Error("Permission denied"))

    expect(wrapper.text()).toContain("Permission denied")
    expect(button(wrapper, "selectHighlighted").element.disabled).toBe(false)
    await button(wrapper, "selectHighlighted").trigger("click")
    expect(wrapper.emitted("pick")).toEqual([["C:\\work"]])
  })

  it("dims the up button when the parent folder cannot be opened", async () => {
    const held = holdListings()
    const wrapper = await openFolder(held, "C:\\work", "C:\\work\\a")
    await button(wrapper, "up").trigger("click")
    await settle(held["C:\\"][1], new Error("Permission denied"))

    expect(entry(wrapper, "C:\\work\\a")).toBeTruthy()
    expect(button(wrapper, "up").element.disabled).toBe(true)
    expect(button(wrapper, "up").classes()).toContain("opacity-50")
    await button(wrapper, "up").trigger("click")
    expect(held["C:\\"]).toHaveLength(2)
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

  it("never claims there are no roots while it closes before they arrived", async () => {
    const held = holdListings()
    const wrapper = await openAtRoots(held)
    const { signal } = browseDirectories.mock.lastCall[1]
    await wrapper.setProps({ modelValue: false })
    await flushPromises()
    expect(signal.aborted).toBe(true)
    expect(wrapper.text()).not.toContain("studio.picker.noRoots")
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
