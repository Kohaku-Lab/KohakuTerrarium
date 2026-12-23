import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, ref } from "vue"

import WidgetBlock from "./WidgetBlock.vue"
import { WIDGET_SURFACE_KEY, useWidget } from "./useWidget.js"
import { registerWidgetRenderer, unregisterWidgetRenderer } from "@/ext/kinds/widgets"

const Echo = defineComponent({
  props: { widget: Object, host: Object },
  setup(props) {
    return () =>
      h("div", { class: "echo" }, [
        h("span", { class: "spec" }, JSON.stringify(props.widget.spec)),
        h("button", { class: "go", onClick: () => props.host.send("go", { n: 1 }) }, "go"),
        h(Nested),
      ])
  },
})

const Nested = defineComponent({
  setup() {
    const ctx = useWidget()
    return () => h("i", { class: "nested" }, ctx.widget.title)
  },
})

const Boom = defineComponent({
  setup() {
    return () => {
      throw new Error("kaboom")
    }
  },
})

function widget(overrides = {}) {
  return {
    id: "w_1",
    renderer: "t.echo",
    version: 1,
    title: "Echo",
    spec: { a: 1 },
    state: {},
    surface: "chat",
    interactive: true,
    awaiting: false,
    closed: false,
    fallback: "Echo (text)",
    ...overrides,
  }
}

function host() {
  return { send: vi.fn(), setState: vi.fn(), close: vi.fn(), openInCanvas: vi.fn(), theme: {} }
}

