import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useAuthStore } from "@/platform/hosts/auth"
import NeedsBand from "./NeedsBand.vue"
import NeedsPart from "./NeedsPart.vue"

const NEEDS = [
  { name: "MAIL_ADDRESS", secret: false, given: "" },
  { name: "MAIL_PASSWORD", secret: true, given: "" },
  { name: "MAIL_HOST", secret: false, given: "kt" },
]
const at = (w, name) => w.find(`[data-test='${name}']`)

beforeEach(() => {
  setActivePinia(createPinia())
})

describe("what a creature needs from the user", () => {
  it("is asked for once, kept, and what was typed stays when that fails", async () => {
    const give = vi.fn().mockRejectedValueOnce(new Error("The disk is full"))
    const w = mount(NeedsBand, { props: { needs: NEEDS, give } })
    expect(at(w, "needs-field-MAIL_HOST").exists()).toBe(false)
    expect(at(w, "needs-field-MAIL_PASSWORD").attributes()).toMatchObject({
      type: "text",
      autocomplete: "off",
    })
    expect(at(w, "needs-save").attributes("disabled")).toBeDefined()
    await at(w, "needs-field-MAIL_PASSWORD").setValue("abcd")
    await at(w, "needs-form").trigger("submit")
    await flushPromises()
    expect(w.text()).toContain("The disk is full")
    expect(at(w, "needs-field-MAIL_PASSWORD").element.value).toBe("abcd")
    await at(w, "needs-form").trigger("submit")
    await flushPromises()
    // The one that was left empty is not sent, so nothing is forgotten by it.
    expect(give).toHaveBeenLastCalledWith({ MAIL_PASSWORD: "abcd" })
    expect(at(w, "needs-field-MAIL_PASSWORD").element.value).toBe("")
  })

  it("is changed and forgotten later", async () => {
    const give = vi.fn(async () => {})
    const w = mount(NeedsPart, { props: { needs: NEEDS, give } })
    await at(w, "needs-change-MAIL_HOST").trigger("click")
    await at(w, "needs-field-MAIL_HOST").setValue("imap.example.org")
    await at(w, "needs-form").trigger("submit")
    await flushPromises()
    expect(give).toHaveBeenLastCalledWith({ MAIL_HOST: "imap.example.org" })
    await at(w, "needs-forget-MAIL_HOST").trigger("click")
    expect(give).toHaveBeenLastCalledWith({ MAIL_HOST: "" })
  })

  it("is no field for who may not change this KT", () => {
    vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(false)
    const w = mount(NeedsBand, { props: { needs: NEEDS, give: vi.fn() } })
    expect(at(w, "needs-form").exists()).toBe(false)
    expect(w.text()).toContain("MAIL_ADDRESS, MAIL_PASSWORD")
  })
})
