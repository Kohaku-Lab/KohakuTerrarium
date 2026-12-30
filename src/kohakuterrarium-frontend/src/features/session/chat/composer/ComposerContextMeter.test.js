import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import { mountInSession, PHONE_INSTANCE, phoneChat } from "@/features/session/testing/phoneHost"
import { useLocaleStore } from "@/platform/i18n/locale"
import ComposerContextMeter from "./ComposerContextMeter.vue"

beforeEach(() => {
  setActivePinia(createPinia())
  useLocaleStore().setLocale("en")
})

function meter(sizes) {
  const lead = { name: "lead", is_privileged: true, max_context: 1_000_000, ...sizes }
  const { wrapper } = mountInSession(ComposerContextMeter, {
    props: { tabKey: "root" },
    instance: { ...PHONE_INSTANCE, creatures: [lead] },
    chat: phoneChat({ tokenUsage: { root: { lastPrompt: 36_600 } } }),
  })
  return wrapper.get("[data-test=v2-composer-context]")
}

it("goes by the length a conversation is kept to, and says what the model holds", () => {
  const kept = meter({ compact_threshold: 50_000, context_limit: 50_000 })
  expect(kept.text()).toBe("36.6K/50K")
  expect(kept.attributes("title")).toMatch(/73%.*50K.*1M/)
  // The window alone has it compacted before that length.
  const long = meter({ compact_threshold: 800_000, context_limit: 950_000 })
  expect(long.text()).toBe("36.6K/950K")
  expect(long.attributes("title")).toMatch(/4%.*compacts at 84%/)
})

it("goes by what the model holds otherwise", () => {
  const plain = meter({ compact_threshold: 800_000, context_limit: 1_000_000 })
  expect(plain.text()).toBe("36.6K/1M")
  expect(plain.attributes("title")).toMatch(/4%.*80%/)
})
