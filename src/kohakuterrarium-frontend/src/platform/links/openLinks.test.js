import { describe, it, expect, beforeEach, afterEach, vi } from "vitest"
import MarkdownIt from "markdown-it"
import { ElMessage } from "element-plus"

import {
  applyExternalLinkRule,
  installExternalLinkGuard,
  isBackendResourceUrl,
  isExternalUrl,
} from "./openLinks"
import { closeImageLightbox } from "./imageLightbox"

// jsdom serves the app from http://localhost/ (see vitest.config.js).
const SAME_ORIGIN = "http://localhost"

describe("isExternalUrl", () => {
  it("treats other http(s) origins as external", () => {
    expect(isExternalUrl("https://github.com/Kohaku-Lab/KohakuTerrarium")).toBe(true)
    expect(isExternalUrl("http://example.test/docs")).toBe(true)
    expect(isExternalUrl("//example.test/docs")).toBe(true)
  })

  it("keeps same-origin navigation inside the app", () => {
    expect(isExternalUrl("/sessions/abc")).toBe(false)
    expect(isExternalUrl("#anchor")).toBe(false)
    expect(isExternalUrl(`${SAME_ORIGIN}/sessions/abc`)).toBe(false)
  })

  it("keeps relative navigation internal when origin is unavailable", () => {
    expect(isExternalUrl("/sessions/abc", null)).toBe(false)
    expect(isExternalUrl("sessions/abc", null)).toBe(false)
  })

  it("ignores schemes the webview already hands to the OS", () => {
    expect(isExternalUrl("mailto:kohaku@example.test")).toBe(false)
    expect(isExternalUrl("tel:+123")).toBe(false)
    expect(isExternalUrl("data:text/plain,hi")).toBe(false)
    expect(isExternalUrl("javascript:alert(1)")).toBe(false)
  })

  it("returns false for empty and unparseable hrefs", () => {
    expect(isExternalUrl("")).toBe(false)
    expect(isExternalUrl(null)).toBe(false)
    expect(isExternalUrl("http://[unbalanced")).toBe(false)
  })
})

describe("isBackendResourceUrl", () => {
  it("treats same-origin /api/ and /ws/ paths as backend resources", () => {
    expect(isBackendResourceUrl("/api/sessions/s/artifacts/exports/x/pose.jpg")).toBe(true)
    expect(isBackendResourceUrl(`${SAME_ORIGIN}/api/sessions/s/artifacts/a.zip`)).toBe(true)
    expect(isBackendResourceUrl("/ws/logs")).toBe(true)
  })

  it("keeps app routes and foreign /api/ URLs out", () => {
    expect(isBackendResourceUrl("/sessions/abc")).toBe(false)
    expect(isBackendResourceUrl("/")).toBe(false)
    expect(isBackendResourceUrl("/apidocs")).toBe(false)
    expect(isBackendResourceUrl("#/api/x")).toBe(false)
    expect(isBackendResourceUrl("https://example.test/api/x")).toBe(false)
    expect(isBackendResourceUrl("javascript:alert(1)")).toBe(false)
    expect(isBackendResourceUrl("")).toBe(false)
  })
})

