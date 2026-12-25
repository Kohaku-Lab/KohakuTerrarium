import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { appUpdateAPI } from "@/features/shell/update/appUpdateApi"
import { metaAPI } from "@/features/studio/api/api"
import api from "@/platform/api/api"

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => vi.unstubAllGlobals())

it.each([
  ["the page", () => api.get("/x")],
  ["Studio", () => metaAPI.health()],
  ["the update", () => appUpdateAPI.getState()],
])("the client of %s gives the server's reason", async (_name, ask) => {
  vi.stubGlobal("fetch", async () => Response.json({ detail: "No such folder" }, { status: 400 }))
  await expect(ask()).rejects.toThrow("No such folder")
})