describe("WidgetBlock", () => {
  beforeEach(() => {
    registerWidgetRenderer("t.echo", Echo, {
      surfaces: ["chat", "side-panel", "modal", "canvas"],
      summary: (w) => `S:${w.title}`,
    })
    registerWidgetRenderer("t.boom", Boom)
  })
  afterEach(() => {
    unregisterWidgetRenderer("t.echo")
    unregisterWidgetRenderer("t.boom")
  })

  it("renders the registered renderer with widget and host, and nested useWidget", async () => {
    const hst = host()
    const w = mount(WidgetBlock, { props: { widget: widget(), host: hst } })
    expect(w.find(".spec").text()).toBe('{"a":1}')
    expect(w.find(".nested").text()).toBe("Echo")
    await w.find(".go").trigger("click")
    expect(hst.send).toHaveBeenCalledWith("go", { n: 1 })
  })

  it("re-renders on a spec update and shows the closed state", async () => {
    const w = mount(WidgetBlock, { props: { widget: widget(), host: host() } })
    await w.setProps({ widget: widget({ spec: { a: 2 }, closed: true }) })
    expect(w.find(".spec").text()).toBe('{"a":2}')
    expect(w.find('[data-test="widget-closed"]').exists()).toBe(true)
  })

  it("shows the fallback text for an unknown renderer", () => {
    const w = mount(WidgetBlock, {
      props: { widget: widget({ renderer: "t.missing" }), host: host() },
    })
    expect(w.find('[data-test="widget-unsupported"]').text()).toBe("Echo (text)")
  })

  it("catches a renderer error and shows fallback plus the error", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {})
    const w = mount(WidgetBlock, {
      props: { widget: widget({ renderer: "t.boom" }), host: host() },
    })
    await nextTick()
    const notice = w.find('[data-test="widget-error"]')
    expect(notice.exists()).toBe(true)
    expect(notice.text()).toContain("Echo (text)")
    expect(notice.text()).toContain("kaboom")
    warn.mockRestore()
  })

  it("minimizes with the summary and a pending badge while awaiting", async () => {
    const w = mount(WidgetBlock, { props: { widget: widget({ awaiting: true }), host: host() } })
    await w.find(".ui-event-minimize").trigger("click")
    const summary = w.find(".ui-event-collapsed-summary")
    expect(summary.text()).toContain("S:Echo")
    expect(summary.text()).toContain("pending")
  })

  it("fills its container when drawn inline on the canvas, and only there", () => {
    const onCanvas = mount(WidgetBlock, {
      props: { widget: widget({ surface: "canvas" }), host: host(), mode: "inline" },
    })
    expect(onCanvas.find(".ui-event-wrapper").classes()).toContain("widget-fill")
    const inChat = mount(WidgetBlock, { props: { widget: widget(), host: host() } })
    expect(inChat.find(".ui-event-wrapper").classes()).not.toContain("widget-fill")
  })

  it("draws only the body of a widget its renderer marks bare", () => {
    registerWidgetRenderer("t.bare", Echo, {
      surfaces: ["chat", "canvas"],
      bare: (w) => w.spec.line === true,
    })
    const at = (spec) =>
      mount(WidgetBlock, {
        props: { widget: widget({ renderer: "t.bare", spec, closed: true }), host: host() },
      })
    const bare = at({ line: true })
    expect(bare.find(".echo").exists()).toBe(true)
    expect(bare.find(".widget-closed").exists()).toBe(false)
    for (const part of [".ui-event-minimize", '[data-test="widget-closed"]'])
      expect([bare.find(part).exists(), at({}).find(part).exists()]).toEqual([false, true])
    unregisterWidgetRenderer("t.bare")
  })

  it("offers no canvas for a kt.ui line, unlike for a block", () => {
    const at = (layout) =>
      mount(WidgetBlock, {
        props: {
          widget: widget({
            renderer: "kt.ui",
            spec: { layout, root: { type: "text", value: "x" } },
          }),
          host: host(),
        },
      })
    const button = '[data-test="widget-open-in-canvas"]'
    expect(at("line").find(button).exists()).toBe(false)
    expect(at("inline").find(button).exists()).toBe(true)
  })

  it("leaves a stub in chat for side-panel and canvas widgets", async () => {
    const opener = { surfaces: ["side-panel"], open: vi.fn() }
    const side = mount(WidgetBlock, {
      props: { widget: widget({ surface: "side-panel" }), host: host() },
      global: { provide: { [WIDGET_SURFACE_KEY]: opener } },
    })
    expect(side.find('[data-test="widget-stub"]').text()).toContain("side panel")
    expect(side.find(".echo").exists()).toBe(false)
    await side.find('[data-test="widget-stub-open"]').trigger("click")
    expect(opener.open).toHaveBeenCalledWith("side-panel", "w_1")

    const canvas = mount(WidgetBlock, {
      props: { widget: widget({ surface: "canvas" }), host: host() },
      global: { provide: { [WIDGET_SURFACE_KEY]: opener } },
    })
    expect(canvas.find('[data-test="widget-stub"]').text()).toContain("canvas")
    expect(canvas.find('[data-test="widget-stub-open"]').exists()).toBe(false)

    const inline = mount(WidgetBlock, {
      props: { widget: widget({ surface: "side-panel" }), host: host(), mode: "inline" },
    })
    expect(inline.find(".echo").exists()).toBe(true)
  })

  it("a surface the renderer does not support falls back to chat", () => {
    registerWidgetRenderer("t.chatonly", Echo)
    const w = mount(WidgetBlock, {
      props: { widget: widget({ renderer: "t.chatonly", surface: "side-panel" }), host: host() },
    })
    expect(w.find(".echo").exists()).toBe(true)
    unregisterWidgetRenderer("t.chatonly")
  })

  it("a modal widget restored already closed does not pop its dialog", async () => {
    const w = mount(WidgetBlock, {
      props: { widget: widget({ surface: "modal", closed: true }), host: host() },
      attachTo: document.body,
    })
    await nextTick()
    expect(document.body.querySelector(".echo")).toBeNull()
    expect(w.find('[data-test="widget-modal-open"]').exists()).toBe(true)
    w.unmount()
  })

  it("opens a modal widget in a dialog that closes with the widget", async () => {
    const w = mount(WidgetBlock, {
      props: { widget: widget({ surface: "modal" }), host: host() },
      attachTo: document.body,
    })
    await nextTick()
    expect(document.body.querySelector(".echo")).not.toBeNull()
    await w.setProps({ widget: widget({ surface: "modal", closed: true }) })
    await nextTick()
    expect(w.find('[data-test="widget-modal-open"]').exists()).toBe(true)
    w.unmount()
  })

  it("offers Open in canvas only for open chat widgets whose renderer draws on the canvas", async () => {
    const hst = host()
    const w = mount(WidgetBlock, { props: { widget: widget(), host: hst } })
    await w.find('[data-test="widget-open-in-canvas"]').trigger("click")
    expect(hst.openInCanvas).toHaveBeenCalledOnce()

    const closed = mount(WidgetBlock, { props: { widget: widget({ closed: true }), host: host() } })
    expect(closed.find('[data-test="widget-open-in-canvas"]').exists()).toBe(false)
    const inline = mount(WidgetBlock, { props: { widget: widget(), host: host(), mode: "inline" } })
    expect(inline.find('[data-test="widget-open-in-canvas"]').exists()).toBe(false)
    registerWidgetRenderer("t.chatonly", Echo)
    try {
      const chatOnly = mount(WidgetBlock, {
        props: { widget: widget({ renderer: "t.chatonly" }), host: host() },
      })
      expect(chatOnly.find('[data-test="widget-open-in-canvas"]').exists()).toBe(false)
    } finally {
      unregisterWidgetRenderer("t.chatonly")
    }
  })

  it("draws nothing, chrome included, while the renderer says hidden", async () => {
    const show = ref(false)
    registerWidgetRenderer("t.quiet", Echo, {
      surfaces: ["chat", "canvas"],
      hidden: (w) => !show.value || w.spec?.quiet === true,
    })
    try {
      for (const props of [
        { widget: widget({ renderer: "t.quiet" }), host: host() },
        { widget: widget({ renderer: "t.quiet" }), host: host(), mode: "inline" },
        { widget: widget({ renderer: "t.quiet", surface: "canvas" }), host: host() },
        { widget: widget({ renderer: "t.quiet", surface: "modal" }), host: host() },
      ]) {
        const w = mount(WidgetBlock, { props })
        expect(w.find("*").exists()).toBe(false)
        expect(w.text()).toBe("")
      }
      const w = mount(WidgetBlock, {
        props: { widget: widget({ renderer: "t.quiet" }), host: host() },
      })
      show.value = true
      await nextTick()
      expect(w.find(".spec").exists()).toBe(true)
      expect(w.find(".ui-event-minimize").exists()).toBe(true)
      await w.setProps({ widget: widget({ renderer: "t.quiet", spec: { quiet: true } }) })
      expect(w.find("*").exists()).toBe(false)
    } finally {
      unregisterWidgetRenderer("t.quiet")
    }
  })
})

