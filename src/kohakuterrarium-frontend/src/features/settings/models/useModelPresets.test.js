import { flushPromises } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { ElMessage } from "element-plus"

vi.mock("@/platform/api/api", () => ({
  configAPI: { getModels: vi.fn() },
  settingsAPI: {
    saveProfile: vi.fn(),
    deleteProfile: vi.fn(),
    lookAtBackend: vi.fn(async () => null),
  },
}))

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, params) => (params?.name ? `${key}:${params.name}` : key) }),
}))

import { useModelPresets } from "./useModelPresets"
import { configAPI, settingsAPI } from "@/platform/api/api"

const user = {
  name: "fast",
  provider: "openai",
  source: "user",
  is_default: false,
  variation_groups: { speed: { fast: {} } },
}
const builtin = {
  name: "claude-opus-4.8",
  provider: "anthropic",
  model: "claude-opus-4-8",
  source: "preset",
  built_in: true,
  is_default: false,
}

/** Presets kept the way the server keeps them: a user's one hides the built-in one of its name. */
function serve(own) {
  const same = (a, b) => a.name === b.name && a.provider === b.provider
  configAPI.getModels.mockImplementation(async () => [
    ...own,
    ...(own.some((one) => same(one, builtin)) ? [] : [builtin]),
  ])
  settingsAPI.saveProfile.mockImplementation(async ({ create_only, catalog_model_id, ...kept }) => {
    own.push({ ...kept, source: "user", built_in: same(kept, builtin) })
  })
  settingsAPI.deleteProfile.mockImplementation(async (name, provider) => {
    own.splice(
      own.findIndex((one) => same(one, { name, provider })),
      1,
    )
  })
}

