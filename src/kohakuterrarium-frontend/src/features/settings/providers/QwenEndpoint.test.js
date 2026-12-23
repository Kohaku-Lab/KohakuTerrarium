import { flushPromises, mount } from "@vue/test-utils"
import { expect, it, vi } from "vitest"
import ElementPlus from "element-plus"

import QwenEndpoint from "./QwenEndpoint.vue"
import { settingsAPI } from "@/platform/api/api"

vi.mock("@/platform/api/api", () => ({ settingsAPI: { saveBackend: vi.fn() } }))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

it("saves the Qwen endpoint without submitting either dialect field", async () => {
  settingsAPI.saveBackend.mockResolvedValue({})
  const wrapper = mount(QwenEndpoint, {
    props: {
      backend: {
        name: "qwen",
        backend_type: "openai",
        base_url: "https://llm-old.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        api_dialect: "generic",
        effective_api_dialect: "generic",
      },
    },
    global: { plugins: [ElementPlus] },
  })

  await wrapper.get('input[aria-label="discovery.workspace"]').setValue("llm-new")
  await wrapper.get("form").trigger("submit")
  await flushPromises()

  expect(settingsAPI.saveBackend).toHaveBeenCalledOnce()
  const [payload] = settingsAPI.saveBackend.mock.lastCall
  expect(payload).toMatchObject({
    name: "qwen",
    base_url: "https://llm-new.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
  })
  expect(payload).not.toHaveProperty("api_dialect")
  expect(payload).not.toHaveProperty("effective_api_dialect")
  expect(wrapper.emitted("saved")).toEqual([[]])
  wrapper.unmount()
})
