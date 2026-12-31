import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), delete: vi.fn() }))
const messages = vi.hoisted(() => ({
  message: vi.fn(),
  success: vi.fn(),
  error: vi.fn(),
  warning: vi.fn(),
  confirm: vi.fn(),
}))
vi.mock("@/platform/api/api", () => ({
  default: http,
  sessionAPI: { delete: http.delete, describeDeletion: vi.fn(async () => ({ days: 30 })) },
}))
vi.mock("element-plus", () => ({
  ElMessage: Object.assign(messages.message, messages),
  ElMessageBox: { confirm: messages.confirm },
}))

import { useI18n } from "@/platform/i18n/i18n"
import { useNotificationsStore } from "@/state/attention/notifications"
import { deleteSession } from "./deleteSession"
import { bringBack } from "./recentActions"
import RecentlyDeleted from "./RecentlyDeleted.vue"

const now = Date.now() / 1000
const row = (id, title) => ({
  id,
  name: id,
  title,
  deleted_at: now,
  until: now + 30 * 86400 - 1,
  joined: 0,
  files: 0,
  bytes: 10,
})
let kept

/** A server that has the deletions `kept`, of which "held" cannot be deleted for good. */
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  messages.confirm.mockResolvedValue()
  kept = [row("a", "Trip"), row("b", "Bread"), row("held", "Song")]
  const listed = () => ({ items: kept, bytes: 10 * kept.length, days: 30 })
  http.get.mockImplementation(async () => ({ data: listed() }))
  http.post.mockImplementation(async (url, { ids }) => {
    const meant = kept.filter((one) => ids.includes(one.id))
    const stay = url.endsWith("/delete") ? meant.filter((one) => one.id === "held") : []
    kept = kept.filter((one) => !meant.includes(one) || stay.includes(one))
    if (url.endsWith("/restore")) return { data: { restored: meant, failed: [] } }
    return { data: { ...listed(), failed: stay.map((one) => one.title) } }
  })
})

it("brings back without asking, and asks once before what is chosen goes for good", async () => {
  const page = mount(RecentlyDeleted)
  await flushPromises()
  const names = () =>
    page.findAll("li").map((one) => one.attributes("data-test").replace("deleted-", ""))
  expect(names()).toEqual(["a", "b", "held"])
  expect(page.get('[data-test="deleted-a"]').text()).toContain("30 days left")

  await page.get('[data-test="deleted-a"] [data-test="deleted-restore"]').trigger("click")
  await flushPromises()
  expect(names()).toEqual(["b", "held"])
  expect(page.emitted("restored")).toHaveLength(1)
  expect(messages.confirm).not.toHaveBeenCalled()

  messages.confirm.mockRejectedValueOnce("cancel")
  await page.get('[data-test="deleted-choose-all"]').trigger("change")
  await page.get('[data-test="deleted-end-chosen"]').trigger("click")
  await flushPromises()
  expect(names()).toEqual(["b", "held"])
  await page.get('[data-test="deleted-end-chosen"]').trigger("click")
  await flushPromises()
  expect(messages.confirm).toHaveBeenCalledTimes(2)
  expect(names()).toEqual(["held"])
  expect(messages.warning).toHaveBeenCalledWith(expect.stringContaining("Song"))
})

it("offers the way back in the notice of a deletion, unless it is gone at once", async () => {
  const { t } = useI18n()
  http.delete.mockResolvedValueOnce({ aside: "a", artifacts: "none" })
  await deleteSession(t, { name: "trip", label: "Trip" })
  const [notice] = useNotificationsStore().toasts
  await notice.actions[0].run()
  expect(kept.map((one) => one.id)).toEqual(["b", "held"])

  http.delete.mockResolvedValueOnce({ aside: "", artifacts: "none" })
  await deleteSession(t, { name: "bread" })
  expect(useNotificationsStore().toasts).toHaveLength(1)
})

it("names the room on a disk that is nearly full, and frees it after one question", async () => {
  const { t } = useI18n()
  http.delete.mockResolvedValueOnce({ aside: "a", artifacts: "none", frees: 2048 })
  await deleteSession(t, { name: "trip", label: "Trip" })
  const [notice] = useNotificationsStore().toasts
  expect(notice.body).toContain("2.0 KB")
  messages.confirm.mockClear()
  await notice.actions[1].run()
  expect(messages.confirm).toHaveBeenCalledTimes(1)
  expect(kept.map((one) => one.id)).toEqual(["b", "held"])

  // Chosen in the question before, it is gone at once.
  messages.confirm.mockImplementationOnce(async (question) => question.props.onForGood(true))
  http.delete.mockResolvedValueOnce({ aside: "", artifacts: "deleted" })
  await deleteSession(t, { name: "bread" })
  expect(http.delete).toHaveBeenLastCalledWith("bread", { artifacts: true, forGood: true })
})

it("says the new name of one whose old name somebody has", async () => {
  http.post.mockResolvedValueOnce({
    data: { restored: [{ id: "a", was: "trip", name: "trip-2", title: "Trip" }], failed: [] },
  })
  await bringBack(useI18n().t, ["a"])
  expect(messages.message).toHaveBeenCalledWith(
    expect.objectContaining({ message: expect.stringContaining("Trip → trip-2") }),
  )
})
