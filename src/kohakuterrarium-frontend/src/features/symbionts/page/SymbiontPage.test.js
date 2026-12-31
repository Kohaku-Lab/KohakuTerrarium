import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { symbiontsAPI } from "@/features/symbionts/api"
import SymbiontPage from "@/features/symbionts/page/SymbiontPage.vue"
import { UNDO_MS } from "@/state/attention/deleteWithUndo"
import { useNotificationsStore } from "@/state/attention/notifications"
import { wantedQuestions } from "@/state/waiting/wanted"
import { useTabsStore } from "@/state/tabs/tabs"

vi.mock("@/features/symbionts/api", () => ({
  symbiontsAPI: {
    list: vi.fn(),
    timeline: vi.fn(),
    work: vi.fn(),
    say: vi.fn(),
    bring: vi.fn(),
    read: vi.fn(),
    end: vi.fn(),
    forget: vi.fn(),
    answer: vi.fn(),
  },
}))

const by = (wrapper, id) => wrapper.find(`[data-test="${id}"]`)
const NOW = Date.now() / 1000
let row, all, work, wrapper

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  row = {
    id: "s1",
    name: "claude",
    left: null,
    here: true,
    waiting: true,
    last_seen: NOW,
    unread: 0,
    open_work: 0,
  }
  all = [
    { seq: 1, at: NOW, kind: "joined" },
    { seq: 2, at: NOW, kind: "user", text: "Look at the tests" },
    { seq: 3, at: NOW, kind: "did", do: "started", session: "ab12", title: "Tests" },
    { seq: 4, at: NOW, kind: "told", text: "They **pass**" },
  ]
  work = []
  symbiontsAPI.list
    .mockReset()
    .mockImplementation(async () => ({ symbionts: [{ ...row }], invitations: [] }))
  symbiontsAPI.timeline
    .mockReset()
    .mockImplementation(async (_id, { before = Infinity, limit = 50 } = {}) => {
      const below = all.filter((entry) => entry.seq < before).reverse()
      return { entries: below.slice(0, limit), more: below.length > limit }
    })
  symbiontsAPI.work.mockReset().mockImplementation(async () => work)
  symbiontsAPI.say
    .mockReset()
    .mockImplementation(async (_id, text) =>
      all.push({ seq: all.length + 1, at: NOW, kind: "user", text }),
    )
  symbiontsAPI.read.mockReset().mockImplementation(async () => (row.unread = 0))
  symbiontsAPI.end
    .mockReset()
    .mockImplementation(async () => Object.assign(row, { left: NOW, here: false, waiting: false }))
  symbiontsAPI.forget.mockReset().mockResolvedValue()
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

