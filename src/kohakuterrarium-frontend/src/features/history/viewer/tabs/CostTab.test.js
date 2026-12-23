import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: vi.fn() }),
}))

import CostTab from "./CostTab.vue"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useTurnRollupStore } from "@/features/chat/store/turnRollup"

beforeEach(() => {
  const storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  })
  setActivePinia(createPinia())
})

describe("CostTab — aggregate header uses summary totals (UXI-03)", () => {
  it("header tokens come from summary.totals (graph-wide), not the turn-sum", async () => {
    const detail = useSessionDetailStore()
    detail.name = "s1"
    // Graph-wide total (includes channel-driven, turn-less usage).
    detail.summary = {
      totals: { tokens: { prompt: 5000, completion: 1200, cached: 300 }, cost_usd: null },
    }
    const rollup = useTurnRollupStore()
    // Per-turn rows DROP turn_index<=0 usage → summing them under-reports.
    rollup.load = vi.fn().mockResolvedValue()
    rollup.turns = [{ turn_index: 1, tokens_in: 1000, tokens_out: 200, tokens_cached: 100 }]

    const w = mount(CostTab)
    await flushPromises()

    const text = w.text()
    // Header In/Out come from summary (5.0k / 1.2k); the turn-sum would
    // have shown 1.0k / 200 (the per-turn breakdown table still does).
    expect(text).toContain("5.0k")
    expect(text).toContain("1.2k")
  })
})

describe("what a session cost", () => {
  async function show(totals, turns) {
    useSessionDetailStore().$patch({ name: "s1", summary: { totals } })
    const rollup = useTurnRollupStore()
    rollup.load = vi.fn().mockResolvedValue()
    rollup.turns = turns
    const w = mount(CostTab)
    await flushPromises()
    return w
  }

  it("says the subscription and the API price, and keeps a turn without a price apart", async () => {
    const covered = { cost_usd: 2, covered_usd: 2, covered_tokens: 100 }
    const w = await show({ tokens: {}, ...covered, unpriced_tokens: 30 }, [
      { turn_index: 1, tokens_in: 100, tokens_out: 0, ...covered },
      { turn_index: 2, tokens_in: 30, tokens_out: 0, cost_usd: null, unpriced_tokens: 30 },
    ])
    expect(w.find("[data-test='cost-total']").text()).toMatch(
      /Part of your subscription.*\$2\.00 if paid by API.*No known price for 30 tokens/s,
    )
    const cells = w.findAll("[data-test='cost-short']")
    expect(cells.map((c) => [c.text(), c.attributes("title")])).toEqual([
      ["$2.000", "Part of your subscription · $2.000 if paid by API"],
      ["—", "Price unknown"],
    ])
  })

  it("says that no price is known instead of an amount", async () => {
    const w = await show({ tokens: {}, cost_usd: null }, [
      { turn_index: 1, tokens_in: 9, tokens_out: 1, cost_usd: null },
    ])
    expect(w.find("[data-test='cost-total']").text()).toContain("Price unknown")
  })
})
