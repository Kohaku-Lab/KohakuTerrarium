import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({
  delete: vi.fn(),
  describeDeletion: vi.fn(),
  deleteSeveral: vi.fn(),
  describeDeletions: vi.fn(),
}))
const messages = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), confirm: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ sessionAPI: api }))
vi.mock("element-plus", () => ({
  ElMessage: { success: messages.success, error: messages.error },
  ElMessageBox: { confirm: messages.confirm },
}))

import { useI18n } from "@/platform/i18n/i18n"
import { useSessionDeleteStore } from "@/state/sessions/saved/sessionDelete"
import { useTabsStore } from "@/state/tabs/tabs"
import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import { deleteSession, deleteSessions } from "./deleteSession"

const nothing = {
  files: 0,
  bytes: 0,
  shown_elsewhere: false,
  desks: 0,
  pearls: 0,
  node: "",
  node_away: false,
}
const part = (question, name) => question.find(`[data-test="delete-${name}"]`)

/** Delete `s1`, whose question is answered by `answer` once it shows what the server says. */
async function ask(about, answer = () => {}, live = false) {
  if (about) api.describeDeletion.mockResolvedValueOnce({ ...nothing, ...about })
  else api.describeDeletion.mockRejectedValueOnce(new Error("404"))
  messages.confirm.mockImplementationOnce(async (message) => {
    const question = mount({ render: () => message })
    expect(question.text()).toContain('Delete the session "s1"?')
    await flushPromises()
    await answer(question)
    question.unmount()
  })
  return deleteSession(useI18n().t, { name: "s1", live })
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  api.delete.mockResolvedValue({ status: "deleted", artifacts: "none", node_waits: false })
})

describe("deleting several sessions", () => {
  const sessions = ["a", "b", "c", "d", "e", "f", "g"].map((name) => ({
    name,
    label: `Row ${name}`,
  }))
  sessions[1].live = true

  it("asks once for all, and leaves what could not be deleted as it was", async () => {
    keepText("a", "pearl:bay:p1", {
      basedOn: "v1",
      title: "Shopping",
      content: "flour",
      waits: true,
    })
    keepText("b", "pearl:bay:p2", { basedOn: "v1", title: "Letter", content: "Dear", waits: true })
    const tabs = useTabsStore()
    tabs.openTab({ id: "of a", kind: "session-viewer", name: "a" })
    tabs.openTab({ id: "of b", kind: "session-viewer", name: "b" })
    api.describeDeletions.mockResolvedValueOnce({ ...nothing, files: 3, bytes: 10 })
    api.deleteSeveral.mockImplementationOnce(async (_names, _chosen, onStatus) => {
      onStatus({ phase: "starting", done: null })
      onStatus({ phase: "deleting", done: 4 })
      return {
        deleted: ["a", "c", "d", "e", "f", "g"],
        failed: [{ name: "b", error: "in use" }],
        artifacts: "kept",
      }
    })
    messages.confirm.mockImplementationOnce(async (message) => {
      const question = mount({ render: () => message })
      await flushPromises()
      expect(question.text()).toContain("Delete these 7 sessions?")
      expect(part(question, "names").text()).toContain("Row e")
      expect(part(question, "names").text()).toContain("2 more")
      expect(part(question, "running").text()).toContain("One of them")
      expect(part(question, "unsaved").text()).toMatch(/Shopping.*Letter/)
      expect(part(question, "files").text()).toContain("(3, 10 B)")
      expect(part(question, "files").find("input").element.checked).toBe(false)
      question.unmount()
    })
    const steps = []
    const left = await deleteSessions(useI18n().t, sessions, (step) => steps.push(step?.done))
    expect(left).toEqual(["b"])
    expect(steps).toEqual([0, 0, 4, undefined])
    expect(messages.confirm).toHaveBeenCalledTimes(1)
    const names = sessions.map((one) => one.name)
    expect(api.deleteSeveral.mock.calls.map((call) => call.slice(0, 2))).toEqual([
      [names, { artifacts: false }],
    ])
    expect([readTexts("a"), Object.keys(readTexts("b"))]).toEqual([{}, ["pearl:bay:p2"]])
    expect([tabs.byId["of a"], Boolean(tabs.byId["of b"])]).toEqual([undefined, true])
    expect(messages.error).toHaveBeenCalledWith(expect.stringMatching(/Row b.*in use/))
  })

  it("deletes none when the question is closed", async () => {
    api.describeDeletions.mockResolvedValue(nothing)
    messages.confirm.mockRejectedValueOnce(new Error("cancel"))
    expect(await deleteSessions(useI18n().t, sessions)).toBe(null)
    expect(api.deleteSeveral).not.toHaveBeenCalled()
  })
})

