import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: {
    session: vi.fn(),
    list: vi.fn(),
    version: vi.fn(),
    blob: vi.fn(),
    image: vi.fn(),
    restore: vi.fn(),
    remove: vi.fn(),
    save: vi.fn(),
    failed: vi.fn(),
  },
}))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  const filesAPI = { ...real.filesAPI, saveNew: vi.fn() }
  return { ...real, filesAPI, sessionAPI: { ...real.sessionAPI, getActive: vi.fn() } }
})
vi.mock("@/platform/clipboard/clipboardMedia", () => ({
  copyText: vi.fn(async () => {}),
  copyImage: vi.fn(async () => {}),
  saveBlob: vi.fn(),
}))

import CanvasSide from "./CanvasSide.vue"
import { settleDeletions } from "@/features/attention/deleteWithUndo"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { provideSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useWaitingPearls } from "@/features/canvas/waiting/useWaitingPearls"
import { useInstancesStore } from "@/features/shell/store/instances"
import { filesAPI, sessionAPI } from "@/platform/api/api"
import { copyText, saveBlob } from "@/platform/clipboard/clipboardMedia"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

const version = (number, change = { kind: "edited", edits: 1 }, extra = {}) => ({
  version_id: `v${number}`,
  ids: [`v${number}`],
  number,
  title: "Plan",
  media_type: "text/html",
  made_by: "creature",
  made_at: 100,
  change,
  ...extra,
})
const page = (...versions) => ({ pearl_id: "w1", kind: "page", title: "Plan", versions })
const AppFrame = {
  props: ["widget", "host", "html", "bar", "pointing"],
  emits: ["pointed"],
  template:
    "<div data-test='frame' :data-live='Boolean(host)' :data-pointing='pointing'>{{ html }}</div>",
}
const DiffView = {
  props: ["original", "modified", "language"],
  template: "<div data-test='diff'>{{ original }}|{{ modified }}|{{ language }}</div>",
}
const CodeFileView = {
  props: ["text", "language", "picking"],
  emits: ["pick"],
  template: "<pre data-test='code' :data-language='language'>{{ text }}</pre>",
}

const MonacoEditor = {
  props: ["content", "language"],
  emits: ["change", "save"],
  template:
    "<textarea data-test='monaco' :value='content' @input=\"$emit('change', $event.target.value)\" />",
}

let wrapper, canvas, ctx, chat
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.clearAllMocks()
  pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({
    title: "Plan",
    html: `<p>${id}</p>`,
    data: null,
    allowed_hosts: [],
    state: {},
  }))
})
afterEach(() => wrapper?.unmount())

async function open(pearls, instance = {}, away = "") {
  pearlsAPI.list.mockResolvedValue({ recorded: true, pearls })
  pearlsAPI.session.mockResolvedValue({})
  chat = reactive({
    activeTab: "alice",
    secondTab: "",
    away,
    machineAwayAt: () => chat.away,
    openTab(tab) {
      this.activeTab = tab
    },
    messagesByTab: {},
    runningJobs: {},
    _historyLoaded: true,
    pearlRevisionByTab: {},
    branchViewByTab: {},
    _browsedBranchByTab: {},
  })
  const Host = defineComponent({
    setup() {
      const creatures = [{ name: "alice", creature_id: "c1" }]
      ctx = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", creatures, ...instance }),
          instanceId: ref("g1"),
          chat,
        }),
      )
      canvas = provideSessionCanvas(ctx, { phone: ref(false) })
      useWaitingPearls()
      return () => h(CanvasSide)
    },
  })
  wrapper = mount(Host, {
    global: { stubs: { AppFrame, DiffView, CodeFileView, MonacoEditor, teleport: true } },
  })
  await flushPromises()
}
const at = (name) => wrapper.find(`[data-test='${name}']`)
const click = async (name) => {
  await at(name).trigger("click")
  await flushPromises()
}

