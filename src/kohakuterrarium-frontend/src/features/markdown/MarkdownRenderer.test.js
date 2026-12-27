import { mount } from "@vue/test-utils"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import { closeImageLightbox } from "@/platform/links/imageLightbox"

import { loadCommon } from "./code/codeHighlight.js"
import MarkdownRenderer from "./MarkdownRenderer.vue"
import { loadMath, mathParts } from "./math.js"

it("colors code and sets formulas once their parts are here, in the texts that have some", async () => {
  expect(mathParts.value).toBeNull()
  const shown = (content) => mount(MarkdownRenderer, { props: { content } })
  const [plain, price, both] = [
    shown("no formula"),
    shown("costs $5"),
    shown("so $x^2$\n\n```js\nconst y = 1\n```"),
  ]
  expect(both.text()).toContain("so $x^2$")
  expect(both.text()).toContain("const y = 1")
  const kept = plain.find("p").element
  await vi.waitFor(() => expect(both.find(".katex").exists()).toBe(true), 10000)
  await vi.waitFor(() => expect(both.find(".hljs-keyword").exists()).toBe(true), 10000)
  expect(price.text()).toBe("costs $5")
  expect(plain.find("p").element).toBe(kept)
})

describe("MarkdownRenderer streaming", () => {
  beforeAll(() => Promise.all([loadMath(), loadCommon()]))

  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  function renderedHtml(wrapper) {
    return wrapper.find(".md-content").html()
  }

  it("renders emphasis that closes on CJK punctuation before CJK text", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: { content: "**#31 說幾句的目的地沒寫明：**在回宿舍的路上" },
    })
    const html = renderedHtml(wrapper)
    expect(html).toContain("<strong>#31 說幾句的目的地沒寫明：</strong>在回宿舍的路上")
    expect(html).not.toContain("**")

    const spaced = mount(MarkdownRenderer, { props: { content: "a ** b ** c" } })
    expect(renderedHtml(spaced)).not.toContain("<strong>")
  })

  it("escapes raw HTML and preserves optional line breaks", () => {
    const escaped = mount(MarkdownRenderer, { props: { content: "<script>x</script>" } })
    expect(renderedHtml(escaped)).toContain("&lt;script&gt;x&lt;/script&gt;")
    expect(escaped.find("script").exists()).toBe(false)

    const broken = mount(MarkdownRenderer, { props: { content: "one\ntwo", breaks: true } })
    expect(renderedHtml(broken)).toContain("<br>")
  })

  it("highlights known fences and safely falls back for unknown languages", () => {
    const known = mount(MarkdownRenderer, { props: { content: "```js\nconst x = 1\n```" } })
    expect(renderedHtml(known)).toContain("hljs-keyword")
    const unknown = mount(MarkdownRenderer, {
      props: { content: "```not-a-language\n<a>\n```" },
    })
    expect(renderedHtml(unknown)).toContain("&lt;a&gt;")
  })

  it("renders malicious fence language labels as text instead of markup", () => {
    const maliciousLang =
      "</span><a/href=https://evil.example>click</a><form></form><style>body{display:none}</style>"
    const wrapper = mount(MarkdownRenderer, {
      props: { content: `\`\`\`${maliciousLang}\ncontent\n\`\`\`` },
    })

    expect(wrapper.find(".code-lang").text()).toBe(maliciousLang)
    expect(wrapper.find(".code-header a").exists()).toBe(false)
    expect(wrapper.find(".code-header form").exists()).toBe(false)
    expect(wrapper.find(".code-header style").exists()).toBe(false)
  })

  it("renders inline/display math and normalizes invisible characters", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: { content: "$x^2$\n\n\\[\\i\u200Bnt_0^1 x dx\\]" },
    })
    expect(renderedHtml(wrapper)).toContain("katex")
    expect(renderedHtml(wrapper)).toContain("katex-display")
    expect(renderedHtml(wrapper)).not.toContain("katex-error")
  })

  it("falls back to raw LaTeX when math is malformed", () => {
    const wrapper = mount(MarkdownRenderer, { props: { content: "$\\notacommand{$" } })
    expect(renderedHtml(wrapper)).toContain("katex-fallback")
  })

  it("re-renders appended content after the throttle window", async () => {
    const wrapper = mount(MarkdownRenderer, { props: { content: "first paragraph" } })
    expect(renderedHtml(wrapper)).toContain("first paragraph")

    await wrapper.setProps({ content: "first paragraph\n\nsecond paragraph" })
    await vi.advanceTimersByTimeAsync(200)

    expect(renderedHtml(wrapper)).toContain("first paragraph")
    expect(renderedHtml(wrapper)).toContain("second paragraph")
  })

  /** A text whose drawing took so long that the next one has to wait. */
  function mountSlow(content) {
    let at = performance.now()
    const now = vi.spyOn(performance, "now").mockImplementation(() => (at += 50))
    const wrapper = mount(MarkdownRenderer, { props: { content } })
    now.mockRestore()
    return wrapper
  }

  it("draws the end of a text at once, however long the last drawing took", async () => {
    const wrapper = mountSlow("one")
    await wrapper.setProps({ content: "one two" })
    expect(wrapper.text()).toBe("one")
    await wrapper.setProps({ content: "one two three", whole: true })
    expect(wrapper.text()).toBe("one two three")
  })

  it("keeps the earlier paragraph html stable while a code fence streams closed", async () => {
    const wrapper = mount(MarkdownRenderer, { props: { content: "intro\n\n```js\nconst a = 1;" } })
    const before = renderedHtml(wrapper)
    expect(before).toContain("intro")
    expect(before).toContain("const a = 1;")

    await wrapper.setProps({ content: "intro\n\n```js\nconst a = 1;\nconst b = 2;\n```\n\noutro" })
    await vi.advanceTimersByTimeAsync(200)

    const after = renderedHtml(wrapper)
    expect(wrapper.find("pre.hljs code").text()).toContain("const b = 2;")
    expect(after).toContain("outro")
    // The untouched leading paragraph must survive byte-for-byte across the
    // stream — that stability is what keeps incremental rendering correct.
    expect(after).toContain("<p>intro</p>")
  })

  it("leaves what is finished in the page while the text goes on", async () => {
    const start = "- a list\n\n![x](/a.png)\n\n```js\nconst a = 1\n```\n\n"
    const wrapper = mount(MarkdownRenderer, { props: { content: `${start}The last` } })
    await vi.advanceTimersByTimeAsync(200)
    const find = (selector) => wrapper.element.querySelector(selector)
    const [list, picture, code, tail] = ["ul", "img", ".code-block", "p:last-child"].map(find)
    const words = tail.firstChild

    await wrapper.setProps({ content: `${start}The last words **stay**\n\nand more` })
    await vi.advanceTimersByTimeAsync(200)

    expect(find("ul")).toBe(list)
    expect(find("img")).toBe(picture)
    expect(find(".code-block")).toBe(code)
    expect(wrapper.element.contains(tail)).toBe(true)
    expect(tail.firstChild).toBe(words)
    expect(tail.innerHTML).toBe("The last words <strong>stay</strong>")
    expect(wrapper.element.lastElementChild.textContent).toBe("and more")

    await wrapper.setProps({ content: "Something else" })
    await vi.advanceTimersByTimeAsync(200)
    expect(wrapper.element.innerHTML.trim()).toBe("<p>Something else</p>")
  })

  it.each([
    ["list", "- item\n  ```js\n  const inside = 1\noutside"],
    ["blockquote", "> ```js\n> const inside = 1\noutside"],
    ["four-space relative indent", "- item\n     ~~~~js\n     const inside = 1\noutside"],
  ])("does not let an open fence in a %s consume outside content", (_name, content) => {
    const wrapper = mount(MarkdownRenderer, { props: { content } })

    expect(wrapper.find("pre.hljs code").text()).toContain("const inside = 1")
    expect(wrapper.find("pre.hljs code").html()).not.toContain("hljs-")
    expect(wrapper.find(".md-content > p").text()).toBe("outside")
  })

  it.each([
    ["a relative four-space marker", "- item\n\n  ```javascript\n  const inside = 1\n      ```"],
    ["a nested list marker", "- item\n\n  ```javascript\n  const inside = 1\n  - ```"],
    ["a marker with an NBSP tail", "```javascript\nconst inside = 1\n```\u00a0"],
  ])("does not mistake %s for a closing fence", (_name, content) => {
    const wrapper = mount(MarkdownRenderer, { props: { content } })

    const code = wrapper.find("pre.hljs code")
    expect(code.html()).not.toContain("hljs-")
    expect(code.text()).toContain("const inside = 1")
  })

  it("closes a list fence at its valid relative indent without consuming outside content", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: {
        content: "- item\n\n  ```javascript\n  const inside = 1\n    ```\n\noutside",
      },
    })

    expect(wrapper.find("pre.hljs code").html()).toContain("hljs-keyword")
    expect(wrapper.find("pre.hljs code").text()).toContain("const inside = 1")
    expect(wrapper.find("pre.hljs code").text()).not.toContain("outside")
    expect(wrapper.find(".md-content > p").text()).toBe("outside")
  })

  it("preserves a fence inside nested list structure as one code block", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: { content: "- - ```javascript\n    const inside = 1\n    const nested = 2\n    ```" },
    })

    expect(wrapper.findAll(".code-block")).toHaveLength(1)
    expect(wrapper.find("pre.hljs code").text()).toContain("const nested = 2")
    expect(wrapper.find("pre.hljs code").html()).toContain("hljs-keyword")
  })

  it("keeps an unterminated streaming fence plain, then highlights it when closed", async () => {
    const wrapper = mount(MarkdownRenderer, {
      props: { content: "~~~javascript\nconst answer = 42 < 100" },
    })

    expect(wrapper.find("pre.hljs code").text()).toBe("const answer = 42 < 100")
    expect(wrapper.find("pre.hljs code").html()).not.toContain("hljs-")

    await wrapper.setProps({ content: "~~~javascript\nconst answer = 42 < 100\n~~~" })
    await vi.advanceTimersByTimeAsync(200)

    expect(wrapper.find("pre.hljs code").html()).toContain("hljs-keyword")
    expect(wrapper.find("pre.hljs code").text()).toBe("const answer = 42 < 100")
  })

  it("copies fenced source from code text without duplicating it in data-copy", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } })
    const source = 'const tag = "<button>"\nconsole.log(tag)'
    const wrapper = mount(MarkdownRenderer, { props: { content: `\`\`\`js\n${source}\n\`\`\`` } })
    const button = wrapper.find(".code-copy-btn")

    expect(button.attributes("data-copy")).toBeUndefined()
    expect(renderedHtml(wrapper)).not.toContain("data-copy=")
    await button.trigger("click")

    expect(writeText).toHaveBeenCalledWith(`${source}\n`)
  })

  it("opens artifact links outside the app tab and keeps app routes in-app", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: {
        content: "[pose](/api/sessions/s/artifacts/exports/x/pose.jpg) [s](/sessions/abc)",
        origin: "http://localhost",
      },
    })
    const [artifact, route] = wrapper.findAll("a")
    expect(artifact.attributes("target")).toBe("_blank")
    expect(artifact.attributes("rel")).toBe("noopener noreferrer")
    expect(route.attributes("target")).toBeUndefined()
  })

  it("copies fenced source and cleans pending work up on unmount", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } })
    const wrapper = mount(MarkdownRenderer, { props: { content: "```text\na < b\n```" } })
    await wrapper.find(".code-copy-btn").trigger("click")
    expect(writeText).toHaveBeenCalledWith("a < b\n")

    await vi.advanceTimersByTimeAsync(1600)
    wrapper.unmount()

    const pending = mountSlow("initial")
    await pending.setProps({ content: "changed" })
    expect(vi.getTimerCount()).toBe(1)
    pending.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it("recovers when content is replaced wholesale", async () => {
    const wrapper = mount(MarkdownRenderer, { props: { content: "long\n\nstreaming\n\nanswer" } })
    expect(renderedHtml(wrapper)).toContain("streaming")

    await wrapper.setProps({ content: "brand new content" })
    await vi.advanceTimersByTimeAsync(200)

    expect(renderedHtml(wrapper)).toContain("brand new content")
    expect(renderedHtml(wrapper)).not.toContain("streaming")
  })

  // The pywebview shell has no back button, so an external link that
  // navigates the window in place strands the user with no way home.
  it("sends external links out to a new tab", () => {
    const wrapper = mount(MarkdownRenderer, {
      props: {
        content: "read [the docs](https://example.test/docs) and https://example.test/bare",
      },
    })

    const anchors = wrapper.findAll("a")
    expect(anchors).toHaveLength(2)
    for (const anchor of anchors) {
      expect(anchor.attributes("target")).toBe("_blank")
      expect(anchor.attributes("rel")).toBe("noopener noreferrer")
    }
  })

  it("keeps an absolute same-origin link navigating inside the app", () => {
    const href = `${window.location.origin}/sessions/absolute`
    const wrapper = mount(MarkdownRenderer, {
      props: { content: `open [the session](${href})`, origin: window.location.origin },
    })

    const anchor = wrapper.get("a")
    expect(anchor.attributes("href")).toBe(href)
    expect(anchor.attributes("target")).toBeUndefined()
    expect(anchor.attributes("rel")).toBeUndefined()
  })
})

it.each(["Enter", " "])(
  "opens a picture of the text by the key %j, one in a link not",
  async (key) => {
    const wrapper = mount(MarkdownRenderer, {
      attachTo: document.body,
      props: { content: "![Tea](/tea.png)\n\n[![Logo](/logo.png)](/x)" },
    })
    await vi.waitFor(() => expect(wrapper.findAll("img[tabindex]")).toHaveLength(1))
    const picture = wrapper.get("img[tabindex]")
    expect(picture.attributes("alt")).toBe("Tea")
    await picture.trigger("keydown", { key })
    expect(document.querySelector("[data-kt-image-lightbox] img").alt).toBe("tea.png")
    closeImageLightbox()
    wrapper.unmount()
  },
)