async function open() {
  wrapper = mount(SymbiontPage, { props: { id: "s1" }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

describe("SymbiontPage", () => {
  it("shows words and deeds in one line of time and opens a session from it", async () => {
    await open()
    const kinds = wrapper.findAll("li[data-test]").map((li) => li.attributes("data-test"))
    expect(kinds).toEqual(["symbiont-joined", "symbiont-user", "symbiont-did", "symbiont-told"])
    expect(by(wrapper, "symbiont-told").html()).toContain("<strong>pass</strong>")
    const tabs = useTabsStore()
    tabs.openTab = vi.fn()
    expect(by(wrapper, "symbiont-session").text()).toBe("Tests")
    await by(wrapper, "symbiont-session").trigger("click")
    expect(tabs.openTab).toHaveBeenCalledWith({
      kind: "session-viewer",
      id: "session:ab12",
      name: "ab12",
    })
  })

  it("says the name of a session of one creature once", async () => {
    all.push({ seq: 5, at: NOW, kind: "ended", session: "ab12", creature: "Tests", text: "ok" })
    all.push({ seq: 6, at: NOW, kind: "ended", session: "ab12", creature: "coder", text: "ok" })
    await open()
    const [alone, inTeam] = wrapper.findAll('[data-test="symbiont-ended"]')
    expect(alone.text()).toMatch(/^Tests\s*finished/)
    expect(alone.findAll('[data-test="symbiont-session"]')).toHaveLength(1)
    expect(inTeam.text()).toMatch(/^Tests\s*·\s*coder finished/)
  })

  it("sends what the user writes and keeps the words when that fails", async () => {
    await open()
    const box = () => by(wrapper, "symbiont-composer").find("textarea")
    const send = async (text, ...files) => {
      if (files.length) wrapper.findComponent({ name: "ChatComposer" }).vm.addFiles(files, "file")
      await box().setValue(text)
      await vi.advanceTimersByTimeAsync(50)
      await by(wrapper, "symbiont-composer").find(".kt-chat-composer__primary").trigger("click")
      await vi.waitFor(() => expect(wrapper.find(".animate-spin").exists()).toBe(false))
    }
    const large = new File(["x"], "film.bin")
    Object.defineProperty(large, "size", { value: 20 * 1024 * 1024 })
    symbiontsAPI.bring.mockResolvedValue("given_files/1/film.bin")
    await send(" go on ", new File(["birds"], "a.txt"), large)
    const [id, text, files] = symbiontsAPI.say.mock.calls[0]
    expect([id, text]).toEqual(["s1", "go on"])
    expect(files.map(({ file }) => [file.name, file.data_base64 || file.path])).toEqual([
      ["a.txt", btoa("birds")],
      ["film.bin", "given_files/1/film.bin"],
    ])
    expect(box().element.value).toBe("")
    expect(by(wrapper, "symbiont-composer").text()).not.toContain("a.txt")
    expect(wrapper.findAll('[data-test="symbiont-user"]')).toHaveLength(2)
    symbiontsAPI.say.mockRejectedValue({ response: { data: { detail: "it is gone" } } })
    await send("again", new File(["kites"], "b.txt"))
    expect(box().element.value).toBe("again")
    expect(by(wrapper, "symbiont-composer").text()).toContain("b.txt")
    expect(wrapper.find('[role="alert"]').text()).toBe("it is gone")
  })

  it("says that what the user wrote was not read, until it was", async () => {
    Object.assign(row, { waiting: false, deaf_since: NOW, unheard: NOW })
    await open()
    expect(by(wrapper, "unheard-note").text()).toContain("claude has not been listening since")
    Object.assign(row, { waiting: true, deaf_since: null, unheard: null })
    await vi.advanceTimersByTimeAsync(10_000)
    expect(by(wrapper, "unheard-note").exists()).toBe(false)
  })

  it("shows a question as a card, answers it, and shows it whole when it was chosen elsewhere", async () => {
    const asks = (seq, number, extra) => ({
      seq,
      at: NOW,
      kind: "question",
      id: `q_00000a-${number}`,
      type: "ask_text",
      spec: {
        question_id: "q_00000a",
        number,
        title: "The fix",
        takes_yes: true,
        wait: false,
        ...extra,
      },
    })
    const first = asks(5, 1)
    // The first one lies before the page that is loaded.
    row.questions = [{ ...asks(0, 1), id: "q_00000b-1", spec: { ...first.spec, title: "Older" } }]
    all.push(first, { seq: 6, at: NOW, kind: "closed", question: first.id, reason: "replaced" })
    all.push(asks(7, 2, { number: 2 }))
    symbiontsAPI.answer.mockImplementation(async (_id, question, action, values) => {
      const text = '[answer to q_00000a "The fix"] yes'
      all.push({ seq: 8, at: NOW, kind: "answered", question, action, values, text })
    })
    wantedQuestions["symbiont:s1"] = { id: "q_00000a-2", show: "" }
    await open()
    const cards = wrapper.findAll('[data-test="symbiont-question-row"]')
    expect(cards.map((card) => card.text().includes("Older"))).toEqual([true, false, false])
    expect(cards[1].find('[data-test="question-yes"]').exists()).toBe(false)
    const whole = by(wrapper, "symbiont-question")
    expect(whole.text()).toContain("The fix")
    await vi.advanceTimersByTimeAsync(1000)
    await whole.find('[data-test="question-yes"]').trigger("click")
    await flushPromises()
    expect(symbiontsAPI.answer.mock.calls[0].slice(0, 3)).toEqual(["s1", "q_00000a-2", "yes"])
    expect(wrapper.findAll('[data-test="symbiont-user"]').at(-1).text()).toMatch(/^The fix→ yes/i)
    await by(wrapper, "symbiont-question-close").trigger("click")
    expect(by(wrapper, "symbiont-question").exists()).toBe(false)
  })

  it("marks what is on the screen as read", async () => {
    row.unread = 1
    await open()
    expect(symbiontsAPI.read).toHaveBeenCalledWith("s1", 4)
  })

  it("loads what came before the first page", async () => {
    all = Array.from({ length: 60 }, (_, i) => ({
      seq: i + 1,
      at: NOW,
      kind: "user",
      text: `n${i + 1}`,
    }))
    await open()
    expect(wrapper.findAll('[data-test="symbiont-user"]')).toHaveLength(50)
    await by(wrapper, "symbiont-older").trigger("click")
    await flushPromises()
    const words = wrapper.findAll('[data-test="symbiont-user"]').map((one) => one.text())
    expect(words).toEqual(all.map((entry) => entry.text))
    expect(by(wrapper, "symbiont-older").exists()).toBe(false)
  })

  it("ends its stay at once, after which only the record can be deleted", async () => {
    await open()
    await by(wrapper, "symbiont-end").trigger("click")
    expect(by(wrapper, "symbiont-end").attributes("disabled")).toBeDefined()
    await flushPromises()
    expect(symbiontsAPI.end).toHaveBeenCalledWith("s1")
    expect(by(wrapper, "symbiont-composer").exists()).toBe(false)
    expect(symbiontsAPI.forget).not.toHaveBeenCalled()
  })

  it("deletes the record when the time to undo is over, also with the page closed", async () => {
    Object.assign(row, { left: NOW, here: false, waiting: false })
    await open()
    await by(wrapper, "symbiont-end").trigger("click")
    expect(wrapper.emitted("gone")).toHaveLength(1)
    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(UNDO_MS - 1)
    expect(symbiontsAPI.forget).not.toHaveBeenCalled()
    expect(useNotificationsStore().toasts).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(symbiontsAPI.forget).toHaveBeenCalledWith("s1")
    expect(useNotificationsStore().toasts).toHaveLength(0)
  })

  it("opens again when the deletion is taken back", async () => {
    Object.assign(row, { left: NOW, here: false, waiting: false })
    await open()
    await by(wrapper, "symbiont-end").trigger("click")
    const tabs = useTabsStore()
    tabs.openTab = vi.fn()
    useNotificationsStore().toasts[0].actions[0].run()
    expect(tabs.openTab).toHaveBeenCalledWith({
      kind: "symbiont",
      id: "symbiont:s1",
      name: "claude",
    })
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    expect(symbiontsAPI.forget).not.toHaveBeenCalled()
  })
})
