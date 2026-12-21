import assert from "node:assert/strict"
import { readFile } from "node:fs/promises"
import { test } from "node:test"
import { JSDOM } from "jsdom"

const script = await readFile(
  new URL("../../../packaging/desktop/src-tauri/src/page_drop.js", import.meta.url),
  "utf8",
)
const FILES = ["Files"]
const PICTURE = ["text/uri-list", "text/html", "Files"]
const PROJECT = ["application/x-kt-project-drag"]
const FILES_OVER_FRAME = "kt:files-over-frame"

function openPage({ url = "http://127.0.0.1:8001/", bridge = true, post } = {}) {
  const dom = new JSDOM(
    '<main><div id="row" draggable="true">row</div><textarea id="box"></textarea><input id="line"><p contenteditable><b id="rich"></b></p></main><iframe></iframe>',
    { runScripts: "outside-only", url },
  )
  const { window } = dom
  window.devicePixelRatio = 1.5
  const posted = []
  window.chrome = { webview: {} }
  if (bridge) {
    window.chrome.webview.postMessageWithAdditionalObjects =
      post || ((...message) => posted.push(message))
  }
  window.eval(script)
  const phases = []
  window.addEventListener("kt:desktop-file-drop", ({ detail }) =>
    phases.push(JSON.parse(JSON.stringify(detail))),
  )
  const seen = []
  for (const type of ["dragenter", "dragover", "dragleave", "drop"]) {
    window.document.body.addEventListener(type, () => seen.push(type))
  }

  function fire(type, types, { on = "main", files = [], ...fields } = {}) {
    const event = new window.Event(type, { bubbles: true, cancelable: true })
    const dataTransfer = { types, files, dropEffect: "unset" }
    Object.assign(event, { dataTransfer, clientX: 100, clientY: 20, relatedTarget: null }, fields)
    window.document.querySelector(on).dispatchEvent(event)
    return event
  }
  const shielded = () => {
    const shield = window.document.getElementById("kt-page-drop-shield")
    return !!shield && window.getComputedStyle(shield).position === "fixed"
  }
  const names = () => phases.map(({ phase }) => phase)
  const movePointer = () =>
    window.document.body.dispatchEvent(new window.Event("pointermove", { bubbles: true }))
  const pressPointer = () =>
    window.document.body.dispatchEvent(new window.Event("pointerdown", { bubbles: true }))
  return { window, posted, phases, names, seen, fire, shielded, movePointer, pressPointer }
}

/** Deliver `data` to `page` from the window `source`, as WebView2 sends it. */
function reported(page, source, data = FILES_OVER_FRAME) {
  const event = new page.window.MessageEvent("message", { data })
  Object.defineProperty(event, "source", { value: source })
  page.window.dispatchEvent(event)
}

/** Run the script in the page's iframe and drag `types` into it; the page has been told by then. */
async function dragIntoFrame(page, types) {
  const frame = page.window.document.querySelector("iframe").contentWindow
  frame.eval(script)
  // jsdom leaves `source` empty, so the frame's postMessage arrives as this frame sent it.
  page.window.postMessage = (data) => reported(page, frame, data)
  const event = new frame.Event("dragenter", { bubbles: true, cancelable: true })
  event.dataTransfer = { types, files: [] }
  frame.document.body.dispatchEvent(event)
  await new Promise((resolve) => setTimeout(resolve, 20))
  return event
}

test("a file drag is announced in physical pixels and its files are posted to the shell", () => {
  const page = openPage()
  const files = [{ name: "a.txt" }]

  assert.equal(page.fire("dragenter", FILES).dataTransfer.dropEffect, "copy")
  const over = page.fire("dragover", FILES)
  assert.equal(over.defaultPrevented, true)
  assert.equal(over.dataTransfer.dropEffect, "copy")
  assert.equal(page.shielded(), true)
  assert.equal(page.fire("drop", FILES, { files }).defaultPrevented, true)

  assert.deepEqual(page.phases, [
    { phase: "enter", paths: [], x: 150, y: 30 },
    { phase: "over", paths: [], x: 150, y: 30 },
    { phase: "leave", paths: [], x: 0, y: 0 },
  ])
  assert.equal(page.posted.length, 1)
  assert.equal(page.posted[0][0], '{"ktFileDrop":{"x":150,"y":30}}', "text, not an object")
  assert.equal(page.posted[0][1], files)
  assert.equal(page.shielded(), false)
  assert.deepEqual(page.seen, [], "the page's browser upload handlers must not run as well")
})

