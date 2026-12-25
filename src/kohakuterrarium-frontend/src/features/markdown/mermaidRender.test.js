import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mermaid = vi.hoisted(() => ({
  initialize: vi.fn(),
  render: vi.fn(async (id, source) => {
    if (source.includes("broken")) {
      const leftover = document.createElement("div")
      leftover.id = `d${id}`
      document.body.appendChild(leftover)
      throw new Error("Parse error on line 1")
    }
    return {
      svg: `<svg data-test="diagram"><style>#${id}{fill:red}</style><title>${id}</title></svg>`,
    }
  }),
}))
vi.mock("mermaid", () => ({ default: mermaid }))

import MarkdownRenderer from "./MarkdownRenderer.vue"
import { cachedMermaid, pageTheme, renderMermaid } from "./code/mermaidRender.js"
import { mermaidTheme } from "./code/mermaidTheme.js"

beforeEach(() => {
  mermaid.initialize.mockClear()
  mermaid.render.mockClear()
  document.documentElement.classList.remove("dark")
})

describe("mermaid rendering", () => {
  it("renders strict, in the page theme, and caches by theme and source", async () => {
    await renderMermaid("graph LR; A1 --> B1", document)
    expect(mermaid.initialize).toHaveBeenCalledWith({
      startOnLoad: false,
      securityLevel: "strict",
      flowchart: { wrappingWidth: 220 },
      themeCSS: "foreignObject { overflow-wrap: normal; word-break: normal; }",
      theme: "base",
      themeVariables: mermaidTheme(false),
    })
    await renderMermaid("graph LR; A1 --> B1", document)
    expect(mermaid.render).toHaveBeenCalledTimes(1)
    document.documentElement.classList.add("dark")
    expect(pageTheme(document)).toBe("dark")
    expect(cachedMermaid("graph LR; A1 --> B1", "dark")).toBe(null)
    expect(cachedMermaid("graph LR; A1 --> B1", "default")).toContain("<svg")
    await renderMermaid("graph LR; A1 --> B1", document)
    expect(mermaid.initialize).toHaveBeenLastCalledWith({
      startOnLoad: false,
      securityLevel: "strict",
      flowchart: { wrappingWidth: 220 },
      themeCSS: "foreignObject { overflow-wrap: normal; word-break: normal; }",
      theme: "base",
      themeVariables: mermaidTheme(true),
    })
  })

  it("a diagram of a conversation is drawn once a reader comes near it", async () => {
    let come
    const watched = new Set()
    class Near {
      constructor(run) {
        come = (target) => run([{ target, isIntersecting: true }])
      }
      observe = (element) => watched.add(element)
      unobserve() {}
    }
    vi.stubGlobal("IntersectionObserver", Near)
    const row = document.createElement("div")
    row.dataset.messageKey = "m1"
    document.body.append(row)
    const content = "```mermaid\ngraph LR; N1 --> N2\n```\n\n```mermaid\ngraph LR; N3 --> N4\n```"
    const wrapper = mount(MarkdownRenderer, { props: { content }, attachTo: row })
    await vi.waitFor(() => expect(watched.size).toBe(2))
    await flushPromises()
    expect(wrapper.findAll(".kt-mermaid svg")).toHaveLength(0)
    expect(wrapper.text()).toContain("graph LR; N1 --> N2")
    come([...watched][1])
    await vi.waitFor(() => expect(wrapper.findAll(".kt-mermaid svg")).toHaveLength(1))
    expect(wrapper.text()).toContain("graph LR; N1 --> N2")
    wrapper.unmount()
    row.remove()
    vi.unstubAllGlobals()
  })

  it("a diagram on the page is drawn again when the page changes its theme", async () => {
    const wrapper = mount(MarkdownRenderer, {
      props: { content: "```mermaid\ngraph LR; T1 --> T2\n```" },
      attachTo: document.body,
    })
    const drawn = () => wrapper.find(".kt-mermaid svg title")
    await vi.waitFor(() => expect(drawn().exists()).toBe(true))
    const light = drawn().text()
    document.documentElement.classList.add("dark")
    await vi.waitFor(() => expect(drawn().text()).not.toBe(light))
    expect(mermaid.initialize.mock.lastCall[0].themeVariables).toEqual(mermaidTheme(true))
    wrapper.unmount()
    mermaid.render.mockClear()
    document.documentElement.classList.remove("dark")
    await flushPromises()
    expect(mermaid.render).not.toHaveBeenCalled()
  })

  it("a failed render rejects once, cleans its leftover node and is not retried", async () => {
    await expect(renderMermaid("graph broken 1", document)).rejects.toThrow("Parse error")
    expect(document.querySelector('[id^="dkt-mermaid-"]')).toBe(null)
    await expect(renderMermaid("graph broken 1", document)).rejects.toThrow("Parse error")
    expect(mermaid.render).toHaveBeenCalledTimes(1)
  })

  it("a closed mermaid fence in markdown becomes a diagram", async () => {
    const w = mount(MarkdownRenderer, {
      props: { content: "Flow:\n\n```mermaid\ngraph TD; X2 --> Y2\n```\n" },
      attachTo: document.body,
    })
    await vi.waitFor(() => expect(w.get(".kt-mermaid").attributes("data-state")).toBe("done"))
    const block = w.get(".kt-mermaid")
    expect(block.find('[data-test="diagram"]').exists()).toBe(true)
    expect(block.attributes("data-source")).toBe("graph TD; X2 --> Y2")
  })

  it("an unclosed fence stays code and a broken diagram falls back to its source", async () => {
    const open = mount(MarkdownRenderer, { props: { content: "```mermaid\ngraph TD; Q --> R" } })
    await flushPromises()
    expect(open.find(".kt-mermaid").exists()).toBe(false)
    expect(open.find("pre code").text()).toContain("graph TD; Q --> R")

    const broken = mount(MarkdownRenderer, {
      props: { content: "```mermaid\ngraph broken 2\n```\n" },
      attachTo: document.body,
    })
    await vi.waitFor(() => expect(broken.get(".kt-mermaid").attributes("data-state")).toBe("error"))
    expect(broken.get("pre code").text()).toContain("graph broken 2")
  })

  it("a re-render reuses the cached SVG with no new Mermaid call", async () => {
    const content = "```mermaid\ngraph TD; M3 --> N3\n```\n"
    const w = mount(MarkdownRenderer, { props: { content }, attachTo: document.body })
    await vi.waitFor(() => expect(w.get(".kt-mermaid").attributes("data-state")).toBe("done"))
    const calls = mermaid.render.mock.calls.length
    await w.setProps({ content: `${content}\nmore text` })
    await new Promise((resolve) => setTimeout(resolve, 120))
    await flushPromises()
    expect(w.get(".kt-mermaid").attributes("data-state")).toBe("done")
    expect(mermaid.render.mock.calls.length).toBe(calls)
  })
})
