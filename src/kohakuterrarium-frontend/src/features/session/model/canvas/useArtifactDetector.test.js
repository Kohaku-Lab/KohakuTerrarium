import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, nextTick, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { useArtifactDetector } from "./useArtifactDetector.js"
import { _resetForTests } from "@/platform/scope/useScope"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { useChatStore } from "@/features/chat/store/chat"

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  _resetForTests()
})

afterEach(() => {
  _resetForTests()
})

describe("useArtifactDetector", () => {
  it("detects a background image completion in an older message while idle", async () => {
    const scope = "late-canvas-image"
    const chat = useChatStore(scope)
    const canvas = useCanvasStore(scope)
    chat.activeTab = "agent"
    chat.processingByTab.agent = false
    chat.messagesByTab.agent = [
      {
        id: "earlier",
        role: "assistant",
        parts: [
          {
            type: "tool",
            name: "canvas_image",
            jobId: "image-job",
            status: "running",
            args: { path: "/work/grid.png" },
          },
        ],
      },
      { id: "later", role: "assistant", parts: [{ type: "text", content: "The job is running." }] },
    ]
    const wrapper = mount(
      defineComponent({
        setup() {
          useArtifactDetector(scope)
          return () => null
        },
      }),
    )
    try {
      await nextTick()
      expect(canvas.artifacts).toHaveLength(0)
      const tool = chat.messagesByTab.agent[0].parts[0]
      tool.status = "done"
      tool.resultParts = [
        { type: "image_url", image_url: { url: "/api/sessions/s/artifacts/grid.png" } },
      ]
      await nextTick()
      expect(canvas.activeArtifact?.content).toBe("/api/sessions/s/artifacts/grid.png")
    } finally {
      wrapper.unmount()
    }
  })

  it("keeps dismissal through older history but reopens for a new reverting publication", async () => {
    const scope = "paged-dismissal"
    const chat = useChatStore(scope)
    const canvas = useCanvasStore(scope)
    const preview = (id, content) => ({
      id,
      role: "assistant",
      parts: [
        {
          type: "tool",
          jobId: id,
          resultMeta: {
            canvas_preview: { kind: "image", file_path: "/work/a.png", lang: "png", content },
          },
        },
      ],
    })
    chat.activeTab = "agent"
    chat.messagesByTab.agent = [preview("m2", "v2")]
    const wrapper = mount(
      defineComponent({
        setup() {
          useArtifactDetector(scope)
          return () => null
        },
      }),
    )
    try {
      await nextTick()
      canvas.dismissArtifact(canvas.activeId)
      chat.messagesByTab.agent.unshift(preview("m1", "v1"))
      await nextTick()
      expect(canvas.artifacts).toHaveLength(0)
      chat.messagesByTab.agent.push(preview("m3", "v1"))
      await nextTick()
      expect(canvas.artifacts).toHaveLength(1)
      expect(canvas.activeArtifact.content).toBe("v1")
      canvas.dismissArtifact(canvas.activeId)
      chat.messagesByTab.agent.push(preview("m4", "v2"))
      await nextTick()
      expect(canvas.activeArtifact.content).toBe("v2")
    } finally {
      wrapper.unmount()
    }
  })

  it("rescans scoped chat content when the owning macro tab is activated", async () => {
    const active = ref(false)
    const scope = "instance-activation"
    const chat = useChatStore(scope)
    const canvas = useCanvasStore(scope)
    chat.activeTab = "agent"
    chat.messagesByTab.agent = [
      {
        id: "reply",
        role: "assistant",
        parts: [{ type: "text", content: "##canvas name=old lang=py##\nprint('old')\n##canvas##" }],
      },
    ]

    const Probe = defineComponent({
      setup() {
        useArtifactDetector(scope, { active })
        return () => null
      },
    })

    const wrapper = mount(Probe)
    await nextTick()
    expect(canvas.activeArtifact.content).toContain("print('old')")

    // Same message id + part count: the normal length/id watcher does
    // not fire. The activation watcher must still rescan and refresh
    // the artifact when the user returns to this macro tab.
    chat.messagesByTab.agent[0].parts[0].content =
      "##canvas name=new lang=py##\nprint('new')\n##canvas##"
    active.value = true
    await nextTick()

    expect(canvas.artifacts).toHaveLength(1)
    expect(canvas.activeArtifact.content).toContain("print('new')")
    expect(canvas.activeArtifact.name).toBe("new")

    wrapper.unmount()
  })
})
