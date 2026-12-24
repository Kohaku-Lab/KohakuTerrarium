import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import VideoFilePreview from "./VideoFilePreview.vue"

describe("VideoFilePreview", () => {
  // ``useI18n`` resolves the shared locale store, so the component needs an
  // active pinia; the default ``en`` dictionary supplies the production labels.
  beforeEach(() => setActivePinia(createPinia()))

  it("plays a file reference through the raw file route", () => {
    const wrapper = mount(VideoFilePreview, {
      props: { file: { path: "file:///tmp/clip.mp4", name: "clip.mp4", mime: "video/mp4" } },
    })

    const raw = "/api/files/raw?path=%2Ftmp%2Fclip.mp4"
    expect(wrapper.get("video").attributes("src")).toBe(raw)
    expect(wrapper.get("a[download]").attributes("href")).toBe(raw)
    // An already-resolved raw URL (what safeMediaParts hands over) is kept as-is.
    const resolved = mount(VideoFilePreview, {
      props: { file: { path: raw, name: "clip.mp4", mime: "video/mp4" } },
    })
    expect(resolved.get("video").attributes("src")).toBe(raw)
  })

  it("rejects executable and external media URLs", () => {
    for (const path of ["javascript:alert(1)", "https://attacker.example/video.mp4"]) {
      const wrapper = mount(VideoFilePreview, {
        props: { file: { path, name: "unsafe.mp4", mime: "video/mp4" } },
      })
      expect(wrapper.find("video").exists()).toBe(false)
      expect(wrapper.find("a[download]").exists()).toBe(false)
    }
  })
})
