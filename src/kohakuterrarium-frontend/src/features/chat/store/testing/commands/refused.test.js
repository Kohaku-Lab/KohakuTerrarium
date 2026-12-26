import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

import { terrariumAPI } from "@/platform/api/api"
import { useChatStore } from "@/features/chat/store/chat"

const refusal = Object.assign(new Error("Request failed with status code 409"), {
  response: { status: 409, data: { detail: "The creature is gone" } },
})

it.each([
  ["interruptCreature", (chat) => chat.interrupt("root")],
  ["promoteCreatureTask", (chat) => chat.promoteTask("job_1")],
])("shows why the server refused %s", async (call, press) => {
  setActivePinia(createPinia())
  vi.spyOn(terrariumAPI, call).mockRejectedValue(refusal)
  const chat = useChatStore()
  chat.$patch({
    ...{ _instanceId: "one", _instanceGraphId: "one", activeTab: "root", tabs: ["root"] },
    processingByTab: { root: true },
    runningJobs: { job_1: { tab: "root", promotable: true } },
  })
  await press(chat)
  await flushPromises()
  expect(document.body.textContent).toContain("The creature is gone")
  expect(chat.runningJobs.job_1.promotable).toBe(true)
  document.body.innerHTML = ""
})