describe("applyExternalLinkRule", () => {
  function render(markdown) {
    const md = applyExternalLinkRule(new MarkdownIt({ html: false, linkify: true }))
    return md.render(markdown)
  }

  it("marks external markdown links _blank", () => {
    const html = render("[docs](https://example.test/docs)")

    expect(html).toContain('href="https://example.test/docs"')
    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it("marks linkified bare URLs too", () => {
    // The common case: a model writes a URL in prose, linkify makes it an
    // anchor, and nothing was there to give it a target.
    const html = render("see https://example.test/page for details")

    expect(html).toContain('target="_blank"')
  })

  it("leaves same-origin links untargeted so they stay in the SPA", () => {
    const html = render("[session](/sessions/abc)")

    expect(html).toContain('href="/sessions/abc"')
    expect(html).not.toContain("target=")
  })

  it("opens a same-origin artifact link in a new tab instead of replacing the app", () => {
    const html = render("[pose](/api/sessions/s/artifacts/exports/x/pose-overview.jpg)")

    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it("runs after an already-installed link_open rule instead of replacing it", () => {
    const md = new MarkdownIt()
    md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
      tokens[idx].attrSet("data-plugin", "kept")
      return self.renderToken(tokens, idx, options, env, self)
    }
    applyExternalLinkRule(md)

    const html = md.render("[docs](https://example.test/docs)")

    expect(html).toContain('data-plugin="kept"')
    expect(html).toContain('target="_blank"')
  })
})

describe("installExternalLinkGuard", () => {
  let uninstall
  let opened

  beforeEach(() => {
    opened = []
    vi.spyOn(window, "open").mockImplementation((url, target, features) => {
      opened.push({ url, target, features })
      return null
    })
    uninstall = installExternalLinkGuard()
  })

  afterEach(() => {
    uninstall()
    document.body.innerHTML = ""
    vi.restoreAllMocks()
  })

  function clickAnchor(html, init = {}) {
    document.body.innerHTML = html
    const anchor = document.querySelector("a")
    const event = new window.MouseEvent("click", {
      bubbles: true,
      cancelable: true,
      button: 0,
      ...init,
    })
    anchor.dispatchEvent(event)
    return event
  }

  it("diverts an untargeted external link to the browser", () => {
    const event = clickAnchor('<a href="https://example.test/docs">docs</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(opened).toEqual([
      { url: "https://example.test/docs", target: "_blank", features: "noopener,noreferrer" },
    ])
  })

  it("resolves protocol-relative hrefs before opening them", () => {
    clickAnchor('<a href="//example.test/docs">docs</a>')

    expect(opened[0].url).toBe("http://example.test/docs")
  })

  it("diverts a click that lands on a child of the anchor", () => {
    document.body.innerHTML = '<a href="https://example.test/docs"><span id="inner">docs</span></a>'
    const event = new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0 })
    document.getElementById("inner").dispatchEvent(event)

    expect(event.defaultPrevented).toBe(true)
    expect(opened).toHaveLength(1)
  })

  it("leaves same-origin links alone", () => {
    const event = clickAnchor('<a href="/sessions/abc">session</a>')

    expect(event.defaultPrevented).toBe(false)
    expect(opened).toEqual([])
  })

  it("opens an untargeted artifact link in a new tab in a browser", () => {
    const event = clickAnchor('<a href="/api/sessions/s/artifacts/a.zip">zip</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(opened).toEqual([
      {
        url: `${SAME_ORIGIN}/api/sessions/s/artifacts/a.zip`,
        target: "_blank",
        features: "noopener,noreferrer",
      },
    ])
  })

  it("leaves a targeted or download artifact link to the browser", () => {
    for (const attrs of ['target="_blank"', "download"]) {
      const event = clickAnchor(`<a href="/api/sessions/s/artifacts/a.zip" ${attrs}>zip</a>`)
      expect(event.defaultPrevented).toBe(false)
    }

    expect(opened).toEqual([])
  })

  it("leaves anchors that already carry a target to the platform", () => {
    // pywebview's own new-window handlers already route these correctly;
    // re-opening them here would just add a second path to maintain.
    const event = clickAnchor('<a href="https://example.test/docs" target="_blank">docs</a>')

    expect(event.defaultPrevented).toBe(false)
    expect(opened).toEqual([])
  })

  it("still handles an explicit target=_self", () => {
    const event = clickAnchor('<a href="https://example.test/docs" target="_self">docs</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(opened).toHaveLength(1)
  })

  it("lets modified clicks keep their native new-tab meaning", () => {
    for (const init of [
      { ctrlKey: true },
      { metaKey: true },
      { shiftKey: true },
      { altKey: true },
      { button: 1 },
    ]) {
      const event = clickAnchor('<a href="https://example.test/docs">docs</a>', init)
      expect(event.defaultPrevented).toBe(false)
    }

    expect(opened).toEqual([])
  })

  it("explains a sandbox link instead of following it in a browser", () => {
    const info = vi.spyOn(ElMessage, "info").mockImplementation(() => {})

    const event = clickAnchor('<a href="sandbox:/mnt/data/review.html">review</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(info).toHaveBeenCalledWith(expect.stringContaining("desktop app"))
    expect(opened).toEqual([])
  })

  it("ignores clicks that are not on an anchor", () => {
    document.body.innerHTML = "<button id='btn'>go</button>"
    const event = new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0 })
    document.getElementById("btn").dispatchEvent(event)

    expect(event.defaultPrevented).toBe(false)
    expect(opened).toEqual([])
  })

  it("stops diverting once uninstalled", () => {
    uninstall()

    const event = clickAnchor('<a href="https://example.test/docs">docs</a>')

    expect(event.defaultPrevented).toBe(false)
    expect(opened).toEqual([])
  })
})

