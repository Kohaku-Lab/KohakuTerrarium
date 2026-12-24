import { afterEach, beforeEach, describe, expect, it } from "vitest"
import { effectScope } from "vue"

import { noteSaved, registerUnsaved, unsavedKinds, watchTyping } from "./unsavedWork"

let stop
beforeEach(() => {
  localStorage.clear()
  document.body.innerHTML = ""
  stop = watchTyping()
})
afterEach(() => stop())

function type(html, text) {
  const host = document.createElement("section")
  host.innerHTML = html
  document.body.append(host)
  const field = host.querySelector("input, textarea")
  field.dispatchEvent(new FocusEvent("focusin", { bubbles: true }))
  field.value = text
  return { host, field }
}

const saved = (data, method = "put") =>
  noteSaved({ config: { method, data: JSON.stringify(data) } })

describe("work that registers itself", () => {
  it("is named in a fixed order, once per kind, while its test says so", () => {
    let files = true
    const ends = [
      registerUnsaved("files", () => files),
      registerUnsaved("files", () => true),
      registerUnsaved("attachments", () => true),
      registerUnsaved("drives", () => false),
    ]
    expect(unsavedKinds()).toEqual(["attachments", "files"])
    ends[1]()
    files = false
    expect(unsavedKinds()).toEqual(["attachments"])
    ends.forEach((end) => end())
    expect(unsavedKinds()).toEqual([])
  })

  it("ends with the scope that registered it", () => {
    const scope = effectScope()
    scope.run(() => registerUnsaved("studio", () => true))
    expect(unsavedKinds()).toEqual(["studio"])
    scope.stop()
    expect(unsavedKinds()).toEqual([])
  })
})

describe("text typed into a field", () => {
  it("counts until the field is gone", () => {
    const { host } = type("<input>", "my key")
    expect(unsavedKinds()).toEqual(["form"])
    host.remove()
    expect(unsavedKinds()).toEqual([])
  })

  it("counts in a view that is kept while another one shows", () => {
    const { host } = type("<input>", "half a form")
    document.createElement("div").append(host)
    expect(unsavedKinds()).toEqual(["form"])
  })

  it("does not count when nothing was changed or all was cleared", () => {
    type('<input value="as before">', "as before")
    type('<input value="old">', "  ")
    expect(unsavedKinds()).toEqual([])
  })

  it.each([
    ["a search field", '<input type="search">'],
    ["a filter", '<input placeholder="Filter modules…">'],
    ["a filter in another language", '<input placeholder="モデルを検索">'],
    ["a checkbox", '<input type="checkbox">'],
    ["the message being edited", '<div class="message-edit-form"><textarea></textarea></div>'],
    ["a field whose text is kept", "<div data-kept-typing><input></div>"],
    ["a code editor", '<div class="monaco-editor"><textarea></textarea></div>'],
  ])("does not count in %s", (_name, html) => {
    type(html, "typed")
    expect(unsavedKinds()).toEqual([])
  })

  it("does not count when it is kept as a draft", () => {
    const { field } = type("<textarea></textarea>", "hello")
    localStorage.setItem("kt.chat.draft.s1.main", "hello")
    expect(unsavedKinds()).toEqual([])
    field.value = "hello there"
    expect(unsavedKinds()).toEqual(["form"])
  })

  it("does not count once a request saved it, and counts again when changed", () => {
    const { field } = type("<input>", " 42 ")
    saved({ limits: [{ turns: 41 }] })
    expect(unsavedKinds()).toEqual(["form"])
    saved({ turns: 42 }, "get")
    expect(unsavedKinds()).toEqual(["form"])
    saved({ limits: [{ turns: 42 }] })
    expect(unsavedKinds()).toEqual([])
    field.value = "43"
    expect(unsavedKinds()).toEqual(["form"])
  })
})
