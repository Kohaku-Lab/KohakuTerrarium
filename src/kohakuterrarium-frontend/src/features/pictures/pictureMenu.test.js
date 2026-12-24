/** A right-click on a picture in the app: what reaches the clipboard, the disk and the new window. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import { installPictureMenu } from "./pictureMenu"

const BYTES = "AQIDBA=="
const PICTURE = `data:image/png;base64,${BYTES}`

const row = (id) => document.querySelector(`[data-test="picture-${id}"]`)
const menu = () => document.querySelector('[data-test="picture-menu"]')

function rightClick(selector) {
  const event = new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: 9 })
  document.querySelector(selector).dispatchEvent(event)
  return event.defaultPrevented
}

async function choose(id) {
  rightClick("img")
  await vi.waitFor(() => expect(menu()).toBeTruthy())
  row(id).click()
  await flushPromises()
}

/** A desktop shell that keeps what the page hands it. */
function shell(kind, operations) {
  if (kind === "pywebview") window.pywebview = { api: operations }
  else
    window.__TAURI_INTERNALS__ = {
      invoke: async (name, { args = [] } = {}) => {
        if (!operations[name]) throw new Error(`Command ${name} not found`)
        return operations[name](...args)
      },
    }
}

/** The server of the pictures; its files are of the page's own `Blob`. */
async function read(address) {
  const [, type, data] = /^data:(.+);base64,(.+)$/.exec(address)
  const file = new Blob([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], { type })
  return { ok: true, blob: async () => file }
}

let uninstall
let handled

// The menu loads at its first use.
beforeAll(() => import("./PictureMenu.vue"), 30_000)

beforeEach(() => {
  vi.stubGlobal("fetch", read)
  setActivePinia(createPinia())
  handled = 0
  document.body.innerHTML = `
    <div id="row"><img src="${PICTURE}" alt="A cat: asleep" /></div>
    <span><img id="face" src="${PICTURE}" data-kt-decor /></span>
    <canvas id="drawing"></canvas>`
  document.getElementById("row").addEventListener("contextmenu", () => handled++)
  uninstall = installPictureMenu()
})

afterEach(() => {
  uninstall()
  document.body.innerHTML = ""
  delete window.pywebview
  delete window.__TAURI_INTERNALS__
  vi.unstubAllGlobals()
})

describe.each(["tauri", "pywebview"])("in %s", (kind) => {
  it("saves the bytes of the picture under its name", async () => {
    const disk = {}
    shell(kind, {
      save_picture: async ({ fileName, data }) => {
        disk[fileName] = data
        return { ok: true }
      },
    })
    await choose("save")
    await vi.waitFor(() => expect(disk).toEqual({ "A cat_ asleep.png": BYTES }))
    expect(menu()).toBeNull()
    expect(handled).toBe(0)
  })

  it("opens it in a window of its own", async () => {
    const windows = []
    shell(kind, { open_picture_window: async (spec) => windows.push(spec) > 0 })
    await choose("window")
    await vi.waitFor(() => expect(windows).toHaveLength(1))
    expect(windows[0]).toMatchObject({ type: "image/png", data: BYTES, dark: false })
    expect(document.querySelector("[data-kt-image-lightbox]")).toBeNull()
  })
})

it("copies the picture", async () => {
  shell("tauri", {})
  let clipboard = null
  vi.stubGlobal(
    "ClipboardItem",
    class {
      constructor(types) {
        this.types = types
      }
    },
  )
  vi.stubGlobal("navigator", {
    clipboard: { write: async ([item]) => (clipboard = await item.types["image/png"]) },
  })
  await choose("copy")
  await vi.waitFor(() => expect(clipboard?.size).toBe(4))
  expect(clipboard.type).toBe("image/png")
})

it("shows the picture in the app where the shell is older than the page", async () => {
  shell("tauri", {})
  await choose("window")
  await vi.waitFor(() =>
    expect(document.querySelector("[data-kt-image-lightbox] img")?.src).toBe(PICTURE),
  )
  document.querySelector("[data-kt-image-lightbox]").__ktClose()
})

it("leaves a browser its own menu, and KT's look and drawings without one", () => {
  expect(rightClick("img")).toBe(false)
  shell("tauri", {})
  expect(rightClick("#face")).toBe(false)
  expect(rightClick("#drawing")).toBe(false)
})
