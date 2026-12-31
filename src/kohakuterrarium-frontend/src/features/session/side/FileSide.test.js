import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, reactive, ref } from "vue"

import { fileScope } from "@/features/session/model/canvas/conversationFiles"
import { besideFile, fileKind } from "@/features/files/fileKind"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useEditorStore } from "@/features/editor/editor"
import api from "@/platform/api/api"

import FileSide from "./FileSide.vue"

const SCOPE = { session: "g1", creature: "alice" }
const files = {}
const fail = (code, detail = code) =>
  Object.assign(new Error(code), { response: { data: { code, detail } } })

let session
let wrapper
let revoked
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  for (const key of Object.keys(files)) delete files[key]
  revoked = []
  let n = 0
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: (blob) => `blob:${blob.type}:${++n}`,
      revokeObjectURL: (u) => revoked.push(u),
    }),
  )
  vi.spyOn(api, "get").mockImplementation(async (route, { params }) => {
    const hit = files[params.path]
    if (!hit) {
      const error = fail("missing")
      if (route.endsWith("raw"))
        error.response.data = new Blob([JSON.stringify(error.response.data)])
      throw error
    }
    if (hit instanceof Error) throw hit
    return {
      data: route.endsWith("raw")
        ? new Blob(["x"], { type: hit })
        : { path: `/w/${params.path}`, content: hit, language: "python", modified: "1" },
    }
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

async function open(payload, instance = {}) {
  const Host = defineComponent({
    setup() {
      session = provideSessionV2(
        createSessionV2({
          instance: ref({
            id: "g1",
            creatures: [{ name: "alice", creature_id: "a1" }, { name: "bob" }],
            channels: [],
            ...instance,
          }),
          instanceId: ref("g1"),
          chat: reactive({ activeTab: "alice", _rootSourceName: "alice" }),
        }),
      )
      session.openSide("file", { scope: SCOPE, line: null, endLine: null, ...payload })
      return () => h(FileSide, { payload: session.side.value.payload })
    },
  })
  wrapper = mount(Host, {
    attachTo: document.body,
    global: {
      stubs: {
        AppFrame: {
          props: ["html", "arriving"],
          emits: ["shown"],
          template:
            "<div data-test='frame' @click=\"$emit('shown')\">{{ html ?? arriving.text() }}</div>",
        },
      },
    },
  })
  await flushPromises()
}

describe("FileSide", () => {
  it("copies the path on a plain-HTTP address, where the page has no clipboard API", async () => {
    files["src/a.py"] = "a = 1\n"
    vi.stubGlobal("navigator", { ...globalThis.navigator, clipboard: undefined })
    let copied = ""
    document.execCommand = vi.fn(() => {
      copied = document.activeElement.value
      return true
    })
    await open({ path: "src/a.py" })
    await wrapper.get("[data-test=file-copy]").trigger("click")
    await flushPromises()
    delete document.execCommand
    expect(copied).toBe("/w/src/a.py")
    expect(wrapper.find("[data-test=file-copy] .i-carbon-checkmark").exists()).toBe(true)
  })

  it("reads as the creature and marks the line range", async () => {
    files["src/a.py"] = "a = 1\nb = '<b>'\nc = 3\n"
    await open({ path: "src/a.py", line: 2, endLine: 9 })
    expect(api.get).toHaveBeenCalledWith(
      "/files/read",
      expect.objectContaining({ params: { path: "src/a.py", ...SCOPE } }),
    )
    expect(wrapper.get("[data-test=file-code] code").text()).toContain("b = '<b>'")
    expect(wrapper.find("[data-test=file-code] b").exists()).toBe(false)
    expect(wrapper.get(".kt-file-code__gutter").text()).toBe("1\n2\n3")
    expect(wrapper.get("[data-test=file-code-range]").attributes("style")).toContain(
      "calc(2 * var(--row))",
    )
  })

  it("shows what an undo beside it put back", async () => {
    files["src/a.py"] = "new\n"
    await open({ path: "src/a.py" })
    files["src/a.py"] = "old\n"
    session.undo.times.value += 1
    await flushPromises()
    expect(wrapper.get("[data-test=file-code] code").text()).toContain("old")
  })

  it("asks about selected text by its lines, and finds the lines of a reference again", async () => {
    files["src/a.py"] = "one\ntwo\nthree\nfour\n"
    const place = { lines: [1, 1], text: "three" }
    await open({ path: "src/a.py", line: 1, endLine: 1, place })
    expect(wrapper.get("[data-test=file-line]").text()).toBe("3")
    const text = wrapper.get("[data-test=file-code] code").element.firstChild
    document.getSelection().setBaseAndExtent(text, 5, text, 13)
    document.dispatchEvent(new Event("selectionchange"))
    const askButton = () => wrapper.find("[data-test=ask-about]")
    await vi.waitFor(() => expect(askButton().exists()).toBe(true))
    expect(session.viewing.said("alice")).toMatchObject({ lines: [2, 3], text: "two\nthree" })
    await askButton().trigger("click")
    const [asked] = session.column.attachments.value
    expect(asked.name).toBe("a.py:2-3")
    // Typing the question takes the selection away, not the lines; a press in the text does.
    const select = async (node, at) => {
      document.getSelection().collapse(node, at)
      document.dispatchEvent(new Event("selectionchange"))
      await new Promise((done) => setTimeout(done, 200))
    }
    await select(document.body, 0)
    expect(session.viewing.said("alice").lines).toEqual([2, 3])
    await select(text, 1)
    expect(session.viewing.said("alice").lines).toBeUndefined()
    expect(askButton().exists()).toBe(false)

    session.openSide("file", { path: "src/a.py", scope: SCOPE, line: 1, place: { text: "gone" } })
    await flushPromises()
    expect(wrapper.get("[data-test=old-lines] pre").text()).toBe("gone")
  })

  it("shows Markdown rendered, and its source when a line is asked for", async () => {
    files["docs/a.md"] = "# Title\n\n[b](b.md) and [top](README.md)"
    files["README.md"] = "root"
    await open({ path: "docs/a.md" })
    expect(wrapper.get("[data-test=file-markdown] h1").text()).toBe("Title")
    await wrapper.findAll(".kt-file-link")[1].trigger("click")
    await flushPromises()
    const asked = api.get.mock.calls.map(([, o]) => o.params.path)
    expect(asked).toEqual(["docs/a.md", "docs/README.md", "README.md"])
    expect(wrapper.text()).toContain("root")
    await wrapper.get("[data-test=file-back]").trigger("click")
    await flushPromises()
    expect(wrapper.get("h1").text()).toBe("Title")
    session.openSide("file", { path: "docs/a.md", scope: SCOPE, line: 3 })
    await flushPromises()
    expect(wrapper.find("[data-test=file-code]").exists()).toBe(true)
  })

  it("runs an HTML page only in the sandboxed frame, with its source one click away", async () => {
    files["p.html"] = "<script>1</script>"
    await open({ path: "p.html" })
    expect(wrapper.find("iframe").exists()).toBe(false)
    expect(wrapper.get("[data-test=frame]").text()).toBe("<script>1</script>")
    await wrapper.get("[data-test=file-source]").trigger("click")
    expect(wrapper.find("[data-test=frame]").exists()).toBe(false)
    expect(wrapper.get("[data-test=file-code]").text()).toContain("<script>1</script>")
    expect(api.get).toHaveBeenCalledTimes(1)
  })

  it("reads a large page once, to its end whatever ends meanwhile, and again when it changed", async () => {
    const MB = 1024 ** 2
    const asked = []
    let etag = '"1"'
    let part
    let end
    api.get.mockImplementation((route, { headers = {}, signal, onPart }) => {
      if (route.endsWith("read")) return Promise.reject(fail("too_large"))
      asked.push(headers.Range ? "one byte" : "all")
      if (headers.Range) return Promise.resolve({ headers: { etag } })
      return new Promise((done, stop) => {
        signal.addEventListener("abort", () => stop(new Error("aborted")))
        const its = { etag }
        part = (text, loaded) =>
          onPart({ part: new TextEncoder().encode(text), loaded, size: 3 * MB, headers: its })
        end = () => done({ headers: its })
      })
    })
    const settles = async () => {
      session.undo.times.value += 1
      await flushPromises()
    }
    const waits = () => wrapper.find("[data-test=file-loading]")
    const frame = () => wrapper.get("[data-test=frame]")

    await open({ path: "big.html" })
    expect(waits().text()).toBe("Loading the file…")
    part("<h1>Top</h1>", MB)
    await flushPromises()
    expect(waits().text()).toBe("Loading the file… 1.0 MB / 3.0 MB")
    await frame().trigger("click")
    expect(waits().exists()).toBe(false)
    const first = frame().element
    await settles()
    session.openSide("file", { path: "big.html", scope: SCOPE, line: null, endLine: null })
    await settles()
    expect(asked).toEqual(["all"])

    part("<p>End</p>", 3 * MB)
    end()
    await flushPromises()
    await settles()
    expect(asked).toEqual(["all", "one byte", "one byte"])
    expect(frame().element).toBe(first)

    etag = '"2"'
    await settles()
    part("<h1>New</h1>", MB)
    await flushPromises()
    expect(frame().element).toBe(first)
    end()
    await flushPromises()
    expect(frame().text()).toBe("<h1>New</h1>")
    expect(asked.slice(3)).toEqual(["one byte", "all"])
  })

  it("shows images and PDFs from typed blobs and releases them", async () => {
    files["x.png"] = "image/png"
    files["x.pdf"] = "text/html"
    await open({ path: "x.png" })
    const first = wrapper.get("[data-test=file-image]").attributes("src")
    expect(first).toMatch(/^blob:image\/png/)
    session.openSide("file", { path: "x.pdf", scope: SCOPE })
    await flushPromises()
    expect(revoked).toContain(first)
    expect(wrapper.get("[data-test=file-pdf]").attributes("src")).toMatch(/^blob:application\/pdf/)
    wrapper.unmount()
    expect(revoked).toHaveLength(2)
    wrapper = null
  })

  it.each([
    ["outside", "outside the creature's working directory"],
    ["remote", "too old"],
    ["not_running", "Start this session"],
    ["too_large", "too large"],
    ["binary", "not a text file"],
  ])("explains %s", async (code, words) => {
    files["../k.txt"] = fail(code)
    await open({ path: "../k.txt" })
    expect(wrapper.get("[data-test=file-error]").text()).toContain(words)
  })

  it.each([
    ["src/a.py", false],
    ["/w/src/a.py", false],
    ["../k.txt", true],
    ["/etc/hosts.txt", true],
    ["~/k.txt", true],
  ])("tells of %s whether it lies outside the working folder", async (path, elsewhere) => {
    files[path] = "x"
    await open({ path }, { pwd: "/w" })
    expect(wrapper.get("[data-test=file-code]").text()).toContain("x")
    expect(wrapper.find("[data-test=file-elsewhere]").exists()).toBe(elsewhere)
  })

  it("downloads a file that is too large to show", async () => {
    files["big.log"] = fail("too_large")
    await open({ path: "big.log" })
    files["big.log"] = "text/plain"
    const names = []
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      names.push(this.download)
    })
    await wrapper.get("[data-test=file-download]").trigger("click")
    await flushPromises()
    expect(api.get.mock.lastCall[1].params).toMatchObject({ path: "big.log", download: true })
    expect(names).toEqual(["big.log"])
  })

  it("opens a file in the workspace only from the workspace's machine", async () => {
    const openFile = vi.spyOn(useEditorStore(), "openFile").mockResolvedValue()
    files["a.py"] = "a"
    const on = (home_node, alice) => ({
      home_node,
      creatures: [{ name: "alice", home_node: alice }],
    })
    await open({ path: "a.py" }, on("_host", "gpu-box"))
    expect(wrapper.find("[data-test=file-workspace]").exists()).toBe(false)
    wrapper.unmount()
    await open({ path: "a.py" }, on("gpu-box", "gpu-box"))
    await wrapper.get("[data-test=file-workspace]").trigger("click")
    expect(openFile).toHaveBeenCalledWith("/w/a.py", "gpu-box")
  })

  it("shows an SVG outside the app's origin, and an artifact by its name", async () => {
    const art = "/api/sessions/20260101_ab12/artifacts/shots/x.svg"
    files[art] = "image/svg+xml"
    await open({ path: art })
    await vi.waitFor(() => expect(wrapper.find("[data-test=file-image]").exists()).toBe(true))
    expect(wrapper.get("[data-test=file-image]").attributes("src")).toBe(
      `data:image/svg+xml;base64,${btoa("x")}`,
    )
    expect(wrapper.get("bdi").text()).toBe("shots/x.svg")
    expect(wrapper.html()).not.toContain("20260101_ab12")
  })

  it("shows the pictures of a Markdown file from beside it", async () => {
    files["docs/a.md"] = "![p](img/p.png)"
    files["docs/img/p.png"] = "image/png"
    await open({ path: "docs/a.md" })
    await vi.waitFor(() =>
      expect(wrapper.get("[data-test=file-markdown] img").attributes("src")).toBe(
        "blob:image/png:1",
      ),
    )
  })

  it("explains a missing image, whose error body is a blob", async () => {
    await open({ path: "none.png" })
    expect(wrapper.get("[data-test=file-error]").text()).toContain("does not exist")
    files["none.png"] = "image/png"
    await wrapper.get("[data-test=file-reload]").trigger("click")
    await flushPromises()
    expect(wrapper.find("[data-test=file-image]").exists()).toBe(true)
  })

  it("keeps the newest file when an older read answers last", async () => {
    let answer
    files["b.py"] = "new"
    await open({ path: "none.py" })
    api.get.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    session.openSide("file", { path: "slow.py", scope: SCOPE })
    await nextTick()
    session.openSide("file", { path: "b.py", scope: SCOPE })
    await flushPromises()
    answer({ data: { path: "/w/slow.py", content: "old", language: "python" } })
    await flushPromises()
    expect(wrapper.get("code").text()).toBe("new")
  })
})