test("a file drag leaves once, when the pointer leaves the window", () => {
  const page = openPage()
  page.fire("dragenter", FILES)
  page.fire("dragleave", FILES, { relatedTarget: page.window.document.body })
  assert.equal(page.shielded(), true)
  page.fire("dragleave", FILES)
  assert.deepEqual(page.seen, [], "the page's own drop hint must not see half a drag")
  page.fire("dragleave", FILES)

  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.shielded(), false)
})

test("a file drag whose end never arrives is over once the pointer moves", () => {
  const page = openPage()
  page.fire("dragenter", FILES)
  page.movePointer()
  page.movePointer()

  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.shielded(), false)
})

test("files that enter the window over a frame are handed to the page", async () => {
  const page = openPage()
  const event = await dragIntoFrame(page, FILES)
  assert.equal(event.defaultPrevented, false)
  assert.equal(page.shielded(), true)
  assert.deepEqual(page.names(), [], "the page has not seen the pointer yet")

  page.fire("dragenter", FILES, { on: "#kt-page-drop-shield" })
  page.fire("drop", FILES, { on: "#kt-page-drop-shield" })
  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.posted.length, 1)
  assert.equal(page.shielded(), false)
})

test("a drag that only touched a frame leaves no shield behind", async () => {
  const page = openPage()
  await dragIntoFrame(page, PICTURE)
  assert.equal(page.shielded(), false, "a picture is no file drag")
  assert.deepEqual(page.names(), [])

  await dragIntoFrame(page, FILES)
  assert.equal(page.shielded(), true)
  page.movePointer()
  assert.equal(page.shielded(), false)
  assert.deepEqual(page.names(), [])
})

for (const [name, leave] of [
  ["a pointer move", (page) => page.movePointer()],
  ["a pointer down", (page) => page.pressPointer()],
]) {
  test(`a frame whose report no drag follows is distrusted after ${name}`, async () => {
    const page = openPage()
    await dragIntoFrame(page, FILES)
    assert.equal(page.shielded(), true)

    leave(page)
    assert.equal(page.shielded(), false)
    assert.deepEqual(page.names(), [], "a report that no drag follows announces nothing")

    await dragIntoFrame(page, FILES)
    assert.equal(page.shielded(), false)
  })
}

test("a frame whose report a drag confirmed is still believed", async () => {
  const page = openPage()
  await dragIntoFrame(page, FILES)
  page.fire("dragenter", FILES, { on: "#kt-page-drop-shield" })
  page.fire("drop", FILES, { on: "#kt-page-drop-shield" })
  page.movePointer()
  assert.equal(page.shielded(), false)

  await dragIntoFrame(page, FILES)
  assert.equal(page.shielded(), true, "the confirmed frame still raises the shield")

  page.movePointer()
  await dragIntoFrame(page, FILES)
  assert.equal(page.shielded(), false, "without a confirming drag it is distrusted after all")
})

test("a frame nested in a frame is believed and distrusted as the frame of the page around it", async () => {
  const page = openPage()
  const frame = page.window.document.querySelector("iframe").contentWindow
  frame.document.body.innerHTML = "<iframe></iframe>"
  const inner = frame.document.querySelector("iframe").contentWindow

  reported(page, inner)
  assert.equal(page.shielded(), true, "a nested frame's report is a frame of this page")
  page.movePointer()
  assert.equal(page.shielded(), false)
  assert.deepEqual(page.names(), [])

  reported(page, frame)
  assert.equal(page.shielded(), false, "the frame around the reporter is distrusted with it")

  const second = page.window.document.createElement("iframe")
  page.window.document.body.append(second)
  reported(page, second.contentWindow)
  assert.equal(page.shielded(), true, "another frame of the page is unaffected")
})

