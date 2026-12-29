import { readFileSync } from "node:fs"
import { resolve } from "node:path"

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

import InlineUiBlock from "@/features/chat/widgets/ktui/InlineUiBlock.vue"
import { isFilePath } from "@/features/files/uiFiles"
import UiTree from "@/features/chat/widgets/ktui/elements/UiTree.vue"
import ToolCallBatch from "@/features/chat/tools/ToolCallBatch.vue"
import PearlPicture from "@/features/canvas/cards/PearlPicture.vue"
import { useClusterStore } from "@/state/machines/cluster"
import VideoFilePreview from "@/features/chat/message/given/VideoFilePreview.vue"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { MediaImage } from "@/features/markdown/media/MediaPreview"
import api from "@/platform/api/api"
import { useShellKind } from "@/platform/device/useShellKind"

import { closeImageLightbox } from "@/platform/links/imageLightbox"
import { provideFileMedia } from "./workspaceMedia"

const SOURCES = JSON.parse(
  readFileSync(resolve(__dirname, "../../../../../tests/fixtures/kt_ui_sources.json"), "utf8"),
)
const SCOPE = { session: "g1", creature: "alice" }

let files
let calls
let made
let revoked
let wrapper
const from = ref("")

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  files = {}
  calls = []
  made = []
  revoked = []
  from.value = ""
  vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
    made.push(`blob:${blob.type}:${made.length}`)
    return made.at(-1)
  })
  vi.spyOn(URL, "revokeObjectURL").mockImplementation((url) => revoked.push(url))
  vi.spyOn(api, "get").mockImplementation(async (route, { params, signal }) => {
    calls.push({ route, ...params, signal })
    const hit = files[params?.path ?? route]
    if (typeof hit === "function") return hit()
    if (hit === undefined || hit?.code) {
      const data = hit || { code: "missing", detail: `no ${params?.path}` }
      const body = route.endsWith("raw") ? new Blob([JSON.stringify(data)]) : data
      throw Object.assign(new Error("status"), { response: { data: body } })
    }
    return { data: route.endsWith("raw") ? hit : { path: `/w/${params.path}`, content: hit } }
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.restoreAllMocks()
})

const png = () => new Blob(["x"], { type: "image/png" })

async function show(component, props) {
  const shown = ref(props)
  const Host = defineComponent({
    setup() {
      provideFileMedia(
        () => SCOPE,
        () => from.value,
      )
      return () => h(component, shown.value)
    },
  })
  wrapper = mount(Host)
  await flushPromises()
  return shown
}

function tree(root, extra = {}) {
  const host = { send: vi.fn(), say: vi.fn(), setState: vi.fn(), close: vi.fn() }
  const spec = { version: 1, state: extra.state || {}, computed: extra.computed || {}, root }
  const widget = { id: "w", spec, state: {}, closed: false, streaming: !!extra.streaming }
  return { widget, host }
}

