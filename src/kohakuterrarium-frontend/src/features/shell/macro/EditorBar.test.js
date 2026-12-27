import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, expect, it } from "vitest"

import ServerSilentBar from "@/features/shell/macro/ServerSilentBar.vue"
import { watchApp } from "@/platform/desktop/vscode/app"
import { watchAway } from "@/platform/desktop/vscode/away"
import { useHostsStore } from "@/platform/hosts/hosts"
import { watchVersions } from "@/platform/desktop/vscode/versions"
import { serverSilent } from "@/platform/ws/serverSilent"

import EditorBar from "./EditorBar.vue"

let heard
let stop
let bar

function open(kt, made) {
  heard = {}
  window.ktEditor = {
    versions: { kt, made },
    on: (kind, listener) => {
      heard[kind] = listener
      return () => {}
    },
  }
  stop = watchVersions()
  bar = mount(EditorBar)
}

const line = () => (bar.find("[data-test=editor-bar]").exists() ? bar.text() : "")

async function missingIn(version) {
  window.dispatchEvent(new CustomEvent("kt:unknown-route", { detail: { version } }))
  await nextTick()
}

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  bar.unmount()
  stop()
  delete window.ktEditor
  localStorage.clear()
})

it.each([
  ["3.0.0", "3.0.0", false, true],
  ["3.0.0", "3.10.0", false, true],
  ["3.10.0", "3.9.0", false, false],
  ["2.9.0", "3.0.0", true, true],
  ["4.0.0.dev1", "3.9.9", true, false],
])("KT %s with the page of %s", async (kt, made, atOnce, updateKt) => {
  open(kt, made)
  expect(line() !== "").toBe(atOnce)
  await missingIn(kt)
  expect(line().includes("Update KohakuTerrarium")).toBe(updateKt)
})

it("goes when closed, or when KT comes back in a version that fits", async () => {
  open("2.9.0", "3.0.0")
  await bar.get("[data-test=editor-bar-close]").trigger("click")
  await missingIn("2.9.0")
  expect(line()).toBe("")

  await missingIn("2.9.1")
  expect(line()).toContain("2.9.1")
  window.ktEditor.versions = { kt: "3.0.0", made: "3.0.0" }
  heard.server()
  await nextTick()
  expect(line()).toBe("")
})

it("says that KT runs elsewhere, until it is closed or one runs here", async () => {
  open("3.0.0", "3.0.0")
  const told = []
  Object.assign(window.ktEditor, {
    here: false,
    server: "http://a:1",
    tell: (kind) => told.push(kind),
  })
  const stopAway = watchAway()
  await nextTick()
  expect(line()).toContain("another computer")
  await bar.get("[data-test=editor-bar-start]").trigger("click")
  expect(told).toEqual(["start"])
  await bar.get("[data-test=editor-bar-close]").trigger("click")
  expect(line()).toBe("")

  window.ktEditor.server = "http://b:1"
  heard.server()
  await nextTick()
  expect(line()).not.toBe("")
  Object.assign(window.ktEditor, { here: true, server: "http://c:1" })
  heard.server()
  await nextTick()
  expect(line()).toBe("")
  stopAway()
})

it("says that KT is the one of the desktop app, and offers another when that is gone", async () => {
  open("3.0.0", "3.0.0")
  const told = []
  const become = async (app) => {
    window.ktEditor.app = app
    heard.server()
    await nextTick()
  }
  Object.assign(window.ktEditor, { app: "runs", tell: (kind) => told.push(kind) })
  let stopApp = watchApp()
  await nextTick()
  expect(line()).toContain("desktop app")
  expect(bar.find("[data-test=editor-bar-start]").exists()).toBe(false)
  await bar.get("[data-test=editor-bar-close]").trigger("click")
  expect(line()).toBe("")

  // The bar about a silent server stands at the same place: one of them at a time.
  const silent = mount(ServerSilentBar)
  serverSilent.value = true
  await become("gone")
  expect(silent.html()).not.toContain("server-silent")
  await bar.get("[data-test=editor-bar-start]").trigger("click")
  expect(told).toEqual(["start"])
  await bar.get("[data-test=editor-bar-close]").trigger("click")
  expect(line()).toBe("")
  expect(silent.html()).toContain("server-silent")
  // Who closed KT reads how to start it where this page looks for it.
  const hosts = useHostsStore()
  const starts = async (url) => {
    hosts.$patch({ hosts: [{ id: "kt", name: "kt", url }], activeHostId: "kt" })
    serverSilent.value = true
    await nextTick()
    return silent
      .get("[data-test=server-silent-start]")
      .text()
      .match(/kt serve start( --port \d+)?/)[0]
  }
  expect(await starts("http://127.0.0.1:9001")).toBe("kt serve start --port 9001")
  expect(await starts("http://127.0.0.1:8001")).toBe("kt serve start")
  expect(await starts("https://kt.example")).toBe("kt serve start")
  hosts.$patch({ hosts: [], activeHostId: null })
  serverSilent.value = false
  silent.unmount()
  await become("runs")
  expect(line()).toBe("")
  await become("gone")
  expect(line()).not.toBe("")

  // What was closed about the app that runs stays closed on this device.
  stopApp()
  window.ktEditor.app = "runs"
  stopApp = watchApp()
  await nextTick()
  expect(line()).toBe("")
  stopApp()
})
