import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

const opened = vi.hoisted(() => [])
vi.mock("@/features/places/places", () => ({
  openPlace: (parts) => opened.push(parts.join("/")),
}))

import PointLayer from "@/features/pointing/PointLayer.vue"
import { end, point, progress, step } from "@/features/pointing/pointing"

const covered = ref(0)
vi.mock("@/platform/device/useSoftKeyboard", () => ({ useSoftKeyboard: () => ({ covered }) }))

let layer
let beat

/** A control of the page; `seen` false is one in a tab in the background. */
function put(html, seen = true) {
  const holder = document.createElement("div")
  holder.innerHTML = html
  document.body.append(holder)
  for (const one of holder.querySelectorAll("*"))
    one.getBoundingClientRect = () => ({
      left: 50,
      top: 50,
      right: 150,
      bottom: 80,
      width: seen ? 100 : 0,
      height: 30,
    })
  return holder
}
const show = async () => {
  await new Promise((go) => setTimeout(go))
  beat()
  await nextTick()
}
const find = (name) => document.querySelector(`[data-test="${name}"]`)
const shown = (name) => find(name) && find(name).style.display !== "none"
const click = async (selector) => {
  document.querySelector(selector).dispatchEvent(new MouseEvent("click", { bubbles: true }))
  await show()
}

