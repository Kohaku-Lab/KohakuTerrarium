import { mount } from "@vue/test-utils"
import { defineComponent, h, nextTick } from "vue"
import { describe, expect, it, vi } from "vitest"

import { provideFileLinks } from "./fileLinks.js"
import MarkdownRenderer from "./MarkdownRenderer.vue"

function render(content, open = vi.fn()) {
  const Host = defineComponent({
    setup() {
      if (open) provideFileLinks(open)
      return () => h(MarkdownRenderer, { content })
    },
  })
  const wrapper = mount(Host)
  const links = wrapper
    .findAll(".kt-file-link")
    .map((a) => [a.text(), a.attributes("data-file-path"), a.attributes("data-file-line")])
  return { wrapper, open, links }
}

describe("file links in Markdown", () => {
  it("links prose, inline code and link targets, and opens the file at the line", async () => {
    const { wrapper, open, links } = render(
      "See src/a.py:14, `docs/my report.md` and [the **notes**](docs/note%2001.md#L3-L9).",
    )
    expect(links).toEqual([
      ["src/a.py:14", "src/a.py", "14"],
      ["docs/my report.md", "docs/my report.md", undefined],
      ["the notes", "docs/note 01.md", "3"],
    ])
    expect(wrapper.text()).toBe("See src/a.py:14, docs/my report.md and the notes.")
    const anchors = wrapper.findAll("a")
    expect(anchors.every((a) => a.attributes("href") === undefined)).toBe(true)
    await anchors[2].find("strong").trigger("click")
    expect(open).toHaveBeenCalledWith({ path: "docs/note 01.md", line: 3, endLine: 9 })
    await anchors[0].trigger("keydown", { key: "Enter" })
    expect(open).toHaveBeenLastCalledWith({ path: "src/a.py", line: 14, endLine: null })
  })

  it("opens a file named by a file address, and leaves one it cannot open as text", () => {
    const { wrapper, links } = render(
      "[a](file:///J:/my%20work/a.txt), [b](file:///home/me/b.py#L4), [c](file://server/share/c.txt)",
    )
    expect(links).toEqual([
      ["a", "J:/my work/a.txt", undefined],
      ["b", "/home/me/b.py", "4"],
    ])
    expect(wrapper.findAll("a").every((a) => a.attributes("href") === undefined)).toBe(true)
  })

  it("keeps names Markdown would read as emphasis or escapes", () => {
    const { wrapper, links } = render(
      "In src/__init__.py and C:\\me\\.cfg\\a_b\\x.py, **src/b.py** and *docs/c.md*",
    )
    expect(links.map((l) => l[1])).toEqual([
      "src/__init__.py",
      "C:\\me\\.cfg\\a_b\\x.py",
      "src/b.py",
      "docs/c.md",
    ])
    expect(wrapper.text()).toBe(
      "In src/__init__.py and C:\\me\\.cfg\\a_b\\x.py, src/b.py and docs/c.md",
    )
    expect(render("_see src/a.py_ now").wrapper.find("em").text()).toBe("see src/a.py")
  })

  it("does not turn a file name into a web address", () => {
    const { wrapper } = render("README.md, main.py, 把清單.md給我 and https://example.com/x.py")
    expect(wrapper.findAll("a[href]").map((a) => a.attributes("href"))).toEqual([
      "https://example.com/x.py",
    ])
  })

  it("leaves URLs, artifacts, anchors, code blocks and nested links alone", () => {
    const { wrapper, links } = render(
      [
        "[a](https://x.test/a.py) [b](/api/sessions/s/artifacts/b.png) [c](#c)",
        "[`d.py`](https://x.test/)",
        "",
        "```",
        "src/a.py",
        "```",
      ].join("\n"),
    )
    expect(links).toEqual([])
    expect(wrapper.findAll("a").map((a) => a.attributes("href"))).toEqual([
      "https://x.test/a.py",
      "/api/sessions/s/artifacts/b.png",
      "#c",
      "https://x.test/",
    ])
  })

  it("escapes hostile names and refuses shares and other schemes", () => {
    const { wrapper, links } = render(
      "`a\"onmouseover='x'.py` `<img src=x>.py` [s](//evil.test/share/a.png) `\\\\evil\\s\\a.png` [j](javascript:alert(1)//a.py) [q](docs/a.md?x=1)",
    )
    expect(links).toEqual([])
    expect(wrapper.find("img").exists()).toBe(false)
    const named = render("`it's 'x'.py`")
    expect(named.wrapper.find("[onmouseover]").exists()).toBe(false)
  })

  it("renders exactly as before without a host opener", async () => {
    const { wrapper } = render("src/a.py and `b.py` and [n](docs/n.md)", null)
    await nextTick()
    expect(wrapper.find(".kt-file-link").exists()).toBe(false)
    expect(wrapper.find('a[href="docs/n.md"]').exists()).toBe(true)
  })
})
