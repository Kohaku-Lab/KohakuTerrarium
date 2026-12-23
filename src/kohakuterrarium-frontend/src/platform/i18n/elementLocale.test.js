import { flushPromises, mount } from "@vue/test-utils"
import { ElMessageBox, ElSelect } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"
import { installElementLocale } from "@/platform/i18n/elementLocale"

beforeEach(() => {
  const pinia = createPinia()
  setActivePinia(pinia)
})

it("words Element Plus's own texts in the language of the page, as it changes", async () => {
  const wrapper = mount(ElSelect, {
    global: { plugins: [{ install: installElementLocale }] },
    attachTo: document.body,
  })
  expect(wrapper.text()).toContain("Select")
  await useLocaleStore().setLocale("de")
  await flushPromises()
  expect(wrapper.text()).toContain("Daten wählen")

  ElMessageBox.confirm("?").catch(() => {})
  await flushPromises()
  expect(document.querySelector(".el-message-box").textContent).toContain("Abbrechen")
  ElMessageBox.close()
  await useLocaleStore().setLocale("en")
  await flushPromises()
  expect(wrapper.text()).toContain("Select")
  wrapper.unmount()
})