describe("files in kt.ui blocks", () => {
  it("takes the same sources as the server's validator", () => {
    expect(SOURCES.files.filter((src) => !isFilePath(src))).toEqual([])
    expect(SOURCES.refused.filter((src) => isFilePath(src))).toEqual([])
  })

  it("loads a picture as the creature's file and frees it on unmount", async () => {
    files["out/my plot.png"] = png()
    await show(UiTree, tree({ type: "image", src: "out/my plot.png", alt: "Plot", width: 300 }))
    const img = wrapper.find("img")
    expect(img.attributes("src")).toBe("blob:image/png:0")
    expect(img.attributes("alt")).toBe("Plot")
    expect(img.element.style.maxWidth).toBe("300px")
    expect(calls).toMatchObject([{ route: "/files/raw", path: "out/my plot.png", ...SCOPE }])
    wrapper.unmount()
    wrapper = null
    expect(revoked).toEqual(["blob:image/png:0"])
  })

  it("reads a picture named by file:// on the machine of the conversation", async () => {
    files["C:/pics/a b.png"] = png()
    files["C:/pics/far.png"] = { code: "away", detail: "w1 is not connected" }
    const near = { src: "file:///C:/pics/a%20b.png", alt: "" }
    const shown = await show(MediaImage, near)
    expect(wrapper.find("img").attributes("src")).toBe("blob:image/png:0")
    const seen = { conversation: "g1", speaker: "alice" }
    expect(calls).toMatchObject([{ route: "/files/raw", path: "C:/pics/a b.png", ...seen }])
    shown.value = { ...near, src: "file:///C:/pics/far.png" }
    await flushPromises()
    expect(wrapper.find("img").exists()).toBe(false)
    expect(wrapper.text()).toContain("not connected right now")
  })

  it("names the conversation in the media URLs of tool results", async () => {
    const parts = [
      { type: "image_url", image_url: { url: "file:///tmp/a.png" } },
      { type: "image_url", image_url: { url: "/api/sessions/s/artifacts/b.png" } },
      { type: "file", file: { mime: "video/mp4", path: "file:///tmp/c.mp4" } },
    ]
    const tc = { id: "t", name: "read", kind: "tool", status: "done", args: {}, resultParts: parts }
    await show(ToolCallBatch, { tools: [tc] })
    const scoped = (path) => `/api/files/raw?path=${path}&conversation=g1&speaker=alice`
    expect(wrapper.findAll("img").map((img) => img.attributes("src"))).toEqual([
      scoped("%2Ftmp%2Fa.png"),
      "/api/sessions/s/artifacts/b.png",
    ])
    expect(wrapper.find("video").attributes("src")).toBe(scoped("%2Ftmp%2Fc.mp4"))
  })

  it("asks for nothing when the source is no file, and says so", async () => {
    for (const src of SOURCES.refused) {
      await show(UiTree, tree({ type: "image", src, alt: "Pic" }))
      expect(wrapper.find("img").exists(), src).toBe(false)
      expect(wrapper.find('[role="alert"]').text()).toContain("Pic: Only an image inside")
      wrapper.unmount()
      await show(UiTree, tree({ type: "table", src }))
      expect(wrapper.find('[role="alert"]').text()).toContain("Only a data file inside")
      wrapper.unmount()
    }
    // The same through a value the block computes.
    const state = { u: "https://tracker.example/x.png" }
    await show(UiTree, tree({ type: "image", src: "{{ u }}" }, { state }))
    expect(wrapper.find("img").exists()).toBe(false)
    expect(calls).toEqual([])
  })

  it("never draws a file that is not an image, and keeps SVG out of the app's origin", async () => {
    files["page.png"] = new Blob(["<script>"], { type: "text/html" })
    files["draw.svg"] = new Blob(["<svg><script>1</script></svg>"], { type: "image/svg+xml" })
    await show(UiTree, tree({ type: "gallery", items: ["page.png", "draw.svg"] }))
    await vi.waitFor(() => expect(wrapper.findAll("img")).toHaveLength(1))
    expect(wrapper.find("img").attributes("src")).toBe(
      `data:image/svg+xml;base64,${btoa("<svg><script>1</script></svg>")}`,
    )
    expect(wrapper.text()).toContain("not an image")
    expect(made).toEqual([])
  })

  it("shows why each file cannot be read beside the ones that can", async () => {
    await show(
      UiTree,
      tree({ type: "image", src: "/api/sessions/20260101_ab12/artifacts/a/b.png" }),
    )
    await vi.waitFor(() => expect(wrapper.find('[role="alert"]').exists()).toBe(true))
    expect(wrapper.find("code").text()).toBe("a/b.png")
    wrapper.unmount()
    files["ok.png"] = png()
    files["../secret.png"] = { code: "outside", detail: "x" }
    files["far.png"] = { code: "remote", detail: "x" }
    const items = ["ok.png", { src: "../secret.png", caption: "S" }, "gone.png", "far.png"]
    await show(UiTree, tree({ type: "gallery", items }))
    await vi.waitFor(() => expect(wrapper.findAll('[role="alert"]')).toHaveLength(3))
    const notes = wrapper.findAll('[role="alert"]').map((n) => n.text())
    expect(notes[0]).toContain("outside the creature's working directory")
    expect(notes[0]).toContain("../secret.png")
    expect(notes[1]).toContain("does not exist")
    expect(notes[2]).toContain("too old to show its files")
    await wrapper.find(".ktui-gallery-open").trigger("click")
    const large = document.querySelector("[data-kt-image-lightbox] img")
    expect(large.getAttribute("src")).toBe(made[0])
    closeImageLightbox()
  })

  it("draws a table from a file: formats, sort, filter and a row limit", async () => {
    const rows = Array.from({ length: 600 }, (_, i) => `item ${i},${600 - i}`)
    files["data/r.csv"] = `name,price\n${rows.join("\n")}\n`
    await show(
      UiTree,
      tree(
        {
          type: "table",
          src: "data/{{ region }}.csv",
          columns: [{ key: "price", label: "Cost {{ region }}", format: "currency" }, "name"],
          sortable: true,
          filter: true,
        },
        { state: { region: "r" } },
      ),
    )
    expect(wrapper.findAll("th").map((th) => th.text())).toEqual(["Cost r", "name"])
    expect(wrapper.findAll("tbody tr")).toHaveLength(500)
    expect(wrapper.find('[data-test="ktui-table-more"]').text()).toContain("500 of 600")
    await wrapper.find('[data-test="ktui-sort"]').trigger("click")
    expect(wrapper.find("tbody td").text()).toMatch(/^(?:US)?\$1\.00$/)
    await wrapper.find('[data-test="ktui-table-filter"]').setValue("item 599")
    expect(wrapper.findAll("tbody tr")).toHaveLength(1)
    expect(wrapper.find('[data-test="ktui-table-more"]').exists()).toBe(false)
    wrapper.unmount()
    await show(UiTree, tree({ type: "table", src: "data/r.csv" }))
    const heads = wrapper.findAll("th").map((th) => [th.text(), th.element.style.textAlign])
    expect(heads).toEqual([
      ["name", "left"],
      ["price", "right"],
    ])
  })

  it("draws a chart from a file and names a missing column", async () => {
    files["r.json"] = JSON.stringify([
      { m: "Jan", a: 1, b: 2 },
      { m: "Feb", a: 3, b: 4 },
    ])
    await show(UiTree, tree({ type: "chart", kind: "bar", src: "r.json" }))
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(wrapper.findAll("path.ktui-chart-mark")).toHaveLength(4)
    expect(wrapper.findAll('[data-test="ktui-chart-place"]').map((p) => p.text())).toEqual([
      "Jan",
      "Feb",
    ])
    wrapper.unmount()
    await show(UiTree, tree({ type: "chart", kind: "radar", src: "r.json", y: ["b"] }))
    expect(wrapper.find('[data-test="ktui-radar"]').exists()).toBe(true)
    wrapper.unmount()
    await show(UiTree, tree({ type: "chart", kind: "bar", src: "r.json", y: ["c"] }))
    expect(wrapper.find('[role="alert"]').text()).toContain("no column “c”. It has: m, a, b")
    wrapper.unmount()
    files["r.json"] = "{oops"
    await show(UiTree, tree({ type: "chart", kind: "bar", src: "r.json" }))
    expect(wrapper.find('[role="alert"]').text()).toContain("no table that can be read")
  })

  it("keeps file text out of expressions, state and every message", async () => {
    files["r.csv"] = "name,{{ secret }}\n{{ secret }},SENTINEL\n"
    const block = tree(
      {
        type: "form",
        send: "note",
        data: { all: "{{ secret }}" },
        children: [
          { type: "table", src: "r.csv", sortable: true, filter: true },
          { type: "text_input", bind: "secret" },
        ],
      },
      { state: { secret: "S" } },
    )
    await show(UiTree, block)
    expect(wrapper.findAll("tbody td").map((td) => td.text())).toEqual(["{{ secret }}", "SENTINEL"])
    expect(wrapper.findAll("th")[1].text()).toContain("{{ secret }}")
    await wrapper.find('[data-test="ktui-sort"]').trigger("click")
    await wrapper.find("form").trigger("submit")
    expect(block.host.send).toHaveBeenCalledWith("note", { secret: "S", all: "S" })
    expect(JSON.stringify(block.host.setState.mock.calls)).not.toContain("SENTINEL")
  })

  it("reads a file once its block has finished streaming, and again when the path changes", async () => {
    files["a.png"] = png()
    files["b.png"] = png()
    const props = (source, closed) => ({ source, closed, streaming: !closed })
    const shown = await show(InlineUiBlock, props('<ui><image src="a.png"/><image src="b.p', false))
    shown.value = props('<ui><image src="a.png"/>', false)
    await flushPromises()
    expect(calls).toEqual([])
    shown.value = props('<ui><image src="a.png"/></ui>', true)
    await flushPromises()
    expect(calls.map((c) => c.path)).toEqual(["a.png"])
    shown.value = props('<ui><image src="b.png"/></ui>', true)
    await flushPromises()
    expect(calls.map((c) => c.path)).toEqual(["a.png", "b.png"])
    expect(revoked).toEqual([made[0]])
  })

  it("drops a picture that arrives after the block is gone", async () => {
    let arrive
    files["slow.png"] = () => new Promise((done) => (arrive = () => done({ data: png() })))
    await show(UiTree, tree({ type: "image", src: "slow.png" }))
    expect(wrapper.find('[role="status"]').text()).toContain("Loading")
    wrapper.unmount()
    wrapper = null
    expect(calls[0].signal.aborted).toBe(true)
    arrive()
    await flushPromises()
    expect(revoked).toEqual(made)
    expect(made).toHaveLength(1)
  })
})

