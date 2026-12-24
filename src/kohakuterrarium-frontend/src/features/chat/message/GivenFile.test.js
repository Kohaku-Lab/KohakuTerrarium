import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import { provideFileLinks } from "@/features/chat/markdown/fileLinks"
import GivenFile from "./GivenFile.vue"

const KEPT = "/api/sessions/s1/artifacts/given_files/ab/"

describe("GivenFile", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("saves a file of the session, and plays a sound of it", () => {
    const table = mount(GivenFile, {
      props: { file: { path: `${KEPT}t.csv`, name: "t.csv", mime: "text/csv", size: 2048 } },
    })
    expect(table.get("a[download]").attributes("href")).toContain(`${KEPT}t.csv`)
    expect(table.text()).toContain("2")
    const song = mount(GivenFile, {
      props: { file: { path: `${KEPT}a.mp3`, name: "a.mp3", mime: "audio/mpeg" } },
    })
    expect(song.get("audio").attributes("src")).toContain(`${KEPT}a.mp3`)
  })

  it("opens a file of the workspace, and makes no address of its path", async () => {
    const open = vi.fn()
    const file = { path: "C:\\work\\clip.mp4", name: "clip.mp4", mime: "video/mp4" }
    const Host = defineComponent({
      setup() {
        provideFileLinks(open)
        return () => h(GivenFile, { file })
      },
    })
    const wrapper = mount(Host)
    expect(wrapper.find("a, video").exists()).toBe(false)
    await wrapper.get("button").trigger("click")
    expect(open).toHaveBeenCalledWith({ path: file.path })
  })

  it("makes no link of a foreign address", () => {
    for (const path of ["javascript:alert(1)", "https://attacker.example/a.mp3"]) {
      const wrapper = mount(GivenFile, { props: { file: { path, mime: "audio/mpeg" } } })
      expect(wrapper.find("a, audio").exists()).toBe(false)
    }
  })
})