describe("installExternalLinkGuard in a native shell", () => {
  let uninstall
  let hostOpened
  let browserOpened

  beforeEach(() => {
    hostOpened = []
    browserOpened = []
    window.pywebview = {
      api: {
        open_external: vi.fn(async (url) => {
          hostOpened.push(url)
          return true
        }),
      },
    }
    vi.spyOn(window, "open").mockImplementation((url) => {
      browserOpened.push(url)
      return null
    })
    uninstall = installExternalLinkGuard()
  })

  afterEach(() => {
    uninstall()
    closeImageLightbox()
    delete window.pywebview
    document.body.innerHTML = ""
    vi.restoreAllMocks()
  })

  function click(html) {
    document.body.innerHTML = html
    const event = new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0 })
    document.querySelector("a").dispatchEvent(event)
    return event
  }

  it("sends target=_blank links to the shell instead of leaving them to the webview", () => {
    const event = click('<a href="https://example.test/docs" target="_blank">docs</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(hostOpened).toEqual(["https://example.test/docs"])
    expect(browserOpened).toEqual([])
  })

  it("sends untargeted external links to the shell", () => {
    click('<a href="https://example.test/docs">docs</a>')

    expect(hostOpened).toEqual(["https://example.test/docs"])
    expect(browserOpened).toEqual([])
  })

  it("routes external window.open calls to the shell and returns no window", () => {
    expect(window.open("https://example.test/x")).toBeNull()

    expect(hostOpened).toEqual(["https://example.test/x"])
    expect(browserOpened).toEqual([])
  })

  it("lets same-origin window.open calls through", () => {
    window.open("/sessions/abc")

    expect(hostOpened).toEqual([])
    expect(browserOpened).toEqual(["/sessions/abc"])
  })

  it("shows an artifact image in the in-app viewer instead of navigating", () => {
    const event = click('<a href="/api/sessions/s/artifacts/exports/x/pose-overview.jpg">pose</a>')

    expect(event.defaultPrevented).toBe(true)
    const viewer = document.querySelector("[data-kt-image-lightbox] img")
    expect(viewer.getAttribute("src")).toBe(
      "http://localhost/api/sessions/s/artifacts/exports/x/pose-overview.jpg",
    )
    expect(hostOpened).toEqual([])
    expect(browserOpened).toEqual([])

    document.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape" }))
    expect(document.querySelector("[data-kt-image-lightbox]")).toBeNull()
  })

  it("claims a target=_blank artifact image too", () => {
    const event = click('<a href="/api/sessions/s/artifacts/a.png" target="_blank">a</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(document.querySelector("[data-kt-image-lightbox]")).not.toBeNull()
    expect(hostOpened).toEqual([])
  })

  it("downloads a non-image artifact through the page, never the system browser", () => {
    const downloads = []
    const nativeClick = window.HTMLAnchorElement.prototype.click
    vi.spyOn(window.HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      if (this.hasAttribute("download")) downloads.push({ href: this.href, name: this.download })
      else nativeClick.call(this)
    })

    const event = click('<a href="/api/sessions/s/artifacts/exports/bundle.zip">zip</a>')

    expect(event.defaultPrevented).toBe(true)
    expect(downloads).toEqual([
      { href: "http://localhost/api/sessions/s/artifacts/exports/bundle.zip", name: "bundle.zip" },
    ])
    expect(document.querySelector("[data-kt-image-lightbox]")).toBeNull()
    expect(hostOpened).toEqual([])
    expect(browserOpened).toEqual([])
  })

  it("routes same-origin artifact window.open calls in-app", () => {
    expect(window.open("/api/sessions/s/artifacts/a.webp")).toBeNull()

    expect(document.querySelector("[data-kt-image-lightbox] img")).not.toBeNull()
    expect(browserOpened).toEqual([])
    expect(hostOpened).toEqual([])
  })

  it("keeps app routes as in-app navigation", () => {
    const event = click('<a href="/sessions/abc">session</a>')

    expect(event.defaultPrevented).toBe(false)
    expect(hostOpened).toEqual([])
    expect(document.querySelector("[data-kt-image-lightbox]")).toBeNull()
  })

  it("never falls back to window.open when the shell cannot open the link", () => {
    window.pywebview.api.open_external = vi.fn(async () => false)

    click('<a href="https://example.test/docs" target="_blank">docs</a>')

    expect(browserOpened).toEqual([])
  })

  it("opens a sandbox file through the shell and refuses paths outside /mnt/data", async () => {
    const warning = vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
    const opened = []
    window.pywebview.api.open_sandbox_file = vi.fn(async (path) => {
      opened.push(path)
      return true
    })

    const event = click('<a href="sandbox:/mnt/data/out/review%20v2.html">review</a>')
    await vi.waitFor(() => expect(opened).toEqual(["out/review v2.html"]))

    expect(event.defaultPrevented).toBe(true)
    expect(warning).not.toHaveBeenCalled()

    expect(click('<a href="sandbox:/etc/passwd">passwd</a>').defaultPrevented).toBe(true)
    await vi.waitFor(() => expect(warning).toHaveBeenCalledTimes(1))
    expect(opened).toHaveLength(1)
    expect(hostOpened).toEqual([])
    expect(browserOpened).toEqual([])
  })

  it("restores window.open when uninstalled", () => {
    uninstall()

    window.open("https://example.test/y")

    expect(hostOpened).toEqual([])
    expect(browserOpened).toEqual(["https://example.test/y"])
  })
})

