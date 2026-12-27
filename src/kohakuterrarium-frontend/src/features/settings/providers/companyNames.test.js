/** A company is found by every name people know, wherever one searches, and has the one of the reader's language. */

import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it } from "vitest"

import { LOOSE, score } from "@/features/find/match"
import { sectionEntries } from "@/features/find/sections"
import { nameIn } from "@/features/models/inventory/companies"
import { providerList } from "@/features/session/model/phone/modelPick"
import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import { modelGroups } from "@/features/settings/models/list/modelGroups"
import { loadAllTexts } from "@/platform/i18n/locales"

const IDS = ["moonshot", "zai", "qwen", "siliconflow", "mimo", "openai"]
const backends = IDS.map((name) => ({ name, built_in: false, available: true }))
const models = IDS.map((provider) => ({ provider, name: "m", model: "m", available: true }))

beforeAll(loadAllTexts)
beforeEach(() => {
  setActivePinia(createPinia())
  registerBuiltinSettingsSections()
})

it.each([
  ["moonshot", ["Kimi", "月之暗面", "Moonshot"]],
  ["zai", ["智譜", "智谱", "GLM", "Z.ai", "zhipu"]],
  ["qwen", ["通義千問", "通义千问", "Qwen", "tongyi"]],
  ["siliconflow", ["矽基流動", "硅基流动", "SiliconFlow"]],
  ["mimo", ["小米", "MiMo", "Xiaomi"]],
])("finds %s by each of %j", (id, words) => {
  for (const word of words) {
    expect(
      modelGroups(models, backends, { query: word }).ready.map((group) => group.name),
      word,
    ).toEqual([id])
    expect(
      providerList(models, word).map((one) => one.name),
      word,
    ).toEqual([id])
    const sections = sectionEntries((key) => key, "en").filter((one) => score(one, word) > LOOSE)
    expect(
      sections.map((one) => one.id),
      word,
    ).toContain("settings:providers")
  }
})

it("names a company as its readers do, also at its second site", () => {
  expect(nameIn("zh-TW", "moonshot-2", "Kimi (Moonshot AI)")).toBe("Kimi (月之暗面)")
  expect(nameIn("zh-CN", "zai", "Z.ai (Zhipu GLM)")).toBe("智谱 GLM (Z.ai)")
  expect(nameIn("de", "zai", "Z.ai (Zhipu GLM)")).toBe("Z.ai (Zhipu GLM)")
  expect(nameIn("zh-TW", "deepseek", "DeepSeek")).toBe("DeepSeek")
})