describe("media whose machine is away", () => {
  const FILE = "/api/sessions/s1/artifacts/a/b.png"
  const call = {
    id: "t",
    name: "image_gen",
    kind: "tool",
    status: "done",
    args: {},
    resultParts: [{ type: "image_url", image_url: { url: FILE } }],
  }
  const version = { version_id: "v1", ids: ["v1"], number: 1, artifact: "a/b.png" }
  const pearl = {
    pearl_id: "p",
    title: "Cat",
    versions: [version],
    latest: version,
    scope: { session: "s1", creature: "c1" },
  }
  const shows = [
    ["a picture of a message", MediaImage, { src: FILE }, "img"],
    ["a picture of a tool", ToolCallBatch, { tools: [call] }, "img"],
    ["a picture in the text", MarkdownRenderer, { content: `![x](${FILE})` }, "img"],
    ["a video", VideoFilePreview, { file: { path: FILE, mime: "video/mp4" } }, "video"],
    ["the card of a pearl", PearlPicture, { pearl }, "img"],
  ]

  async function lost(component, props, tag) {
    const cluster = useClusterStore()
    cluster.connected = ["w2"]
    await show(component, props)
    await vi.waitFor(() => expect(wrapper.find(tag).attributes("src")).toBe(FILE))
    await wrapper.find(tag).trigger("error")
    await flushPromises()
    return cluster
  }

  it.each(shows)("%s says so, and is there with the machine", async (_, component, props, tag) => {
    files["/sessions/s1/artifacts/a/b.png"] = { code: "away", detail: "on w1" }
    const cluster = await lost(component, props, tag)
    expect(wrapper.find(tag).exists()).toBe(false)
    expect(wrapper.text()).toContain("not connected right now")
    cluster.connected = ["w2"]
    await flushPromises()
    expect(wrapper.find(tag).exists()).toBe(false)
    cluster.connected = ["w2", "w1"]
    await vi.waitFor(() => expect(wrapper.find(tag).attributes("src")).toBe(FILE))
    expect(wrapper.text()).not.toContain("not connected right now")
  })
})