describe("CanvasSide", () => {
  it("explains what a pearl is while there is none", async () => {
    await open([])
    expect(at("canvas-empty").text()).toContain("A pearl is something a creature made or you kept.")
    expect(at("canvas-more").exists()).toBe(false)
  })

  it("runs the latest version with its creature and an earlier one on its own", async () => {
    await open([page(version(1, { kind: "made" }), version(2))])
    expect(at("canvas-versions").text()).toBe("Version 2")
    expect(at("pearl-notice").exists()).toBe(false)
    expect(at("frame").attributes("data-live")).toBe("true")

    await click("canvas-versions")
    const rows = wrapper.findAll("[data-test='canvas-version']")
    expect(rows.map((row) => row.find("b").text())).toEqual(["1 change", "First version"])
    expect(rows[0].text()).toContain("latest")
    await rows[1].trigger("click")
    await flushPromises()
    expect(at("canvas-menu").exists()).toBe(false)
    expect(at("pearl-notice").text()).toContain("Viewing version 1")
    expect(at("frame").text()).toBe("<p>v1</p>")
    expect(at("frame").attributes("data-live")).toBe("false")

    await click("pearl-compare")
    const sides = wrapper.findAll("[data-test='pearl-sides'] figure")
    expect(sides.map((side) => side.find("figcaption").text())).toEqual(["Version 1", "Version 2"])
    expect(sides.map((side) => side.find("[data-test='frame']").text())).toEqual([
      "<p>v1</p>",
      "<p>v2</p>",
    ])
    // Neither side is the running page: using them changes nothing.
    expect(sides.map((side) => side.find("[data-test='frame']").attributes("data-live"))).toEqual([
      "false",
      "false",
    ])
    await click("canvas-source")
    expect(at("diff").text()).toBe("<p>v1</p>|<p>v2</p>|html")
    await click("canvas-source")
    expect(at("diff").exists()).toBe(false)
    await click("pearl-latest")
    expect(at("pearl-notice").exists()).toBe(false)
    expect(at("diff").exists()).toBe(false)
    expect(at("frame").text()).toBe("<p>v2</p>")
  })

  it("tells the creature what fails in the page that runs with it, not in an earlier one", async () => {
    vi.useFakeTimers()
    pearlsAPI.failed.mockResolvedValue(true)
    const error = { message: "x is undefined", line: 2, sent: false }
    const errors = () => wrapper.findComponent(AppFrame).props("host")?.pageErrors
    await open([page(version(1, { kind: "made" }), version(2))])
    errors().failed(error)
    await vi.advanceTimersByTimeAsync(400)
    const scope = { session: "g1", creature: "c1" }
    const told = [scope, "w1", "v2", [{ message: "x is undefined", line: 2 }]]
    expect(pearlsAPI.failed.mock.calls).toEqual([told])
    expect(errors().told()).toBe(true)
    await click("canvas-versions")
    await wrapper.findAll("[data-test='canvas-version']")[1].trigger("click")
    await flushPromises()
    expect(errors()).toBe(undefined)
    wrapper.unmount()

    await open([page(version(1))], { state: "paused" })
    errors().failed(error)
    await vi.advanceTimersByTimeAsync(400)
    expect(pearlsAPI.failed.mock.calls).toHaveLength(1)
    vi.useRealTimers()
  })

  it("draws a document, shows its source, and compares two versions of its text", async () => {
    pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({ text: `# ${id}` }))
    const text = { media_type: "text/markdown" }
    await open([{ ...page(version(1, undefined, text), version(2, undefined, text)), kind: "doc" }])
    expect(at("pearl-doc").find("h1").text()).toBe("v2")
    expect(at("frame").exists()).toBe(false)
    await click("canvas-source")
    expect(at("code").text()).toBe("# v2")
    await click("canvas-versions")
    await wrapper.findAll("[data-test='canvas-version']")[1].trigger("click")
    await flushPromises()
    await click("pearl-compare")
    expect(at("diff").text()).toBe("# v1|# v2|markdown")
    expect(at("canvas-source").exists()).toBe(false)
    await click("canvas-more")
    expect(at("canvas-fullscreen").exists()).toBe(false)
    pearlsAPI.blob.mockResolvedValue(new Blob(["# v1"]))
    await click("canvas-download")
    expect(saveBlob.mock.calls[0][1]).toBe("Plan.md")
  })

  it("shows code with its language and no source button", async () => {
    pearlsAPI.version.mockResolvedValue({ text: "x = 1" })
    const code = version(1, { kind: "made" }, { title: "a.py", media_type: "text/plain" })
    await open([{ pearl_id: "p1", kind: "code", title: "a.py", versions: [code] }])
    expect(at("code").text()).toBe("x = 1")
    expect(at("code").attributes("data-language")).toBe("python")
    expect(at("canvas-source").exists()).toBe(false)
  })

  describe("the user's own change", () => {
    const doc = (...versions) => ({ ...page(...versions), kind: "doc" })
    const pearlsNow = (...versions) => ({ recorded: true, pearls: [doc(...versions)] })
    const text = { media_type: "text/markdown" }
    const v1 = version(1, { kind: "made" }, text)
    const v2 = version(2, { kind: "edited" }, { ...text, made_by: "user" })
    beforeEach(() => {
      pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({
        text: `text of ${id}`,
      }))
    })

    it("is saved as the next version, title too, and what is written stays until then", async () => {
      await open([doc(v1)])
      await click("canvas-edit")
      expect(at("monaco").element.value).toBe("text of v1")
      expect(at("canvas-edit").exists()).toBe(false)
      expect(at("canvas-source").exists()).toBe(false)
      await at("monaco").setValue("mine")
      await at("pearl-edit-title").setValue("Our plan")
      wrapper.unmount()
      await open([doc(v1)])
      expect(at("monaco").element.value).toBe("mine")

      pearlsAPI.save.mockResolvedValue(pearlsNow(v1, v2))
      await click("pearl-edit-save")
      expect(pearlsAPI.save.mock.calls).toEqual([
        [
          { session: "g1", creature: "c1" },
          "w1",
          { based_on: "v1", content: "mine", title: "Our plan" },
        ],
      ])
      expect(at("pearl-editor").exists()).toBe(false)
      expect(at("pearl-doc").text()).toBe("text of v2")
      await click("canvas-versions")
      const mine = wrapper.findAll("[data-test='canvas-version']")[0]
      expect(mine.find("b").text()).toBe("Changed")
      expect(mine.text()).toContain("you")
    })

    it("asks which one to keep when the creature was faster", async () => {
      await open([doc(v1)])
      await click("canvas-edit")
      await at("monaco").setValue("mine")
      const theirs = version(2, { kind: "edited", edits: 1 }, text)
      pearlsAPI.list.mockResolvedValue(pearlsNow(v1, theirs))
      pearlsAPI.save.mockRejectedValueOnce({ response: { status: 409 } })
      await click("pearl-edit-save")
      expect(at("pearl-edit-behind").text()).toContain("alice made version 2")
      expect(at("pearl-edit-save").attributes("disabled")).toBeDefined()
      await click("pearl-edit-compare")
      expect(at("diff").text()).toBe("text of v2|mine|markdown")
      await click("pearl-edit-mine")
      pearlsAPI.save.mockResolvedValue(pearlsNow(v1, theirs, version(3, { kind: "edited" }, text)))
      await click("pearl-edit-save")
      expect(pearlsAPI.save.mock.lastCall[2]).toMatchObject({ based_on: "v2", content: "mine" })
      expect(at("canvas-versions").text()).toBe("Version 3")
    })

    it("puts both changes together when they touch different places, and only then", async () => {
      const texts = { v1: "# Plan\n\nMonday\n\nTuesday", v2: "# Plan\n\nMonday\n\nTuesday: museum" }
      pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({ text: texts[id] }))
      await open([doc(v1)])
      await click("canvas-edit")
      await at("monaco").setValue("# Plan\n\nMonday\n\nTuesday: rest")
      await at("pearl-edit-title").setValue("Our plan")
      const theirs = version(2, { kind: "edited", edits: 1 }, text)
      pearlsAPI.list.mockResolvedValue(pearlsNow(v1, theirs))
      pearlsAPI.save.mockRejectedValueOnce({ response: { status: 409 } })
      await click("pearl-edit-save")
      expect(at("pearl-edit-behind").exists()).toBe(true)
      expect(at("pearl-edit-both").exists()).toBe(false)

      await at("monaco").setValue("# Kyoto\n\nMonday\n\nTuesday")
      await click("pearl-edit-both")
      expect(at("monaco").element.value).toBe("# Kyoto\n\nMonday\n\nTuesday: museum")
      expect(at("pearl-edit-behind").exists()).toBe(false)
      pearlsAPI.save.mockResolvedValue(pearlsNow(v1, theirs, version(3, { kind: "edited" }, text)))
      await click("pearl-edit-save")
      expect(pearlsAPI.save.mock.lastCall[2]).toEqual({
        based_on: "v2",
        content: "# Kyoto\n\nMonday\n\nTuesday: museum",
        title: "Our plan",
      })
    })

    describe("while the machine of its creature is away", () => {
      const machine = async (name) => {
        chat.away = name
        const creatures = [{ name: "alice", creature_id: "c1", running: true }]
        if (name) sessionAPI.getActive.mockRejectedValue(new Error("no answer"))
        else sessionAPI.getActive.mockResolvedValue({ session_id: "g1", creatures })
        useInstancesStore().list = name ? [] : [{ id: "g1", creatures }]
        await vi.dynamicImportSettled()
        await vi.advanceTimersByTimeAsync(400)
        await flushPromises()
      }
      beforeEach(async () => {
        vi.useFakeTimers()
        await open([doc(v1)])
        await machine("desk")
        await click("canvas-edit")
        await at("monaco").setValue("mine")
        await click("pearl-edit-save")
      })
      afterEach(() => vi.useRealTimers())

      it("waits, over a reload too, and is saved once that is back", async () => {
        expect(at("pearl-edit-waits").text()).toContain("desk")
        wrapper.unmount()
        await open([doc(v1)], {}, "desk")
        expect(at("monaco").element.value).toBe("mine")
        expect(pearlsAPI.save).not.toHaveBeenCalled()

        pearlsAPI.save.mockImplementation(async () => {
          pearlsAPI.list.mockResolvedValue(pearlsNow(v1, v2))
          return pearlsNow(v1, v2)
        })
        await machine("")
        expect(pearlsAPI.save.mock.calls.map((call) => call[2])).toEqual([
          { based_on: "v1", content: "mine", title: "Plan" },
        ])
        expect(at("pearl-doc").text()).toBe("text of v2")
      })

      it("is not saved over what the creature made there meanwhile", async () => {
        const theirs = version(2, { kind: "edited", edits: 1 }, text)
        pearlsAPI.list.mockResolvedValue(pearlsNow(v1, theirs))
        pearlsAPI.save.mockRejectedValue({ response: { status: 409 } })
        await machine("")
        expect(at("pearl-edit-behind").text()).toContain("alice made version 2")
        expect(at("monaco").element.value).toBe("mine")
        await machine("desk")
        await machine("")
        expect(pearlsAPI.save).toHaveBeenCalledTimes(1)
      })

      it("waits no more when the user writes on, until they save again", async () => {
        await at("monaco").setValue("mine, longer")
        expect(at("pearl-edit-waits").exists()).toBe(false)
        await machine("")
        expect(pearlsAPI.save).not.toHaveBeenCalled()
        expect(at("monaco").element.value).toBe("mine, longer")
      })

      it("keeps a text the user went back to in the same way", async () => {
        await click("pearl-edit-cancel")
        pearlsAPI.list.mockResolvedValue(pearlsNow(v1, v2))
        chat.pearlRevisionByTab.alice = 9
        await machine("desk")
        await click("canvas-versions")
        await wrapper.findAll("[data-test='canvas-version']")[1].trigger("click")
        await flushPromises()
        await click("pearl-restore")
        expect(at("pearl-edit-waits").exists()).toBe(true)
        expect(at("monaco").element.value).toBe("text of v1")
      })
    })

    it("can be dropped, and is not offered where nothing can be saved", async () => {
      await open([doc(v1)], { state: "paused" })
      expect(at("canvas-edit").exists()).toBe(false)
      wrapper.unmount()
      await open([doc(v1, v2)])
      await click("canvas-edit")
      await at("monaco").setValue("  ")
      await click("pearl-edit-save")
      expect(pearlsAPI.save).not.toHaveBeenCalled()
      await click("pearl-edit-cancel")
      expect(at("pearl-doc").text()).toBe("text of v2")
      await click("canvas-versions")
      await wrapper.findAll("[data-test='canvas-version']")[1].trigger("click")
      await flushPromises()
      expect(at("canvas-edit").exists()).toBe(false)
    })
  })

  describe("a place the user points at", () => {
    const draft = (column) => column.attachments.value.map((one) => one.name)
    const said = (column) => JSON.parse(column.attachments.value[0].existingPart.file.content)
    async function pointAt(place) {
      await click("canvas-point")
      expect(at("pointing-bar").exists()).toBe(true)
      wrapper.findComponent(AppFrame).vm.$emit("pointed", place)
      await flushPromises()
    }

    it("goes into the draft to the creature that made the pearl", async () => {
      await open([page(version(1, { kind: "made" }), version(2))])
      const focus = vi.fn()
      ctx.column.actions.value = { focus }
      chat.activeTab = "ch:tasks"
      await pointAt({ element: "rect#us", text: "us-east-1", label: "us-east-1", evil: 1 })
      expect(chat.activeTab).toBe("alice")
      expect(draft(ctx.column)).toEqual(["Plan · us-east-1"])
      const place = { element: "rect#us", text: "us-east-1" }
      expect(said(ctx.column)).toMatchObject({ pearl_id: "w1", version: 2, kind: "page", place })
      expect(at("pointing-bar").exists()).toBe(false)
      expect(at("frame").attributes("data-pointing")).toBe("false")
      expect(focus).toHaveBeenCalled()
    })

    it("goes to the conversation beside the active one when that is with the maker", async () => {
      await open([page(version(1))])
      Object.assign(chat, { activeTab: "bob", secondTab: "alice" })
      await pointAt({ box: [0, 0, 0.5, 0.5], of: "page" })
      expect(chat.activeTab).toBe("bob")
      expect(draft(ctx.column)).toEqual([])
      expect(draft(ctx.secondColumn)).toEqual(["Plan · an area"])
    })

    it("names the version on view, and lines in its source", async () => {
      await open([page(version(1, { kind: "made" }), version(2))])
      canvas.select(canvas.active.value.key, "v1")
      await flushPromises()
      await click("canvas-source")
      await click("canvas-point")
      expect(at("pointing-bar").text()).toContain("Click a line")
      wrapper.findComponent(CodeFileView).vm.$emit("pick", { from: 1, to: 1 })
      await flushPromises()
      expect(draft(ctx.column)).toEqual(["Plan · line 1"])
      expect(said(ctx.column)).toMatchObject({
        version: 1,
        place: { lines: [1, 1], text: "<p>v1</p>" },
      })
    })

    it("is given up with Esc, by the button, or by looking at something else", async () => {
      await open([page(version(1, { kind: "made" }), version(2))])
      const running = vi.fn()
      window.addEventListener("keydown", running)
      await click("canvas-point")
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true }))
      await flushPromises()
      window.removeEventListener("keydown", running)
      expect(running).not.toHaveBeenCalled()
      expect(at("pointing-bar").exists()).toBe(false)
      await click("canvas-point")
      await click("pointing-cancel")
      expect(at("pointing-bar").exists()).toBe(false)
      await click("canvas-point")
      canvas.select(canvas.active.value.key, "v1")
      await flushPromises()
      expect(at("pointing-bar").exists()).toBe(false)
      expect(draft(ctx.column)).toEqual([])
    })

    it("takes a paragraph of a document", async () => {
      pearlsAPI.version.mockResolvedValue({
        title: "Plan",
        text: "# Head\n\nThree **teams** were late.",
      })
      await open([{ ...page(version(1)), kind: "doc" }])
      // The pointer listens on the window.
      document.body.appendChild(wrapper.element)
      await click("canvas-point")
      const strong = at("pearl-doc").find("strong").element
      for (const type of ["pointerdown", "pointerup", "click"])
        strong.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true }))
      await flushPromises()
      expect(said(ctx.column).place).toEqual({ element: "p", text: "Three teams were late." })
    })

    it("is not offered for a session that takes no messages", async () => {
      await open([page(version(1))], { state: "paused" })
      expect(at("canvas-point").exists()).toBe(false)
    })
  })

  it("compares the data when two versions share one page", async () => {
    pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({
      html: "<p>same</p>",
      data: { from: id },
    }))
    await open([page(version(1), version(2, { kind: "data" }))])
    canvas.select("pearl:alice:w1", "v1")
    await flushPromises()
    await click("pearl-compare")
    const shownData = wrapper
      .findAllComponents(AppFrame)
      .map((one) => one.props("widget").spec.data)
    expect(shownData).toEqual([{ from: "v1" }, { from: "v2" }])
    await click("canvas-source")
    expect(at("diff").text()).toContain('"from": "v1"')
    expect(at("diff").text()).toContain("|json")
  })

  it("restores an earlier version and shows it as the latest", async () => {
    await open([page(version(1), version(2))])
    canvas.select("pearl:alice:w1", "v1")
    await flushPromises()
    const restored = version(3, { kind: "restored", number: 1 }, { made_by: "user" })
    pearlsAPI.restore.mockResolvedValue({
      recorded: true,
      pearls: [page(version(1), version(2), restored)],
    })
    await click("pearl-restore")
    expect(pearlsAPI.restore).toHaveBeenCalledWith({ session: "g1", creature: "c1" }, "w1", "v1")
    expect(at("canvas-versions").text()).toBe("Version 3")
    expect(at("pearl-notice").exists()).toBe(false)
    await click("canvas-versions")
    expect(at("canvas-version").text()).toContain("Restored version 1")
    expect(at("canvas-version").text()).toContain("you")
  })

  it("offers no restore for a session that is not running", async () => {
    await open([page(version(1), version(2))], { state: "paused" })
    canvas.select("pearl:alice:w1", "v1")
    await flushPromises()
    expect(at("pearl-notice").exists()).toBe(true)
    expect(at("pearl-restore").exists()).toBe(false)
  })

  it("shows the source, and copies and saves the version on view", async () => {
    pearlsAPI.blob.mockResolvedValue({ text: async () => "<p>v2</p>" })
    await open([page(version(1), version(2))])
    await click("canvas-source")
    expect(at("code").text()).toBe("<p>v2</p>")
    await click("canvas-more")
    expect(at("canvas-reload").exists()).toBe(false)
    await click("canvas-copy")
    expect(copyText).toHaveBeenCalledWith("<p>v2</p>")
    await click("canvas-more")
    await click("canvas-download")
    expect(saveBlob).toHaveBeenCalledWith(expect.any(Blob), "Plan.html")
    expect(await saveBlob.mock.calls.at(-1)[0].text()).toContain("<p>v2</p>")
  })

  it("saves the version on view into the working folder, while the session runs", async () => {
    filesAPI.saveNew.mockResolvedValue({ path: "C:/work/Plan-2.html" })
    await open([page(version(1), version(2))])
    canvas.select("pearl:alice:w1", "v1")
    await flushPromises()
    await click("canvas-more")
    await click("canvas-saveToFolder")
    await flushPromises()
    const [scope, name, blob] = filesAPI.saveNew.mock.calls[0]
    expect([scope, name]).toEqual([{ session: "g1", creature: "c1" }, "Plan.html"])
    expect(await blob.text()).toContain("<p>v1</p>")
    expect(document.body.textContent).toContain("Saved as C:/work/Plan-2.html")
    wrapper.unmount()

    await open([page(version(1))], { state: "paused" })
    await click("canvas-more")
    expect(at("canvas-download").exists()).toBe(true)
    expect(at("canvas-saveToFolder").exists()).toBe(false)
  })

  it("deletes the pearl once it cannot be taken back any more, with all that was begun on it", async () => {
    const other = { ...page(version(1)), pearl_id: "w2", title: "Other" }
    await open([page(version(1), version(2)), other])
    canvas.select("pearl:alice:w1")
    canvas.pearls.setDraft("pearl:alice:w1", { basedOn: "v2", title: "Plan", content: "mine" })
    ctx.column.attachments.value = [{ pearlKey: "pearl:alice:w1" }, { pearlKey: "other" }]
    const remove = async () => {
      await click("canvas-more")
      await click("canvas-delete")
      await vi.dynamicImportSettled()
      await flushPromises()
      expect(at("canvas-title").text()).toBe("Other")
      return useNotificationsStore().toasts.at(-1)
    }
    const notice = await remove()
    expect(notice.title).toContain("Plan")
    expect(canvas.pearls.isDeleted("alice", "w1")).toBe(true)
    notice.actions[0].run()
    await flushPromises()
    expect(canvas.active.value.key).toBe("pearl:alice:w1")
    expect(canvas.pearls.drafts["pearl:alice:w1"].content).toBe("mine")
    await settleDeletions()
    expect(pearlsAPI.remove).not.toHaveBeenCalled()

    pearlsAPI.remove.mockRejectedValueOnce(new Error("disk full"))
    await remove()
    await settleDeletions()
    expect(useNotificationsStore().toasts.at(-1).body).toContain("disk full")
    expect(canvas.entries.value.map((entry) => entry.key)).toContain("pearl:alice:w1")
    canvas.select("pearl:alice:w1")
    await flushPromises()

    const deleted = { w1: ["pearls/pages/a.html"] }
    pearlsAPI.remove.mockResolvedValueOnce({ recorded: true, pearls: [other], deleted })
    await remove()
    await settleDeletions()
    await flushPromises()
    expect(pearlsAPI.remove).toHaveBeenLastCalledWith({ session: "g1", creature: "c1" }, "w1")
    expect(at("canvas-title").text()).toBe("Other")
    expect(canvas.pearls.drafts).toEqual({})
    expect(ctx.column.attachments.value).toEqual([{ pearlKey: "other" }])
    wrapper.unmount()

    await open([page(version(1))], { state: "paused" })
    await click("canvas-more")
    expect(at("canvas-delete").exists()).toBe(false)
  })

  it("searches the list once it is longer than a glance", async () => {
    const many = Array.from({ length: 11 }, (_, i) => ({
      ...page(version(1)),
      pearl_id: `w${i}`,
      title: `Plan ${i}`,
    }))
    await open(many.slice(1))
    await click("canvas-title")
    expect(at("canvas-find").exists()).toBe(false)
    wrapper.unmount()
    await open(many)
    await click("canvas-title")
    await at("canvas-find").setValue("1 PLAN")
    expect(wrapper.findAll("[data-test='canvas-entry'] b").map((b) => b.text())).toEqual([
      "Plan 1",
      "Plan 10",
    ])
    await at("canvas-find").setValue("nowhere")
    expect(at("canvas-no-match").exists()).toBe(true)
  })

  it("keeps what is open when a newer pearl arrives, and closes a menu with Esc", async () => {
    await open([page(version(1))])
    const newer = { ...page(version(1, { kind: "made" }, { made_at: 900 })), pearl_id: "w2" }
    canvas.pearls.lists = {
      alice: {
        session: "g1",
        creature: "c1",
        recorded: true,
        pearls: [page(version(1)), { ...newer, title: "Second" }],
      },
    }
    await flushPromises()
    expect(canvas.entries.value[0].name).toBe("Second")
    expect(at("canvas-title").text()).toContain("Plan")
    await click("canvas-title")
    expect(wrapper.findAll("[data-test='canvas-entry']")).toHaveLength(2)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    await flushPromises()
    expect(at("canvas-menu").exists()).toBe(false)
  })

  it("says why a version could not be loaded", async () => {
    pearlsAPI.version.mockRejectedValue(new Error("worker is away"))
    await open([page(version(1))])
    expect(at("pearl-error").text()).toContain("worker is away")
  })

  it("loads a version once its machine is back, whatever else arrives meanwhile", async () => {
    pearlsAPI.version.mockRejectedValue(new Error("no answer"))
    await open([page(version(1))], {}, "desk")
    expect(at("pearl-error").text()).toContain("desk")

    let arrive
    const slow = new Promise((resolve) => (arrive = resolve))
    pearlsAPI.version.mockReturnValueOnce(slow).mockReturnValue(new Promise(() => {}))
    chat.away = ""
    await flushPromises()
    expect(at("pearl-error").exists()).toBe(false)
    await canvas.pearls.load("alice", { session: "g1", creature: "c1" })
    await flushPromises()
    arrive({ title: "Plan", html: "<p>here</p>", data: null, allowed_hosts: [], state: {} })
    await flushPromises()
    expect(at("frame").text()).toBe("<p>here</p>")
  })
})