test("a report from the page, from no window or from another page raises no shield", () => {
  const page = openPage()
  const other = new JSDOM("<!doctype html>", { url: "http://127.0.0.1:8001/" })
  for (const [name, source] of [
    ["the page itself", page.window],
    ["no window", null],
    ["another page", other.window],
  ]) {
    reported(page, source)
    assert.equal(page.shielded(), false, name)
  }
})

test("a file that comes with its address is still a dropped file", () => {
  const page = openPage()
  const types = ["text/uri-list", "Files"]
  page.fire("dragenter", types)
  page.fire("drop", types)

  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.posted.length, 1)
  assert.deepEqual(page.seen, [])
})

test("dropping something that is no file on disk only ends the drag", () => {
  const page = openPage({
    post: () => {
      throw new TypeError("additional File object is not a file on the disk")
    },
  })
  const errors = []
  page.window.addEventListener("error", (event) => errors.push(event.message))
  page.window.console.warn = () => {}
  page.fire("dragenter", FILES)
  page.fire("drop", FILES)

  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.shielded(), false)
  assert.deepEqual(errors, [])
})

test("a drag inside the page reaches the page untouched", () => {
  const page = openPage()
  const row = { on: "#row" }
  page.fire("dragstart", PROJECT, row)
  for (const type of ["dragenter", "dragover", "dragleave", "drop"]) {
    const event = page.fire(type, PROJECT, row)
    assert.equal(event.defaultPrevented, false, type)
    assert.equal(event.dataTransfer.dropEffect, "unset", type)
  }

  assert.deepEqual(page.seen, ["dragenter", "dragover", "dragleave", "drop"])
  assert.deepEqual(page.phases, [])
  assert.deepEqual(page.posted, [])
})

test("a picture of the page is not taken for a dropped file", () => {
  const page = openPage()
  page.fire("dragstart", PICTURE)
  page.fire("dragover", PICTURE)
  page.fire("dragover", FILES)
  page.fire("drop", FILES)

  assert.deepEqual(page.seen, ["dragover", "dragover", "drop"])
  assert.deepEqual(page.phases, [])
})

for (const [name, end] of [
  ["dragend", (page) => page.fire("dragend", PROJECT)],
  ["a pointer move, when the dragged element is gone", (page) => page.movePointer()],
]) {
  test(`files are recognized again after an own drag ended with ${name}`, () => {
    const page = openPage()
    page.fire("dragstart", PROJECT, { on: "#row" })
    end(page)
    page.fire("dragenter", FILES)
    assert.equal(page.phases.length, 1)
  })
}

test("a row the page hands to the native file drag can be dropped back as a file", () => {
  const page = openPage()
  page.window.document
    .querySelector("#row")
    .addEventListener("dragstart", (event) => event.preventDefault())
  page.fire("dragstart", [], { on: "#row" })
  page.fire("dragenter", FILES)
  page.fire("drop", FILES)

  assert.deepEqual(page.names(), ["enter", "leave"])
  assert.equal(page.posted.length, 1)
})

test("a link or picture from another program is refused unless something accepts it", () => {
  const page = openPage()
  const refused = page.fire("dragover", PICTURE)
  assert.equal(refused.defaultPrevented, true)
  assert.equal(refused.dataTransfer.dropEffect, "none")

  for (const on of ["#box", "#line", "#rich"]) {
    assert.equal(page.fire("dragover", ["text/plain"], { on }).defaultPrevented, false, on)
  }

  const row = page.window.document.querySelector("#row")
  row.addEventListener("dragover", (event) => event.preventDefault())
  assert.equal(page.fire("dragover", PICTURE, { on: "#row" }).dataTransfer.dropEffect, "unset")
  assert.deepEqual(page.phases, [])
})

for (const [name, options] of [
  ["another origin", { url: "https://example.test/" }],
  ["a WebView without file messages", { bridge: false }],
]) {
  test(`nothing changes on ${name}`, () => {
    const page = openPage(options)
    const event = page.fire("dragover", FILES)
    assert.equal(event.defaultPrevented, false)
    assert.deepEqual(page.seen, ["dragover"])
    assert.deepEqual(page.phases, [])
  })
}