describe("useModelPresets", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    vi.spyOn(ElMessage, "error").mockImplementation(() => {})
    vi.spyOn(ElMessage, "info").mockImplementation(() => {})
  })

  it("leaves the model open that was opened while another one was being saved", async () => {
    serve([user])
    const models = useModelPresets()
    await models.load()
    models.select(user)
    let done
    settingsAPI.saveProfile.mockReturnValue(new Promise((resolve) => (done = resolve)))
    const saving = models.save({ ...user, max_context: 9 })
    models.select(models.presets.value.find((one) => one.name === builtin.name))
    done()
    await saving
    expect(models.editing.value.name).toBe(builtin.name)
    expect(models.selectedKey.value).toBe("anthropic/claude-opus-4.8")
  })

  it("adds an offered model at once, and only opens one that is there already", async () => {
    const existing = { ...user, name: "custom", model: "known", max_context: 12000 }
    const own = [existing]
    serve(own)
    const models = useModelPresets()
    await models.load()

    await models.addOffered({ provider: "openai", name: "known", model: "known", max_context: 9 })
    expect(models.editing.value).toEqual(existing)
    await models.addOffered({ provider: "openai", name: "fresh", model: "fresh" })
    expect(models.editing.value).toMatchObject({ name: "fresh", source: "user" })
    expect(models.mode.value).toBe("edit")
    // A model of the user has that name: theirs is opened, not replaced.
    await models.addOffered({ provider: "openai", name: "custom", model: "third" })
    expect(own.map((one) => [one.name, one.model])).toEqual([
      ["custom", "known"],
      ["fresh", "fresh"],
    ])
  })

  it("shows the built-in model again when the changes to it are deleted", async () => {
    const own = [{ ...builtin, source: "user", max_context: 1 }]
    serve(own)
    const { ElMessageBox } = await import("element-plus")
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
    const models = useModelPresets()
    await models.load()
    models.select(models.presets.value[0])
    await models.remove(models.editing.value)
    expect(models.open.value).toBe(true)
    expect(models.editing.value).toEqual(builtin)
  })

  it("keeps known presets on an inventory refresh failure", async () => {
    configAPI.getModels.mockResolvedValueOnce([user]).mockRejectedValueOnce(new Error("offline"))
    const models = useModelPresets()
    await models.load()
    await models.load()
    expect(models.presets.value).toEqual([user])
    expect(ElMessage.error).toHaveBeenCalledWith("offline")
  })

  it.each([[[0, 1]], [[1, 0]]])(
    "shows a new model as saved when the list is read again meanwhile, answers in the order %s",
    async (order) => {
      const answers = []
      configAPI.getModels.mockImplementation(() => new Promise((done) => answers.push(done)))
      settingsAPI.saveProfile.mockResolvedValue({})
      const models = useModelPresets()
      models.startBlank()
      const saving = models.save(user)
      await flushPromises()
      void models.load()
      for (const i of order) {
        answers[i]([user])
        await flushPromises()
      }
      await saving
      expect(models.mode.value).toBe("edit")
      expect(models.editing.value).toEqual(user)
    },
  )

  it("opens a model that another reading of the list brings", async () => {
    const answers = []
    configAPI.getModels.mockImplementation(() => new Promise((done) => answers.push(done)))
    const models = useModelPresets()
    const opening = models.openExisting(user)
    void models.load()
    for (const answer of answers) {
      answer([user])
      await flushPromises()
    }
    await opening
    expect(ElMessage.error).not.toHaveBeenCalled()
    expect(models.mode.value).toBe("edit")
  })

  it("starts a copy from any preset with a free name, its knobs and the chosen provider", async () => {
    configAPI.getModels.mockResolvedValue([user, { ...user, name: "fast-custom" }])
    const models = useModelPresets()
    await models.load()
    models.select(user)

    models.startFrom(user, "openrouter")

    expect(models.mode.value).toBe("new")
    expect(models.selectedKey.value).toBe("")
    expect(models.editing.value).toMatchObject({
      name: "fast-custom",
      provider: "openrouter",
      source: "user",
      is_default: false,
    })
    expect(models.editing.value.variation_groups).toEqual(user.variation_groups)
    expect(models.editing.value.variation_groups).not.toBe(user.variation_groups)
  })

  it("saves, reselects the saved preset and reports a failed save", async () => {
    const saved = { ...user, name: "kept" }
    configAPI.getModels.mockResolvedValue([saved])
    settingsAPI.saveProfile.mockResolvedValueOnce({}).mockRejectedValueOnce(new Error("boom"))
    const models = useModelPresets()

    await models.save({ name: "kept", provider: "openai" })
    expect(settingsAPI.saveProfile).toHaveBeenCalledWith({
      name: "kept",
      provider: "openai",
      create_only: true,
    })
    expect(models.selectedKey.value).toBe("openai/kept")
    expect(models.editing.value).toEqual(saved)

    await models.save({ name: "bad", provider: "openai" })
    expect(ElMessage.error).toHaveBeenCalledWith("boom")
  })

  it("requires a free destination name when changing the provider of a saved preset", async () => {
    const models = useModelPresets()
    models.select(user)
    const destination = { name: user.name, provider: "other", model: "custom-model" }
    settingsAPI.saveProfile.mockRejectedValueOnce(new Error("name already exists"))

    await models.save(destination)
    expect(settingsAPI.saveProfile).toHaveBeenCalledWith({ ...destination, create_only: true })
    expect(models.selectedKey.value).toBe("openai/fast")
    expect(ElMessage.error).toHaveBeenCalledWith("name already exists")

    const sameProvider = { ...destination, provider: user.provider }
    await models.save(sameProvider)
    expect(settingsAPI.saveProfile).toHaveBeenLastCalledWith(sameProvider)
  })

  it("deletes through the provider-qualified route and closes the editor", async () => {
    configAPI.getModels.mockResolvedValue([user])
    settingsAPI.deleteProfile.mockResolvedValue({})
    const { ElMessageBox } = await import("element-plus")
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
    const models = useModelPresets()
    await models.load()
    models.select(user)

    await models.remove(user)
    await flushPromises()

    expect(settingsAPI.deleteProfile).toHaveBeenCalledWith("fast", "openai")
    expect(models.open.value).toBe(false)
  })
})
