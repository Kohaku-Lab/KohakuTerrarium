import { readFileSync } from "node:fs"

import { flushPromises, mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"

import { ChatComposer } from "@kohakuterrarium/chat-ui"

import { fitPicture } from "../message/pictureFit.js"

vi.mock("../message/pictureFit.js", async (original) => ({
  ...(await original()),
  fitPicture: vi.fn(),
}))

const labels = {
  attachFile: "Attach file",
  attachImage: "Attach image",
  clear: "Clear context",
  compact: "Compact context",
  removeAttachment: "Remove {name}",
  send: "Send message",
  stop: "Stop generation",
}

function mountComposer(props = {}) {
  return mount(ChatComposer, { props: { modelValue: "", labels, ...props } })
}

function file(name, type, content = "x") {
  return new File([content], name, { type })
}

describe("ChatComposer", () => {
  it("leaves the focus in the text field when Send, Stop or the edge of the composer is pressed, so a phone keyboard stays", () => {
    const wrapper = mountComposer({ modelValue: "hello", processing: true })
    const press = (target) => {
      const event = new MouseEvent("mousedown", { bubbles: true, cancelable: true })
      target.element.dispatchEvent(event)
      return event.defaultPrevented
    }
    const buttons = wrapper.findAll(".kt-chat-composer__primary")
    expect(buttons.map(press)).toEqual([true, true])
    expect(press(wrapper.find(".kt-chat-composer__shell"))).toBe(true)
    expect(press(wrapper.find("textarea"))).toBe(false)
  })

  it("stacks the input above a control row only when a toolbar is given", () => {
    const plain = mountComposer()
    expect(plain.find(".kt-chat-composer__shell").classes()).not.toContain("is-stacked")
    expect(plain.find(".kt-chat-composer__toolbar").exists()).toBe(false)

    const withBar = mount(ChatComposer, {
      props: { modelValue: "", labels },
      slots: { toolbar: '<span class="probe">model</span>' },
    })
    const shell = withBar.find(".kt-chat-composer__shell")
    expect(shell.classes()).toContain("is-stacked")
    expect(withBar.find(".kt-chat-composer__toolbar .probe").text()).toBe("model")
    const order = [...shell.element.children].map((el) => el.className || el.tagName)
    expect(order.indexOf("kt-chat-composer__toolbar")).toBeGreaterThan(
      order.findIndex((c) => String(c).includes("action--image")),
    )
    expect(order.indexOf("kt-chat-composer__toolbar")).toBeLessThan(
      order.findIndex((c) => String(c).includes("kt-chat-composer__primary")),
    )
  })

  it("leaves the choice of what to attach to a host that asks for it", async () => {
    const wrapper = mountComposer({
      hostAttach: true,
      showContextActions: false,
      compactMode: true,
      labels: { ...labels, attach: "Add" },
    })
    const buttons = () => wrapper.findAll("button:not(.kt-chat-composer__primary)")
    expect(buttons().map((b) => b.attributes("aria-label"))).toEqual(["Add"])
    await buttons()[0].trigger("click")
    expect(wrapper.emitted("attach")).toHaveLength(1)
    await wrapper.setProps({ modelValue: "typing" })
    expect(buttons()).toHaveLength(1)
    await wrapper.vm.addFiles([file("a.txt", "text/plain")], "file")
    expect(wrapper.emitted("update:attachments")[0][0][0].name).toBe("a.txt")
  })

  it("is controlled and autoresizes multiline input up to 128px", async () => {
    const wrapper = mountComposer({ modelValue: "hello" })
    const textarea = wrapper.find("textarea")
    expect(textarea.element.value).toBe("hello")
    Object.defineProperty(textarea.element, "scrollHeight", { configurable: true, value: 240 })
    await textarea.setValue("hello\nworld")
    expect(wrapper.emitted("update:modelValue").at(-1)).toEqual(["hello\nworld"])
    expect(textarea.element.style.height).toBe("128px")
    await wrapper.setProps({ modelValue: "parent" })
    expect(textarea.element.value).toBe("parent")
  })

  it("sends on desktop Enter, but not modifiers, IME, or compact/touch Enter", async () => {
    const wrapper = mountComposer({ modelValue: "hello" })
    const textarea = wrapper.find("textarea")
    await textarea.trigger("keydown", { key: "Enter", shiftKey: true })
    await textarea.trigger("keydown", { key: "Enter", isComposing: true })
    expect(wrapper.emitted("submit")).toBeUndefined()
    await textarea.trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(wrapper.emitted("submit")).toHaveLength(1)

    const compact = mountComposer({ modelValue: "hello", compactMode: true })
    await compact.find("textarea").trigger("keydown", { key: "Enter" })
    expect(compact.emitted("submit")).toBeUndefined()
    const touch = mountComposer({ modelValue: "hello", touch: true })
    await touch.find("textarea").trigger("keydown", { key: "Enter" })
    expect(touch.emitted("submit")).toBeUndefined()
  })

  it("honors an explicit host send-on-enter override over the compact shell default", async () => {
    // A host that pins Enter as the submit key keeps it even while the compact
    // chrome collapses; only presentation changes, not the keyboard contract.
    const pinned = mountComposer({ modelValue: "hello", compactMode: true, sendOnEnter: true })
    await pinned.find("textarea").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(pinned.emitted("submit")).toHaveLength(1)
    await pinned.find("textarea").trigger("keydown", { key: "Enter", shiftKey: true })
    expect(pinned.emitted("submit")).toHaveLength(1)

    const newline = mountComposer({ modelValue: "hello", sendOnEnter: false })
    await newline.find("textarea").trigger("keydown", { key: "Enter" })
    expect(newline.emitted("submit")).toBeUndefined()
  })

  it("shows stop in place of send while a turn runs with no draft", async () => {
    const wrapper = mountComposer({ modelValue: "hello" })
    const send = wrapper.get('button[aria-label="Send message"]')
    expect(send.attributes("type")).toBe("button")
    await send.trigger("click")
    await flushPromises()
    const payload = wrapper.emitted("submit")[0][0]
    expect(payload).toMatchObject({ text: "hello", parts: [{ type: "text", text: "hello" }] })
    expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([""])

    expect(wrapper.get(".kt-chat-composer__primary").classes()).not.toContain("is-stop")

    await wrapper.setProps({ processing: true, modelValue: "" })
    expect(wrapper.find('button[aria-label="Send message"]').exists()).toBe(false)
    expect(wrapper.get(".kt-chat-composer__primary").classes()).toContain("is-stop")
    await wrapper.get('button[aria-label="Stop generation"]').trigger("click")
    expect(wrapper.emitted("interrupt")).toHaveLength(1)
    expect(wrapper.findAll(".kt-chat-composer__primary")).toHaveLength(1)
  })

  it("offers send beside stop while a turn runs and a draft is waiting", async () => {
    const wrapper = mountComposer({ modelValue: "next step", processing: true })
    expect(wrapper.get('button[aria-label="Stop generation"]').classes()).toContain("is-stop")
    await wrapper.get('button[aria-label="Send message"]').trigger("click")
    await flushPromises()
    expect(wrapper.emitted("submit")[0][0]).toMatchObject({ text: "next step" })
    expect(wrapper.emitted("interrupt")).toBeUndefined()

    await wrapper.setProps({ modelValue: "" })
    expect(wrapper.find('button[aria-label="Send message"]').exists()).toBe(false)
  })

  it("marks each action button so hosts can style attach, image, compact and clear apart", () => {
    const wrapper = mountComposer()
    const kinds = {
      "Attach file": "file",
      "Attach image": "image",
      "Compact context": "compact",
      "Clear context": "clear",
    }
    for (const [label, kind] of Object.entries(kinds)) {
      expect(wrapper.get(`button[aria-label="${label}"]`).classes()).toContain(
        `kt-chat-composer__action--${kind}`,
      )
    }
  })

  it("inherits the host font so the textarea is never the browser monospace default", () => {
    const css = readFileSync("src/features/chat/composer/chat-composer.css", "utf8")
    expect(css).toMatch(/\.kt-chat-composer__shell textarea\s*\{[^}]*font-family:\s*inherit/)
  })

  it("keeps the placeholder on one clipped line so the textarea never scrolls sideways", () => {
    const css = readFileSync("src/features/chat/composer/chat-composer.css", "utf8")
    const rule = (selector) =>
      css.match(new RegExp(`${selector.replace(/[.:]/g, "\\$&")}\\s*\\{([^}]*)\\}`))?.[1] || ""
    expect(rule(".kt-chat-composer__shell textarea")).toMatch(/overflow-x:\s*hidden/)
    for (const selector of [
      ".kt-chat-composer__shell textarea:placeholder-shown",
      ".kt-chat-composer__shell textarea::placeholder",
    ]) {
      expect(rule(selector), selector).toMatch(/white-space:\s*nowrap/)
      expect(rule(selector), selector).toMatch(/text-overflow:\s*ellipsis/)
      expect(rule(selector), selector).toMatch(/overflow:\s*hidden/)
    }
  })

  it("has hidden file/image inputs, adds/removes chips, and reports validation errors", async () => {
    const wrapper = mountComposer()
    const inputs = wrapper.findAll('input[type="file"]')
    expect(inputs).toHaveLength(2)
    expect(inputs[0].attributes("accept")).toBe("image/*")
    const image = file("cat.png", "image/png")
    Object.defineProperty(inputs[0].element, "files", { configurable: true, value: [image] })
    await inputs[0].trigger("change")
    await flushPromises()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0]).toMatchObject({
      name: "cat.png",
      kind: "image",
    })

    await wrapper.setProps({ attachments: [{ file: image, name: "cat.png", kind: "image" }] })
    expect(wrapper.text()).toContain("cat.png")
    await wrapper.get('button[aria-label="Remove cat.png"]').trigger("click")
    expect(wrapper.emitted("remove")).toEqual([[0]])
    expect(wrapper.emitted("update:attachments").at(-1)).toEqual([[]])

    const huge = { name: "huge.bin", type: "application/octet-stream", size: 99 }
    await wrapper.setProps({ maxAttachmentBytes: 10 })
    Object.defineProperty(inputs[1].element, "files", { configurable: true, value: [huge] })
    await inputs[1].trigger("change")
    await flushPromises()
    expect(wrapper.emitted("error").at(-1)[0]).toMatchObject({
      code: "too-large",
      name: "huge.bin",
    })
  })

  it("makes a photo over the limit fit, and sends nothing before it is there", async () => {
    let ready
    fitPicture.mockImplementation(() => new Promise((resolve) => (ready = resolve)))
    const wrapper = mountComposer({ modelValue: "look", managedSubmit: true, maxImageBytes: 10 })
    const added = wrapper.vm.addFiles([file("photo.jpg", "image/jpeg", "x".repeat(20))], "image")
    await flushPromises()
    await wrapper.get(".kt-chat-composer__primary").trigger("click")
    expect(wrapper.emitted("submit")).toBeUndefined()

    const small = file("photo.jpg", "image/jpeg", "x")
    ready(small)
    await added
    await flushPromises()
    expect(wrapper.emitted("error")).toBeUndefined()
    expect(wrapper.emitted("update:attachments")[0][0]).toMatchObject([{ file: small }])
    await wrapper.get(".kt-chat-composer__primary").trigger("click")
    expect(wrapper.emitted("submit")).toHaveLength(1)
  })

  it("renders removal labels with literal dollar sequences and ordinary filenames", async () => {
    const wrapper = mountComposer({
      attachments: [
        { file: file("weird.txt", "text/plain"), name: "a$&b$$c$'d$`e.txt" },
        { file: file("notes.txt", "text/plain"), name: "notes.txt" },
      ],
    })
    const removeButtons = wrapper.findAll(".kt-chat-composer__chip button")
    expect(removeButtons[0].attributes("aria-label")).toBe("Remove a$&b$$c$'d$`e.txt")
    expect(removeButtons[1].attributes("aria-label")).toBe("Remove notes.txt")
  })

  it("awaits host attachment transforms and silently discards superseded work", async () => {
    let resolve
    const transformed = new Promise((done) => (resolve = done))
    const wrapper = mountComposer({ attachmentTransform: () => transformed })
    const input = wrapper.findAll('input[type="file"]')[1]
    Object.defineProperty(input.element, "files", {
      configurable: true,
      value: [file("notes.txt", "text/plain")],
    })
    await input.trigger("change")
    expect(wrapper.emitted("update:attachments")).toBeUndefined()
    resolve(file("converted.txt", "text/plain"))
    await flushPromises()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0].name).toBe("converted.txt")

    const stale = Object.assign(new Error("superseded"), { silent: true })
    await wrapper.setProps({ attachmentTransform: () => Promise.reject(stale) })
    Object.defineProperty(input.element, "files", {
      configurable: true,
      value: [file("old.txt", "text/plain")],
    })
    await input.trigger("change")
    await flushPromises()
    expect(wrapper.emitted("update:attachments")).toHaveLength(1)
    expect(wrapper.emitted("error")).toBeUndefined()
  })

  it("handles focused file paste and drop while leaving text paste native", async () => {
    const wrapper = mountComposer()
    const textarea = wrapper.find("textarea")
    const textPaste = { clipboardData: { files: [], items: [] }, preventDefault: vi.fn() }
    await textarea.trigger("paste", textPaste)
    expect(textPaste.preventDefault).not.toHaveBeenCalled()

    const image = file("image.png", "image/png")
    const paste = { clipboardData: { files: [image], items: [] }, preventDefault: vi.fn() }
    await textarea.trigger("paste", paste)
    await flushPromises()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0].kind).toBe("image")

    const dropped = file("notes.txt", "text/plain")
    const parentDrop = vi.fn()
    wrapper.element.parentElement.addEventListener("drop", parentDrop)
    const dropEvent = new Event("drop", { bubbles: true, cancelable: true })
    Object.defineProperty(dropEvent, "dataTransfer", { value: { files: [dropped] } })
    wrapper.element.dispatchEvent(dropEvent)
    await flushPromises()
    expect(dropEvent.defaultPrevented).toBe(true)
    expect(parentDrop).not.toHaveBeenCalled()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0]).toMatchObject({
      name: "notes.txt",
      kind: "file",
    })
  })

  it("inserts host text for pasted files at the caret, and attaches them when the host has none", async () => {
    const paths = "`C:\\notes.txt`"
    const pastedFilesText = vi.fn(async () => paths)
    const wrapper = mountComposer({
      modelValue: "see X now",
      pastedFilesText,
      "onUpdate:modelValue": (value) => wrapper.setProps({ modelValue: value }),
    })
    const textarea = wrapper.find("textarea")
    const notes = file("notes.txt", "text/plain")
    textarea.element.setSelectionRange(4, 5)
    await textarea.trigger("paste", { clipboardData: { files: [notes], items: [] } })
    await flushPromises()
    expect(wrapper.emitted("paste")[0][0].defaultPrevented).toBe(true)
    expect(pastedFilesText).toHaveBeenCalledWith([notes])
    expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([`see ${paths} now`])
    expect(textarea.element.selectionStart).toBe(4 + paths.length)
    expect(textarea.element.selectionEnd).toBe(4 + paths.length)
    expect(wrapper.emitted("update:attachments")).toBeUndefined()

    pastedFilesText.mockResolvedValue("")
    await textarea.trigger("paste", { clipboardData: { files: [notes], items: [] } })
    await flushPromises()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0]).toMatchObject({
      name: "notes.txt",
      kind: "file",
    })
    expect(wrapper.emitted("update:modelValue")).toHaveLength(1)
  })

  it("keeps the paste-time selection while the host resolves paths", async () => {
    let resolve
    const wrapper = mountComposer({
      modelValue: "see X now",
      pastedFilesText: () => new Promise((done) => (resolve = done)),
    })
    const textarea = wrapper.get("textarea")
    textarea.element.setSelectionRange(4, 5)
    await textarea.trigger("paste", { clipboardData: { files: [file("notes.txt", "text/plain")] } })
    textarea.element.setSelectionRange(0, 0)
    resolve("`C:\\notes.txt`")
    await flushPromises()
    expect(wrapper.emitted("update:modelValue")).toEqual([["see `C:\\notes.txt` now"]])
  })

  it.each(["edit", "draft", "disabled", "unmount"])(
    "discards pending paste after %s",
    async (change) => {
      for (const result of ["`C:\\notes.txt`", ""]) {
        let resolve
        const wrapper = mountComposer({
          modelValue: "same text",
          pasteContext: "first",
          pastedFilesText: () => new Promise((done) => (resolve = done)),
        })
        const textarea = wrapper.get("textarea")
        await textarea.trigger("paste", {
          clipboardData: { files: [file("notes.txt", "text/plain")] },
        })
        if (change === "edit") await wrapper.setProps({ modelValue: "edited" })
        if (change === "draft") await wrapper.setProps({ pasteContext: "second" })
        if (change === "disabled") await wrapper.setProps({ disabled: true })
        if (change === "unmount") wrapper.unmount()
        resolve(result)
        await flushPromises()
        expect(wrapper.emitted("update:modelValue")).toBeUndefined()
        expect(wrapper.emitted("update:attachments")).toBeUndefined()
      }
    },
  )

  it("binds the desktop paste context to session identity as well as the tab", () => {
    const source = readFileSync("src/features/session/chat/ChatComposerBar.vue", "utf8")
    expect(source).toContain(
      ':paste-context="JSON.stringify([chat._instanceId, chat._instanceGeneration, chat._instanceGraphId, tabKey])"',
    )
  })

  it.each([0, 1, 2])(
    "discards a pending paste when session identity field %s changes with the same tab",
    async (field) => {
      const context = ["instance-a", 1, "graph-a", "main"]
      let resolve
      const wrapper = mountComposer({
        pasteContext: JSON.stringify(context),
        pastedFilesText: () => new Promise((done) => (resolve = done)),
      })
      await wrapper
        .get("textarea")
        .trigger("paste", { clipboardData: { files: [file("notes.txt", "text/plain")] } })
      context[field] = field === 1 ? 2 : "replacement"
      await wrapper.setProps({ pasteContext: JSON.stringify(context) })
      resolve("path")
      await flushPromises()
      expect(wrapper.emitted("update:modelValue")).toBeUndefined()
    },
  )

  it("discards fallback attachments if the draft changes during transformation", async () => {
    let resolve
    const wrapper = mountComposer({
      pasteContext: "first",
      pastedFilesText: async () => "",
      attachmentTransform: () => new Promise((done) => (resolve = done)),
    })
    const notes = file("notes.txt", "text/plain")
    await wrapper.get("textarea").trigger("paste", { clipboardData: { files: [notes] } })
    await flushPromises()
    await wrapper.setProps({ pasteContext: "second" })
    resolve(notes)
    await flushPromises()
    expect(wrapper.emitted("update:attachments")).toBeUndefined()
  })

  it("attaches files when the host path callback rejects", async () => {
    const wrapper = mountComposer({
      pastedFilesText: () => Promise.reject(new Error("unavailable")),
    })
    await wrapper.get("textarea").trigger("paste", {
      clipboardData: { files: [file("notes.txt", "text/plain")] },
    })
    await flushPromises()
    expect(wrapper.emitted("update:attachments").at(-1)[0][0].name).toBe("notes.txt")
    expect(wrapper.emitted("update:modelValue")).toBeUndefined()
  })

  it("supports host-managed submit, input interception, suggestions, and compact actions", async () => {
    const wrapper = mount(ChatComposer, {
      props: {
        modelValue: "/help",
        labels: { ...labels, moreActions: "More actions" },
        managedSubmit: true,
        compactMode: true,
        ariaAutocomplete: "list",
        ariaExpanded: true,
        ariaControls: "slash-command-menu",
        inputRole: "combobox",
      },
      slots: { suggestions: '<div id="slash-command-menu">commands</div>' },
    })
    const textarea = wrapper.get("textarea")
    expect(textarea.attributes()).toMatchObject({
      "aria-autocomplete": "list",
      "aria-controls": "slash-command-menu",
      "aria-expanded": "true",
      role: "combobox",
    })
    await wrapper.get('button[aria-label="Send message"]').trigger("click")
    expect(wrapper.emitted("submit")).toEqual([[{ text: "/help", attachments: [] }]])
    expect(wrapper.emitted("update:modelValue")).toBeUndefined()

    await textarea.trigger("focus")
    await wrapper.get('button[aria-label="More actions"]').trigger("click")
    expect(wrapper.find(".kt-chat-composer__menu").exists()).toBe(true)
    await wrapper
      .find('.kt-chat-composer__menu button[aria-label="Compact context"]')
      .trigger("click")
    expect(wrapper.emitted("compact")).toHaveLength(1)
    expect(wrapper.find(".kt-chat-composer__menu").exists()).toBe(false)
  })

  it("lets a host keydown handler take precedence over built-in submission", async () => {
    const wrapper = mountComposer({
      modelValue: "/help",
      onKeydown: (event) => event.preventDefault(),
    })
    await wrapper.get("textarea").trigger("keydown", { key: "Enter" })
    expect(wrapper.emitted("submit")).toBeUndefined()
  })

  it("emits compact/clear and disables empty or globally disabled actions", async () => {
    const wrapper = mountComposer()
    expect(wrapper.get('button[aria-label="Send message"]').attributes()).toHaveProperty("disabled")
    await wrapper.get('button[aria-label="Compact context"]').trigger("click")
    await wrapper.get('button[aria-label="Clear context"]').trigger("click")
    expect(wrapper.emitted("compact")).toHaveLength(1)
    expect(wrapper.emitted("clear")).toHaveLength(1)
    await wrapper.setProps({ contextActionsDisabled: true })
    expect(wrapper.get('button[aria-label="Compact context"]').attributes()).toHaveProperty(
      "disabled",
    )
    expect(wrapper.get('button[aria-label="Clear context"]').attributes()).toHaveProperty(
      "disabled",
    )
    await wrapper.setProps({ disabled: true, modelValue: "text" })
    expect(wrapper.find("textarea").attributes()).toHaveProperty("disabled")
    expect(wrapper.get('button[aria-label="Send message"]').attributes()).toHaveProperty("disabled")
  })
})