describe("deleting a session", () => {
  it("keeps the files unless the box is ticked", async () => {
    api.delete.mockResolvedValueOnce({ artifacts: "kept" })
    const done = await ask({ files: 12, bytes: 3 * 1024 * 1024 }, (question) => {
      expect(part(question, "files").text()).toContain("(12, 3.0 MB)")
      expect(part(question, "files").find("input").element.checked).toBe(false)
    })
    expect(done).toBe(true)
    expect(api.delete).toHaveBeenCalledExactlyOnceWith("s1", { artifacts: false })
    expect(messages.success).toHaveBeenCalledWith("Session deleted; its files stay on the disk")
    // Other lists of this window drop it.
    expect(useSessionDeleteStore().completed).toEqual({ names: ["s1"] })
  })

  it.each([true, false])("says that it runs only when it does: %s", async (live) => {
    await ask({}, (question) => expect(part(question, "running").exists()).toBe(live), live)
  })

  it("deletes them when it is, and starts without the tick the next time", async () => {
    await ask({ files: 1, bytes: 10 }, (question) =>
      part(question, "files").find("input").setValue(true),
    )
    expect(api.delete).toHaveBeenLastCalledWith("s1", { artifacts: true })
    expect(messages.success).toHaveBeenCalledWith("Session deleted")
    await ask({ files: 1, bytes: 10 })
    expect(api.delete).toHaveBeenLastCalledWith("s1", { artifacts: false })
  })

  it("closes every tab of it, and none of another session", async () => {
    const tabs = useTabsStore()
    for (const tab of [
      { id: "chat", kind: "attach", target: "graph_1", saved_name: "s1" },
      { id: "never ran", kind: "attach", target: "s1" },
      { id: "inspector", kind: "inspector", target: "graph_1", saved_name: "s1" },
      { id: "viewer", kind: "session-viewer", name: "s1" },
      { id: "other", kind: "attach", target: "graph_2", saved_name: "s2" },
      { id: "history", kind: "history", target: "s1" },
    ])
      tabs.openTab(tab)
    api.delete.mockRejectedValueOnce(new Error("busy"))
    await ask({})
    expect(Object.keys(tabs.byId)).toContain("chat")
    await ask({})
    const left = Object.keys(tabs.byId)
    expect(left).toEqual(expect.arrayContaining(["other", "history"]))
    for (const gone of ["chat", "never ran", "inspector", "viewer"])
      expect(left).not.toContain(gone)
  })

  it("asks with the name of the row and deletes by the saved name", async () => {
    api.describeDeletion.mockResolvedValueOnce(nothing)
    messages.confirm.mockImplementationOnce(async (message) => {
      const question = mount({ render: () => message })
      expect(question.text()).toContain('Delete the session "bright-comet"?')
      question.unmount()
    })
    await deleteSession(useI18n().t, { name: "assistant_e907267a", label: "bright-comet" })
    expect(api.describeDeletion).toHaveBeenLastCalledWith("assistant_e907267a")
    expect(api.delete).toHaveBeenLastCalledWith("assistant_e907267a", { artifacts: false })
  })

  it("names what is written in its pearls and not saved, which goes with it", async () => {
    const text = { basedOn: "v1", title: "Shopping", content: "flour", waits: true }
    keepText("s1", "pearl:bay:p1", text)
    keepText("s2", "pearl:bay:p2", text)
    api.delete.mockRejectedValueOnce(new Error("in use"))
    await ask({}, (question) => {
      expect(part(question, "unsaved").text()).toContain("Shopping")
    })
    expect(readTexts("s1")).toEqual({ "pearl:bay:p1": text })
    await ask({})
    expect(readTexts("s1")).toEqual({})
    expect(readTexts("s2")).toEqual({ "pearl:bay:p2": text })
    await ask({}, (question) => expect(part(question, "unsaved").exists()).toBe(false))
  })

  it("shows a box only where it does something", async () => {
    await ask({}, (question) => {
      for (const name of ["files", "files-shared", "pearls", "machine"])
        expect(part(question, name).exists()).toBe(false)
    })
    await ask({ files: 2, shown_elsewhere: true, pearls: 1 }, (question) => {
      expect(part(question, "files").exists()).toBe(false)
      expect(part(question, "files-shared").text()).toContain("stay on the disk")
      expect(part(question, "pearls").text()).toContain("Its pearl goes")
    })
    await ask({ pearls: 12 }, (question) => {
      expect(part(question, "pearls").text()).toContain("12 pearls")
    })
    await ask(null, (question) => expect(part(question, "files").exists()).toBe(false))
    expect(api.delete).toHaveBeenCalledTimes(4)
  })

  it("names the desktops in the same box, and alone when the files must stay", async () => {
    await ask({ files: 2, bytes: 10, desks: 1 }, (question) => {
      expect(part(question, "files").text()).toContain("desktops (1)")
      expect(part(question, "files").text()).toContain("(2, 10 B)")
      expect(part(question, "files").find("input").element.checked).toBe(false)
    })
    api.delete.mockResolvedValueOnce({ artifacts: "kept", desks_left: 1 })
    await ask({ files: 2, shown_elsewhere: true, desks: 3 }, async (question) => {
      expect(part(question, "files-shared").exists()).toBe(true)
      expect(part(question, "files").text()).toBe("Also delete its creatures' desktops (3)")
      await part(question, "files").find("input").setValue(true)
    })
    expect(api.delete).toHaveBeenLastCalledWith("s1", { artifacts: true })
    expect(messages.success).toHaveBeenLastCalledWith(
      "Session deleted; a desktop could not be deleted and stays in the settings",
    )
  })

  it("says what happens to the copy on another machine", async () => {
    await ask({ node: "studio-pc" }, (question) =>
      expect(part(question, "machine").text()).toBe("The copy on studio-pc is deleted too."),
    )
    api.delete.mockResolvedValueOnce({ artifacts: "none", node: "studio-pc", node_waits: true })
    const waits = "studio-pc is away: the copy there is deleted once it is back."
    await ask({ node: "studio-pc", node_away: true }, (question) =>
      expect(part(question, "machine").text()).toBe(waits),
    )
    expect(messages.success).toHaveBeenLastCalledWith(
      "Session deleted · The copy on studio-pc is deleted the next time it connects",
    )
    const team = { node: "studio-pc", node_away: true, nodes_now: ["_host", "box"] }
    await ask(team, (question) =>
      expect(part(question, "machine").text()).toBe(
        `The part on host, box is deleted now. ${waits}`,
      ),
    )
  })

  it("offers the files that only a machine that is away may have", async () => {
    const away = { node: "studio-pc", node_away: true }
    await ask(away, (question) => {
      expect(part(question, "files").text()).toContain("it may have on studio-pc")
      return part(question, "files").find("input").setValue(true)
    })
    expect(api.delete).toHaveBeenLastCalledWith("s1", { artifacts: true })
    await ask({ ...away, files: 2, bytes: 10 }, (question) =>
      expect(part(question, "files").text()).toContain("(2, 10 B)"),
    )
    for (const about of [
      { ...away, shown_elsewhere: true },
      { ...away, node_away: false },
    ])
      await ask(about, (question) => expect(part(question, "files").exists()).toBe(false))
  })

  it("names what was joined into it, and closes the tabs of those too", async () => {
    const tabs = useTabsStore()
    for (const name of ["a", "b", "other"]) tabs.openTab({ id: name, kind: "session-viewer", name })
    api.delete.mockResolvedValueOnce({ artifacts: "none", joined: ["a", "b"] })
    await ask({ joined: ["Cats", "Dogs"] }, (question) =>
      expect(part(question, "joined").text()).toMatch(/2 .*Cats.*Dogs/),
    )
    expect(["a", "b", "other"].filter((id) => tabs.byId[id])).toEqual(["other"])
    await ask({ joined: [] }, (question) => expect(part(question, "joined").exists()).toBe(false))
  })

  it("deletes nothing when the question is closed, and tells a failure", async () => {
    expect(await ask({ files: 1 }, () => Promise.reject(new Error("cancel")))).toBe(false)
    expect(api.delete).not.toHaveBeenCalled()
    api.delete.mockRejectedValueOnce({ response: { data: { detail: "in use" } } })
    expect(await ask({})).toBe(false)
    expect(messages.error).toHaveBeenCalledWith("Failed to delete: in use")
  })
})