describe("installExternalLinkGuard in VS Code", () => {
  const SERVER = "http://127.0.0.1:8001"

  it("sends the web and KT's pages to the browser, and shows KT's pictures in the page", () => {
    const browsed = []
    window.ktEditor = { server: SERVER, tell: (_kind, { url }) => browsed.push(url) }
    const uninstall = installExternalLinkGuard()
    const click = (href) => {
      const anchor = Object.assign(document.createElement("a"), { target: "_blank" })
      anchor.setAttribute("href", href)
      document.body.append(anchor)
      const followed = anchor.dispatchEvent(
        new MouseEvent("click", { bubbles: true, cancelable: true }),
      )
      anchor.remove()
      return followed
    }
    try {
      for (const href of ["https://example.test/a", `${SERVER}/sessions/s`])
        expect(click(href)).toBe(false)
      expect(browsed).toEqual(["https://example.test/a", `${SERVER}/sessions/s`])

      expect(click(`${SERVER}/api/sessions/s/artifacts/pose.png`)).toBe(false)
      expect(document.querySelector("img").getAttribute("src")).toContain(
        "/api/sessions/s/artifacts/pose.png",
      )
      expect(document.querySelector("img").getAttribute("src")).not.toContain(SERVER)
      expect(browsed).toHaveLength(2)
    } finally {
      uninstall()
      closeImageLightbox()
      delete window.ktEditor
    }
  })
})
