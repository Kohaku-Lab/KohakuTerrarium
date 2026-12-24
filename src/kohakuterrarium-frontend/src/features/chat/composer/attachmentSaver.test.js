import { beforeEach, describe, expect, it, vi } from "vitest"

import { filesAPI } from "@/platform/api/api"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"

const chat = { _instanceId: "i", _instanceGraphId: "g" }

describe("attachmentSaver", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(filesAPI, "saveAttachment").mockImplementation(async (scope, file) => ({
      path: `/${scope.creature}/${file.name}`,
    }))
  })

  it("has nowhere to save for a channel or without a session", () => {
    expect(attachmentSaver(chat, "ch:news")).toBeNull()
    expect(attachmentSaver({}, "ann")).toBeNull()
  })

  it("saves a file once per creature, and again after a failure", async () => {
    const file = new File(["x"], "a.bin")
    filesAPI.saveAttachment.mockRejectedValueOnce(new Error("offline"))
    await expect(attachmentSaver(chat, "ann")(file)).rejects.toMatchObject({
      code: "not-saved",
      name: "a.bin",
    })
    const refused = { response: { data: { detail: "no space" } } }
    filesAPI.saveAttachment.mockRejectedValueOnce(refused)
    await expect(attachmentSaver(chat, "ann")(file)).rejects.toBe(refused)
    filesAPI.saveAttachment.mockClear()
    expect(await attachmentSaver(chat, "ann")(file)).toBe("/ann/a.bin")
    expect(await attachmentSaver(chat, "ann")(file)).toBe("/ann/a.bin")
    expect(await attachmentSaver(chat, "bob")(file)).toBe("/bob/a.bin")
    expect(filesAPI.saveAttachment.mock.calls.map(([scope]) => scope)).toEqual([
      { session: "g", creature: "ann" },
      { session: "g", creature: "bob" },
    ])
  })
})