describe("an answered tool approval", () => {
  const OPTIONS = ["allow_once", "allow_session", "deny", "never_ask"].map((id) => ({
    id,
    label: id,
  }))
  const spec = {
    tool: "bash",
    detail: "npm test",
    args: [{ name: "command", value: "npm test" }],
    options: OPTIONS,
    default: "deny",
  }
  const confirm = (resolution, over = {}) =>
    widget({ renderer: "kt.confirm", spec: { ...spec, ...over }, resolution })
  const line = (w) => w.find('[data-test="widget-folded"]')
  beforeEach(() => setActivePinia(createPinia()))

  it("folds to one line when it is answered, and opens and folds again", async () => {
    const w = mount(WidgetBlock, {
      props: { widget: confirm({}), host: host() },
      attachTo: document.body,
    })
    expect(line(w).exists()).toBe(false)
    expect(w.findAll(".ui-event-body button")).toHaveLength(4)
    await w.setProps({ widget: confirm({ replied: true, repliedActionId: "deny" }) })
    expect(line(w).text()).toContain("bash")
    expect(line(w).text()).toContain("npm test")
    expect(line(w).text()).toContain("→ Deny")
    expect(w.find(".ui-event-body").isVisible()).toBe(false)
    await line(w).trigger("click")
    expect(w.find(".ui-event-body").isVisible()).toBe(true)
    await w.find(".ui-event-minimize").trigger("click")
    expect(line(w).exists()).toBe(true)
    w.unmount()
  })

  it.each([
    [{ replied: true, repliedActionId: "allow_once", repliedBy: "Ruby" }, "→ Allow once · Ruby"],
    [{ timedOut: true }, "timed out"],
  ])("tells how it ended: %o", (resolution, words) => {
    const w = mount(WidgetBlock, { props: { widget: confirm(resolution), host: host() } })
    expect(line(w).text()).toContain(words)
  })

  it("leaves another answered question open", () => {
    const over = { options: [{ id: "a", label: "Postgres" }], default: "" }
    const w = mount(WidgetBlock, {
      props: { widget: confirm({ replied: true, repliedActionId: "a" }, over), host: host() },
    })
    expect(line(w).exists()).toBe(false)
    expect(w.find(".ui-event-body").isVisible()).toBe(true)
  })
})