beforeEach(() => {
  setActivePinia(createPinia())
  opened.length = 0
  let now = 0
  vi.stubGlobal("requestAnimationFrame", (run) => ((beat = run), 1))
  vi.stubGlobal("cancelAnimationFrame", () => {})
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }))
  vi.spyOn(performance, "now").mockImplementation(() => (now += 1000))
  Element.prototype.scrollIntoView = () => {}
  layer = mount(PointLayer)
})
afterEach(() => {
  covered.value = 0
  end()
  layer.unmount()
  document.body.innerHTML = ""
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("waits behind a dialog, and goes on when that is answered", async () => {
  put('<button data-control="history.delete" id="delete">Delete</button>')
  const row = put('<button data-control="history.more:two" id="two">More</button>')
  const steps = [
    { control: "history.delete", text: "Delete one" },
    { control: "history.more:two", text: "Now the other" },
  ]
  expect(point(steps)).toBe(true)
  await nextTick()
  await show()
  const dialog = put('<div role="dialog" aria-modal="true"><button id="yes">Yes</button></div>')
  await click("#delete")
  expect([step.value.text, shown("point-note")]).toEqual(["Now the other", false])
  await click("#yes")
  dialog.remove()
  await show()
  expect([step.value?.text, shown("point-note")]).toEqual(["Now the other", true])
  row.remove()
})

it("leaves out how to make what is there already", async () => {
  put('<button data-control="session.add-channel">+</button>')
  put('<button data-control="channel.open:team">#team</button>')
  const steps = [
    { control: "session.add-channel", text: "Make one", makes: "channel.open:" },
    { control: "session.create", text: "Name it", makes: "channel.open:" },
    { control: "channel.open:", text: "It stands here" },
  ]
  expect(point(steps)).toBe(true)
  await nextTick()
  await show()
  await show()
  await show()
  expect(find("point-note").textContent).toContain("It stands here")
})

it("leads through a setup that waits for the server, where the user already is", async () => {
  put('<button data-control="setup.way:address">Address</button>', false)
  put(
    '<button data-control="setup.way:address" id="way">Address</button><button id="other">Copy</button>',
  )
  const steps = [
    { control: "setup.way:address", text: "Your own", done: "click" },
    { control: "setup.value:address", text: "Where it is", done: "filled" },
    {
      control: "setup.models",
      text: "Pick one",
      done: "click",
      unless: ["setup.done", "setup.problem"],
    },
    { control: "setup.done", text: "It answered", done: "next" },
  ]
  expect(point(steps)).toBe(true)
  await nextTick()
  await show()
  // It is in view here, so the user is not led away to Settings.
  expect(opened).toEqual([])
  expect(find("point-note").textContent).toContain("Your own")

  await click("#way")
  // Nothing to frame yet: other things can be pressed, and the guide says that it waits.
  await click("#other")
  await show()
  expect(step.value.text).toBe("Where it is")
  expect(shown("point-note")).toBe(false)
  expect(find("point-wait")).not.toBeNull()

  put('<label data-control="setup.value:address"><input id="field"></label>')
  await show()
  expect(find("point-wait")).toBeNull()
  const field = document.querySelector("#field")
  field.value = "http://localhost:1/v1"
  field.dispatchEvent(new Event("change", { bubbles: true }))
  await show()
  expect(step.value.text).toBe("Pick one")

  // The server had only one model and took it: that step is not needed.
  put('<p data-control="setup.done">Hello</p>')
  await show()
  await show()
  expect(step.value.text).toBe("It answered")
  expect(progress.value).toEqual({ at: 3, of: 4 })
  find("point-next").click()
  await nextTick()
  expect(step.value).toBeNull()
  expect(opened).toEqual([])
})

it("shows first what has to be opened, when whoever made the guide left that out", async () => {
  const list = put('<button data-control="keys.unfold" id="more">More</button>')
  point([{ control: "key.field:openrouter", text: "Paste it here" }])
  await nextTick()
  await show()
  await show()
  expect(document.querySelector("[data-pointed]").id).toBe("more")
  expect(shown("point-note")).toBe(true)
  expect(find("point-note").textContent).not.toContain("Paste it here")
  await click("#more")
  put('<button data-control="key.edit:openrouter" id="edit">Set</button>')
  await show()
  expect(document.querySelector("[data-pointed]").id).toBe("edit")
  await click("#edit")
  put('<input data-control="key.field:openrouter" id="field">')
  await show()
  expect([...document.querySelectorAll("[data-pointed]")].map((one) => one.id)).toEqual(["field"])
  expect(find("point-note").textContent).toContain("Paste it here")
  expect(progress.value).toEqual({ at: 0, of: 1 })
  list.remove()
})

it("waits behind a tab that is open already, instead of asking to open it", async () => {
  const tab = put('<button data-control="gem.settings" id="tab">Settings</button>').firstChild
  point([{ control: "chat.add", text: "Connect it here" }])
  await nextTick()
  await show()
  await show()
  expect(document.querySelector("[data-pointed]")).toBe(tab)
  tab.setAttribute("aria-selected", "true")
  await show()
  await show()
  await show()
  expect(document.querySelector("[data-pointed]")).toBeNull()
  expect(find("point-wait")).not.toBeNull()
})

it("opens the place of a control that is not in view, and a click beside ends it", async () => {
  point([{ control: "keys.unfold", text: "Here", done: "click" }])
  expect(opened).toEqual(["settings/providers"])
  put('<button data-control="keys.unfold">More</button><button id="other">x</button>')
  await nextTick()
  await show()
  await click("#other")
  expect(step.value).toBeNull()
  expect(find("point-note")).toBeNull()
})

it("frames the part of the settings page that a setting has", async () => {
  const place = "settings/appearance/text-size"
  point([{ control: "setting:text-size", text: "Make it larger here", place }])
  expect(opened).toEqual(["settings/appearance"])
  put('<section data-place="look"></section>')
  const part = put('<section data-place="text-size"><button id="plus">+</button></section>')
  await nextTick()
  await show()
  await show()
  expect(document.querySelector("[data-pointed]")).toBe(part.firstChild)
  // The user tries the sizes; the guide stays until they are done.
  await click("#plus")
  expect(step.value.text).toBe("Make it larger here")
  find("point-next").click()
  expect(step.value).toBeNull()
})

it("brings its control back when the page pushes it away, not when the user scrolls", async () => {
  let brought = 0
  Element.prototype.scrollIntoView = () => (brought += 1)
  const button = put('<button data-control="keys.unfold">More</button>').firstChild
  point([{ control: "keys.unfold", text: "Here" }])
  await nextTick()
  await show()
  await show()
  expect(brought).toBe(1)
  const below = { left: 50, right: 150, width: 100, height: 30, top: 2000, bottom: 2030 }
  button.getBoundingClientRect = () => below
  await show()
  expect(brought).toBe(2)
  window.dispatchEvent(new Event("wheel"))
  await show()
  expect(brought).toBe(2)
})

it("keeps a field and its note above a keyboard that lies over the page", async () => {
  vi.stubGlobal("innerHeight", 844)
  const holder = put('<input data-control="provider.address" id="address">')
  const field = holder.querySelector("#address")
  let top = 600
  field.getBoundingClientRect = () => ({ left: 50, top, right: 300, bottom: top + 40, width: 250, height: 40 }) // prettier-ignore
  const brought = vi.fn()
  field.scrollIntoView = brought
  point([{ control: "provider.address", text: "The address", done: "filled" }])
  await nextTick()
  await show()
  await show()
  expect(brought).toHaveBeenCalledTimes(1)

  // Safari: the window stays as high as it was.
  covered.value = 336
  await show()
  expect(brought).toHaveBeenCalledTimes(2)
  top = 300
  await show()
  await show()
  expect(brought).toHaveBeenCalledTimes(2)
})

it("skips what only opens the next step, and goes on when something was chosen", async () => {
  put(
    '<button data-control="provider.add">Cancel</button><label data-control="provider.name"><input></label>',
  )
  const list = put('<div data-control="model.found"><input id="search"><b id="row">m</b></div>')
  put(
    '<ul class="el-popper"><li id="option">x</li></ul><button data-control="model.save">Save</button>',
  )
  point([
    { control: "provider.add", text: "open" },
    { control: "provider.name", text: "name", done: "next" },
    { control: "model.found", text: "choose" },
    { control: "model.save", text: "save" },
  ])
  await nextTick()
  await show()
  await show()
  // The form is open already; its button would close it now.
  expect(step.value.text).toBe("name")
  find("point-next").click()
  await show()
  await show()
  await click("#search")
  await click("#option")
  expect(step.value.text).toBe("choose")
  list.remove()
  await show()
  expect(step.value.text).toBe("save")
})

it("waits for a control that comes back, though a later one was there all the time", async () => {
  const box = put('<div data-control="studio.say"><textarea></textarea></div>')
  put('<button data-control="studio.try">Try</button>')
  point([
    { control: "studio.say", text: "say" },
    { control: "studio.back", text: "back", done: "next" },
    { control: "studio.try", text: "try" },
  ])
  await nextTick()
  await show()
  box.remove()
  await show()
  await show()
  expect(step.value.text).toBe("say")
  put('<button data-control="studio.back">Back</button>')
  await show()
  expect(step.value.text).toBe("back")
})

it("goes on when what was only shown is used and leaves, and with any one of a kind", async () => {
  const back = put('<button data-control="studio.back" id="back">Back</button>')
  put(
    '<button data-control="studio.put:read">read</button><button data-control="studio.put:grep" id="grep">grep</button>',
  )
  point([
    { control: "studio.back", text: "back", done: "next" },
    { control: "studio.put:", text: "put" },
    { control: "studio.run", text: "run" },
  ])
  await nextTick()
  await show()
  await click("#back")
  expect(step.value.text).toBe("back")
  back.remove()
  await show()
  expect(step.value.text).toBe("put")
  await show()
  await click("#grep")
  expect(step.value.text).toBe("run")
})

it("takes no guide with a control that no page has", () => {
  expect(
    point([
      { control: "keys.unfold", text: "a", done: "click" },
      { control: "nowhere", text: "b", done: "next" },
    ]),
  ).toBe(false)
  expect(step.value).toBeNull()
})

it("marks the control that can be used, not the same one on a page that lies under it", async () => {
  const under = put(`<div inert><div data-control="session.say"></div></div>`)
  const over = put(`<div data-control="session.say"></div>`)
  point([{ control: "session.say", text: "Write here." }])
  await show()
  expect(over.querySelector("[data-pointed]")).toBeTruthy()
  expect(under.querySelector("[data-pointed]")).toBeNull()
})