describe("file helpers", () => {
  it("names the creature a text belongs to", () => {
    const ctx = createSessionV2({
      instance: ref({ id: "g1", graph_id: "g9", creatures: [{ name: "alice" }, { name: "bob" }] }),
      instanceId: ref("g1"),
      chat: reactive({ _rootSourceName: "alice" }),
    })
    expect(fileScope(ctx, "root")).toEqual({ session: "g9", creature: "alice" })
    expect(fileScope(ctx, "bob").creature).toBe("bob")
    expect(fileScope(ctx, "ch:tasks").creature).toBe("alice")
    expect(fileScope(ctx, "human").creature).toBe("alice")
  })

  it("sorts files into views and joins names to their folder", () => {
    expect(["a.PNG", "a.pdf", "a.md", "a.htm", "a.zip", "a.weird"].map(fileKind)).toEqual([
      "image",
      "pdf",
      "markdown",
      "html",
      "binary",
      "text",
    ])
    expect(besideFile("docs/a.md", "b.md")).toBe("docs/b.md")
    expect(besideFile("docs/a.md", "C:\\x.md")).toBe("C:\\x.md")
    expect(besideFile("", "b.md")).toBe("b.md")
    expect(besideFile("docs/a.md", "../src/b.py")).toBe("src/b.py")
    expect(besideFile("docs/x/a.md", "./../../b.py")).toBe("b.py")
    expect(besideFile("C:\\p\\docs\\a.md", "..\\b.py")).toBe("C:\\p\\b.py")
    expect(besideFile("docs/a.md", "../../b.py")).toBe("../b.py")
    expect(besideFile("~/a.md", "../b.py")).toBe("~/../b.py")
  })
})