describe("a picture that the screen does not draw", () => {
  const FILE = "/api/sessions/s1/artifacts/given_images/a/photo.jpg"
  const img = () => wrapper.find("img")

  it("comes whole where the small one fails, then says so and gives its file", async () => {
    useShellKind().setOverride("compact")
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      calls.push({ saved: this.getAttribute("href"), as: this.download })
    })
    files["/sessions/s1/artifacts/given_images/a/photo.jpg"] = png()
    await show(MediaImage, { src: FILE, name: "photo.jpg" })
    expect(img().attributes("src")).toBe(`${FILE}?small=true`)
    await img().trigger("error")
    expect(img().attributes("src")).toBe(FILE)
    await img().trigger("error")
    await flushPromises()
    expect(img().exists()).toBe(false)
    expect(wrapper.find("[role=status]").text()).toContain("photo.jpg")
    const [again, save] = wrapper.findAll("button")
    await save.trigger("click")
    expect(calls.at(-1)).toEqual({ saved: FILE, as: "photo.jpg" })
    await again.trigger("click")
    expect(img().attributes("src")).toBe(`${FILE}?small=true`)
    useShellKind().setOverride("auto")
  })
})

describe("files in Markdown images", () => {
  it("loads workspace paths, beside the named file first, and leaves other sources alone", async () => {
    from.value = "docs/guide.md"
    files["docs/img/my a.png"] = png()
    files["b.png"] = png()
    const art = "/api/sessions/s1/artifacts/c.png"
    await show(MarkdownRenderer, {
      content: `![a](img/my%20a.png) ![b](b.png) ![c](${art}) ![d](https://x.org/d.png)`,
    })
    await vi.waitFor(() => expect(wrapper.findAll("img[src^='blob:']")).toHaveLength(2))
    expect(calls.map((c) => c.path).sort()).toEqual(["b.png", "docs/b.png", "docs/img/my a.png"])
    const rest = wrapper
      .findAll("img")
      .map((i) => i.attributes("src"))
      .slice(2)
    expect(rest).toEqual([art, "https://x.org/d.png"])
    wrapper.unmount()
    wrapper = null
    expect(revoked.sort()).toEqual([...made].sort())
  })

  it("says why a picture is not shown", async () => {
    files["../x.png"] = { code: "outside", detail: "token=abc" }
    await show(MarkdownRenderer, { content: "![x](../x.png)" })
    await vi.waitFor(() => expect(wrapper.find(".kt-media-status").exists()).toBe(true))
    expect(wrapper.find(".kt-media-status").text()).toContain("outside the creature's working")
    expect(wrapper.html()).not.toContain("token=abc")
  })
})
