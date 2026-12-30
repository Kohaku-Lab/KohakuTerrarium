import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { ref } from "vue"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

const { dragState, startFileDrag } = vi.hoisted(() => ({
  dragState: { supported: false },
  startFileDrag: vi.fn(),
}))

vi.mock("@/platform/desktop/hostBridge", async (importOriginal) => ({
  ...(await importOriginal()),
  fileDragOutSupported: () => dragState.supported,
  startFileDrag,
}))

import ToolCallBlock from "./ToolCallBlock.vue"
import { _replayEvents, useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/state/machines/cluster"
import { fileNoteText } from "@/features/chat/message/refused/fileNoteText.js"
import { activeSection } from "@/state/settings/settingsNav"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => import("@/features/chat/subagent/SubagentConversationPanel.vue"))

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  })
  setActivePinia(createPinia())
})

// Render MarkdownRenderer's content into a ``.md`` div so tests can tell
// markdown-rendered text from raw monospace (tool / system) blocks.
const MarkdownStub = {
  props: ["content", "origin"],
  template: `<div class="md" :data-origin="origin">{{ content }}</div>`,
}

function mountBlock(tc, expanded = true, provide = {}) {
  const chat = useChatStore()
  chat._instanceGraphId = "g1"
  chat.activeTab = "root"
  const wrapper = mount(ToolCallBlock, {
    props: { tc, expanded },
    global: { stubs: { MarkdownRenderer: MarkdownStub }, provide },
  })
  return wrapper
}

it.each([
  ["permgate: tool write blocked by user (deny).", "You said no to write."],
  [
    "ERROR: permgate: no response for bash within 30s \u2014 denied.",
    "bash did not run: nobody answered in time.",
  ],
  [
    "permgate: bash did not run, because nobody was here to answer: Allow tool: bash?",
    "bash did not run: nobody answered in time.",
  ],
  ["Agent stopped while this job was still running.", "Stopped together with its creature."],
])("says in one plain line that a call was refused or stopped: %s", (result, said) => {
  const text = mountBlock({
    type: "tool",
    kind: "tool",
    name: "write",
    status: "error",
    result,
  }).text()
  expect(text).toContain(said)
  expect(text).not.toMatch(/ERROR|permgate/)
})

it("says how a program ended without the server's sentence, and another error as it is", () => {
  const failure = (result) =>
    mountBlock({ type: "tool", kind: "tool", name: "bash", status: "error", result }, false)
      .find("[data-testid=tool-failure]")
      .text()
  expect(failure("ERROR: Command exited with code -1\nTraceback")).toBe("exit code -1")
  expect(failure("ERROR: No such file")).toBe("No such file")
})

it("shows a real error and an output that quotes a refusal as they are", () => {
  const quoted = "permgate: tool write blocked by user (deny)."
  expect(
    mountBlock({ type: "tool", kind: "tool", name: "read", status: "done", result: quoted }).text(),
  ).toContain(quoted)
  const failed = "ERROR: No such file"
  expect(
    mountBlock({
      type: "tool",
      kind: "tool",
      name: "read",
      status: "error",
      result: failed,
    }).text(),
  ).toContain(failed)
})

it("passes the Dashboard origin to tool-result Markdown", () => {
  const href = `${window.location.origin}/sessions/tool-result`
  const wrapper = mountBlock({
    type: "tool",
    id: "tool-origin",
    name: "read",
    kind: "tool",
    status: "done",
    resultParts: [{ type: "text", text: `[session](${href})` }],
  })

  expect(wrapper.get(".md").attributes("data-origin")).toBe(window.location.origin)
})

function convButton(wrapper) {
  return wrapper.findAll("button").find((b) => b.text().includes("Conversation"))
}

const subagentTc = () => ({
  type: "tool",
  id: "t1",
  jobId: "job_x",
  name: "explore",
  kind: "subagent",
  args: {},
  status: "done",
  result: "ok",
  children: [],
})

describe("ToolCallBlock — sub-agent model identity", () => {
  it("shows the canonical selector and falls back to the actual model", () => {
    const canonical = subagentTc()
    canonical.llm_name = "anthropic/worker@reasoning=high"
    canonical.model = "claude-actual"
    expect(mountBlock(canonical).text()).toContain("model: worker@reasoning=high")

    const raw = subagentTc()
    raw.model = "raw-worker-model"
    expect(mountBlock(raw).text()).toContain("raw-worker-model")

    expect(mountBlock(subagentTc()).text()).not.toContain("model:")
  })
})

describe("ToolCallBlock — a sub-agent that opens by itself", () => {
  const running = (calls) => ({
    ...subagentTc(),
    status: "running",
    children: Array.from({ length: calls }, (_, i) => ({ type: "tool", name: `call${i}` })),
  })

  /** A row whose `toggle` opens and closes it, and what the user can do with it. */
  function row() {
    const wrapper = mountBlock(running(0), false)
    const settle = async () => {
      await wrapper.setProps({ expanded: (wrapper.emitted("toggle")?.length || 0) % 2 === 1 })
      return wrapper.props("expanded")
    }
    return {
      calls: async (count) => {
        await wrapper.setProps({ tc: running(count) })
        return settle()
      },
      press: async () => {
        await wrapper.get("[data-testid=tool-toggle]").trigger("click")
        return settle()
      },
    }
  }

  afterEach(() => vi.useRealTimers())

  it("stays open for a press that came as it opened, and closes at the next one", async () => {
    vi.useFakeTimers()
    const one = row()
    expect(await one.calls(1)).toBe(true)
    vi.advanceTimersByTime(300)
    expect(await one.press()).toBe(true)
    expect(await one.press()).toBe(false)
    expect(await one.calls(2)).toBe(false)
  })

  it("closes at the first press once it has been open for a while", async () => {
    vi.useFakeTimers()
    const one = row()
    expect(await one.calls(1)).toBe(true)
    vi.advanceTimersByTime(1500)
    expect(await one.press()).toBe(false)
  })

  it("does not open again after the user closed it before its first call", async () => {
    const one = row()
    expect(await one.press()).toBe(true)
    expect(await one.press()).toBe(false)
    expect(await one.calls(1)).toBe(false)
  })
})

describe("ToolCallBlock — generated artifacts", () => {
  it("previews generated images while the tool details stay collapsed", () => {
    const imageUrl = "/api/sessions/s1/artifacts/generated_images/grok_123.jpeg"
    const wrapper = mountBlock(
      {
        type: "tool",
        id: "t-image-preview",
        name: "grok_image_gen",
        kind: "tool",
        args: {},
        status: "done",
        result: imageUrl,
        resultParts: [{ type: "image_url", image_url: { url: imageUrl } }],
      },
      false,
    )

    expect(wrapper.find(`img[src="${imageUrl}"]`).exists()).toBe(true)
  })

  it("previews generated videos while the tool details stay collapsed", () => {
    const videoUrl = "/api/sessions/s1/artifacts/generated_videos/grok_123.mp4"
    const wrapper = mountBlock(
      {
        type: "tool",
        id: "t-video-preview",
        name: "video_gen",
        kind: "tool",
        args: {},
        status: "done",
        result: videoUrl,
        resultParts: [
          {
            type: "file",
            file: { path: videoUrl, name: "grok_123.mp4", mime: "video/mp4" },
          },
        ],
      },
      false,
    )

    expect(wrapper.find(`video[src="${videoUrl}"]`).exists()).toBe(true)
  })

  it("folds media away with the block when the tool's policy is not pinned", async () => {
    const seen = "file:///tmp/seen.png"
    const tc = {
      type: "tool",
      id: "t-read-image",
      name: "read",
      kind: "tool",
      args: { path: "/tmp/seen.png" },
      status: "done",
      result: "Image: /tmp/seen.png",
      resultParts: [
        { type: "text", text: "Image: /tmp/seen.png" },
        { type: "image_url", image_url: { url: seen }, meta: { source_type: "file" } },
      ],
      resultMeta: { media: { persist: false, pinned: false } },
    }
    const collapsed = mountBlock(tc, false)
    expect(collapsed.find("img").exists()).toBe(false)
    expect(collapsed.find('[data-testid="tool-media-pinned"]').exists()).toBe(false)

    const expanded = mountBlock(tc, true)
    const img = expanded.find('[data-testid="tool-media-collapsible"] img')
    expect(img.exists()).toBe(true)
    // A file reference loads through the raw file route, never as file://.
    expect(img.attributes("src")).toBe("/api/files/raw?path=%2Ftmp%2Fseen.png")
  })

  it("does not preview media from non-artifact URLs", () => {
    const wrapper = mountBlock(
      {
        type: "tool",
        id: "t-unsafe-preview",
        name: "grok_image_gen",
        kind: "tool",
        args: {},
        status: "done",
        result: "unsafe",
        resultParts: [
          { type: "image_url", image_url: { url: "javascript:alert(1)" } },
          {
            type: "file",
            file: { path: "https://evil.invalid/video.mp4", mime: "video/mp4" },
          },
        ],
      },
      false,
    )

    expect(wrapper.find("img").exists()).toBe(false)
    expect(wrapper.find("video").exists()).toBe(false)
  })

  it("shows stable relative paths as links", () => {
    const wrapper = mountBlock({
      type: "tool",
      id: "t-artifact",
      name: "grok_image_gen",
      kind: "tool",
      args: {},
      status: "done",
      result: "image",
      resultMeta: {
        artifacts: [
          {
            kind: "image",
            relative_path: "generated_images/grok_123.jpeg",
            url: "/api/sessions/s1/artifacts/generated_images/grok_123.jpeg",
          },
        ],
      },
    })

    const link = wrapper.find('a[href*="generated_images/grok_123.jpeg"]')
    expect(link.exists()).toBe(true)
    expect(link.text()).toBe("generated_images/grok_123.jpeg")
  })

  it("does not render unsafe artifact links", () => {
    const wrapper = mountBlock({
      type: "tool",
      id: "t-unsafe-artifact",
      name: "grok_image_gen",
      kind: "tool",
      args: {},
      status: "done",
      result: "image",
      resultMeta: {
        artifacts: [
          {
            kind: "image",
            relative_path: "generated_images/unsafe.jpeg",
            url: "javascript:alert(1)",
          },
        ],
      },
    })

    expect(wrapper.find("a").exists()).toBe(false)
    expect(wrapper.text()).not.toContain("generated_images/unsafe.jpeg")
  })
})

describe("ToolCallBlock — generated image drag out", () => {
  const imageUrl = "/api/sessions/s1/artifacts/generated_images/cat.png"
  const imageTc = () => ({
    type: "tool",
    id: "t-image-drag",
    name: "image_gen",
    kind: "tool",
    args: {},
    status: "done",
    result: imageUrl,
    resultParts: [{ type: "image_url", image_url: { url: imageUrl } }],
  })
  const dragStart = (wrapper) => {
    const event = new Event("dragstart", { cancelable: true, bubbles: true })
    wrapper.get("img").element.dispatchEvent(event)
    return event
  }

  let fetchMock
  beforeEach(() => {
    startFileDrag.mockReset()
    fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({ path: "/home/u/s1.artifacts/generated_images/cat.png" }),
    }))
    vi.stubGlobal("fetch", fetchMock)
  })
  afterEach(() => {
    dragState.supported = false
    vi.unstubAllGlobals()
  })

  it("does not start a native drag when an image preview is clicked", async () => {
    dragState.supported = true
    await mountBlock(imageTc(), false).get("img").trigger("click")
    await flushPromises()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(startFileDrag).not.toHaveBeenCalled()
  })

  it("hands a dragged artifact image to the shell as its resolved local file", async () => {
    dragState.supported = true
    const event = dragStart(mountBlock(imageTc(), false))
    await flushPromises()

    expect(event.defaultPrevented).toBe(true)
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/sessions/s1/artifact-path/generated_images/cat.png",
    )
    expect(startFileDrag).toHaveBeenCalledWith(["/home/u/s1.artifacts/generated_images/cat.png"])
  })

  it("leaves the browser's own image drag alone without a shell or a session artifact", async () => {
    const noShell = dragStart(mountBlock(imageTc(), false))
    dragState.supported = true
    const lookedAt = {
      ...imageTc(),
      resultParts: [{ type: "image_url", image_url: { url: "file:///tmp/look.png" } }],
    }
    const notArtifact = dragStart(mountBlock(lookedAt, false))
    await flushPromises()

    expect(noShell.defaultPrevented).toBe(false)
    expect(notArtifact.defaultPrevented).toBe(false)
    expect(fetchMock).not.toHaveBeenCalled()
    expect(startFileDrag).not.toHaveBeenCalled()
  })
})

describe("ToolCallBlock — sub-agent conversation (UXI-05)", () => {
  it("shows the send box for ANY messageable sub-agent (gated on can_receive, not interactive) and targets by job_id", async () => {
    // ``interactive:false`` but ``can_receive:true`` — the box must still
    // show: every live run is messageable now, not only interactive ones.
    const getConv = vi.spyOn(terrariumAPI, "getSubagentConversation").mockResolvedValue({
      live: true,
      can_receive: true,
      interactive: false,
      messages: [{ role: "user", content: "hi" }],
    })
    const send = vi.spyOn(terrariumAPI, "sendSubagentMessage").mockResolvedValue({ status: "sent" })

    const wrapper = mountBlock(subagentTc())
    await convButton(wrapper).trigger("click")
    await flushPromises()

    // Live block identifies by the job_id it already holds.
    expect(getConv).toHaveBeenCalledWith("g1", "root", {
      jobId: "job_x",
      name: "explore",
    })
    const textarea = wrapper.find("textarea")
    expect(textarea.exists()).toBe(true)

    await textarea.setValue("keep going")
    await wrapper
      .findAll("button")
      .find((b) => b.text().trim() === "Send")
      .trigger("click")
    await flushPromises()

    // job_id is forwarded so the backend targets THIS live run precisely.
    expect(send).toHaveBeenCalledWith("g1", "root", "explore", "keep going", "job_x")
    // Re-fetches after a successful send.
    expect(getConv).toHaveBeenCalledTimes(2)

    getConv.mockRestore()
    send.mockRestore()
  })

  it("uses the persisted viewer API inside saved session history", async () => {
    const chat = useChatStore()
    chat._instanceId = "session:saved-session"
    chat._instanceGraphId = null
    chat.activeTab = "root"
    const liveRead = vi.spyOn(terrariumAPI, "getSubagentConversation")
    const savedRead = vi.spyOn(sessionAPI, "getSubagentConversation").mockResolvedValue({
      live: false,
      can_receive: false,
      messages: [{ role: "assistant", content: "saved answer" }],
    })

    const wrapper = mountBlock(subagentTc())
    await convButton(wrapper).trigger("click")
    await flushPromises()

    expect(liveRead).not.toHaveBeenCalled()
    expect(savedRead).toHaveBeenCalledWith("saved-session", {
      parent: "root",
      jobId: "job_x",
      name: "explore",
    })
    expect(wrapper.text()).toContain("saved answer")
    expect(wrapper.find("textarea").exists()).toBe(false)

    liveRead.mockRestore()
    savedRead.mockRestore()
  })

  it("polls the open transcript while the run is live and stops once it settles", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] })
    const getConv = vi.spyOn(terrariumAPI, "getSubagentConversation").mockResolvedValue({
      live: true,
      can_receive: true,
      messages: [{ role: "user", content: "hi" }],
    })
    const tc = subagentTc()
    tc.status = "running"
    const wrapper = mountBlock(tc)
    await convButton(wrapper).trigger("click")
    await flushPromises()
    expect(getConv).toHaveBeenCalledTimes(1)

    // Live run: the interval refreshes silently — no re-toggle needed.
    vi.advanceTimersByTime(1600)
    await flushPromises()
    expect(getConv).toHaveBeenCalledTimes(2)

    // Run settles: the status flip drives one final refresh…
    getConv.mockResolvedValue({
      live: false,
      can_receive: false,
      messages: [
        { role: "user", content: "hi" },
        { role: "assistant", content: "done" },
      ],
    })
    await wrapper.setProps({ tc: { ...tc, status: "done" } })
    await flushPromises()
    expect(getConv).toHaveBeenCalledTimes(3)

    // …after which polling stops.
    vi.advanceTimersByTime(6000)
    await flushPromises()
    expect(getConv).toHaveBeenCalledTimes(3)

    getConv.mockRestore()
    vi.useRealTimers()
  })

  it("says that the machine is away, and reads the conversation once it is back", async () => {
    const getConv = vi
      .spyOn(terrariumAPI, "getSubagentConversation")
      .mockRejectedValueOnce({ response: { data: { detail: "not found" } } })
      .mockResolvedValue({ live: false, messages: [{ role: "assistant", content: "three jars" }] })
    const chat = useChatStore()
    chat.awayByTab = { root: "desk" }
    const wrapper = mountBlock(subagentTc())
    await convButton(wrapper).trigger("click")
    await flushPromises()
    expect(wrapper.text()).toContain("desk is away.")
    expect(wrapper.text()).not.toContain("not found")

    chat.awayByTab = {}
    await flushPromises()
    expect(wrapper.text()).toContain("three jars")
    expect(wrapper.text()).not.toContain("desk is away.")
    getConv.mockRestore()
  })

  it("falls back to identifying by name when the part carries no job_id", async () => {
    const getConv = vi
      .spyOn(terrariumAPI, "getSubagentConversation")
      .mockResolvedValue({ live: false, messages: [] })

    const tc = subagentTc()
    tc.jobId = ""
    const wrapper = mountBlock(tc)
    await convButton(wrapper).trigger("click")
    await flushPromises()

    expect(getConv).toHaveBeenCalledWith("g1", "root", { name: "explore" })
    getConv.mockRestore()
  })
})

describe("ToolCallBlock — sub-agent transcript renderer (UXI-05)", () => {
  const transcript = () => [
    { role: "system", content: "You are an explorer. FOLLOW_THE_RULES precisely." },
    { role: "user", content: "find the auth flow" },
    {
      role: "assistant",
      content: "",
      tool_calls: [
        { id: "c1", function: { name: "grep", arguments: '{"pattern":"login"}' } },
        { id: "c2", function: { name: "read_file", arguments: '{"path":"auth.py"}' } },
      ],
    },
    { role: "tool", tool_call_id: "c1", content: "auth.py:12: def login(): RAW_TOOL_OUTPUT" },
    { role: "assistant", content: "Found the auth flow in **auth.py**." },
  ]

  async function openTranscript() {
    const getConv = vi
      .spyOn(terrariumAPI, "getSubagentConversation")
      .mockResolvedValue({ live: false, can_receive: false, messages: transcript() })
    const wrapper = mountBlock(subagentTc())
    await convButton(wrapper).trigger("click")
    await flushPromises()
    return { wrapper, getConv }
  }

  it("expands a tool-call accordion to reveal the raw result (not markdown)", async () => {
    const { wrapper, getConv } = await openTranscript()
    const run = wrapper.find('button[aria-expanded][aria-label*="read_file"]')
    await run.trigger("click")
    const grepHeader = wrapper.find('button[aria-expanded][aria-label^="Tool grep"]')
    expect(grepHeader.exists()).toBe(true)
    await grepHeader.trigger("click")
    await flushPromises()

    expect(wrapper.text()).toContain("RAW_TOOL_OUTPUT")
    // Tool output renders in the standard mono block, NOT via MarkdownRenderer.
    const mds = wrapper.findAll(".md")
    expect(mds.some((m) => m.text().includes("RAW_TOOL_OUTPUT"))).toBe(false)
    getConv.mockRestore()
  })
})

it("shows which job a call waits for, until it goes on or is a tab's own business", async () => {
  const chat = useChatStore()
  chat.messagesByTab = { root: [] }
  const send = (activity_type, extra) =>
    chat._handleActivity("root", { activity_type, name: "edit", job_id: "edit_1", ...extra })
  send("tool_start", { args: { path: "a.py" } })
  const [tc] = chat.messagesByTab.root.flatMap((m) => m.parts).filter((p) => p.type === "tool")
  const wrapper = mountBlock(tc)
  const waiting = () => wrapper.find("[data-testid='tool-waiting']")
  expect(waiting().exists()).toBe(false)

  const held = {
    waiting_for: "bash_9",
    waiting_for_tool: "bash",
    waiting_for_about: "npm run dev",
  }
  chat._handleActivity("other", { activity_type: "tool_waiting", job_id: "edit_1", ...held })
  chat._handleActivity("root", { activity_type: "tool_waiting", job_id: "gone_1", ...held })
  await flushPromises()
  expect(waiting().exists()).toBe(false)

  send("tool_waiting", held)
  await flushPromises()
  expect(waiting().text()).toBe("waiting for bash · npm run dev")
  expect(waiting().find("button").exists()).toBe(false)
  expect(chat.messagesByTab.root.flatMap((m) => m.parts)).toHaveLength(1)

  send("tool_waiting", { waiting_for: "" })
  await flushPromises()
  expect(waiting().exists()).toBe(false)
  send("tool_waiting", held)
  send("tool_done", { result: "ok" })
  await flushPromises()
  expect(waiting().exists()).toBe(false)
})

it("names the job a call waits for as its own row does, and stops that job, not the call", async () => {
  const chat = useChatStore()
  chat.messagesByTab = { root: [] }
  chat._instanceGraphId = "g1"
  const send = (activity_type, job_id, extra) =>
    chat._handleActivity("root", { activity_type, name: job_id.split("_")[0], job_id, ...extra })
  send("tool_start", "bash_9", { name: "bash[9]" })
  send("tool_start", "edit_1", { args: { path: "a.py" } })
  const held = { waiting_for: "bash_9", waiting_for_tool: "bash", waiting_for_about: "npm run dev" }
  send("tool_waiting", "edit_1", held)
  const calls = chat.messagesByTab.root.flatMap((m) => m.parts).filter((p) => p.type === "tool")
  const wrapper = mountBlock(calls.find((part) => part.jobId === "edit_1"))
  await flushPromises()
  const line = wrapper.get("[data-testid='tool-waiting']")
  expect(line.text()).toContain("waiting for bash · npm run dev")
  const button = wrapper.get("[data-testid='tool-waiting-stop']")
  expect(button.attributes("title")).toBe("Stop bash[9]")

  const stop = vi.spyOn(terrariumAPI, "stopCreatureTask")
  stop.mockRejectedValueOnce(new Error("no route"))
  await button.trigger("click")
  await vi.waitFor(() => expect(line.get("[role='alert']").text()).toBe("no route"))
  stop.mockResolvedValueOnce({})
  await button.trigger("click")
  await vi.waitFor(() => expect(button.attributes("disabled")).toBeDefined())
  expect(stop.mock.calls).toEqual([
    ["g1", "root", "bash_9"],
    ["g1", "root", "bash_9"],
  ])
  expect(line.find("[role='alert']").exists()).toBe(false)
  expect(wrapper.emitted("toggle")).toBeUndefined()

  // A client that cannot stop a single job says what is waited for, without a button.
  vi.spyOn(terrariumAPI, "stopCreatureTask", "get").mockReturnValue(undefined)
  const bare = mountBlock(calls.find((part) => part.jobId === "edit_1"))
  expect(bare.get("[data-testid='tool-waiting']").text()).toContain("waiting for bash")
  expect(bare.find("[data-testid='tool-waiting-stop']").exists()).toBe(false)
  vi.restoreAllMocks()
})

it("shows a call that never started as that, not as a failed one, without opening it", async () => {
  const chat = useChatStore()
  chat.messagesByTab = { root: [] }
  const end = (job_id, final_state) => {
    const call = { name: "bash", job_id }
    chat._handleActivity("root", { activity_type: "tool_start", ...call })
    chat._handleActivity("root", {
      activity_type: "tool_error",
      error: "Not started. The lock is held.",
      final_state,
      ...call,
    })
    const parts = chat.messagesByTab.root.flatMap((m) => m.parts)
    return mountBlock(parts.find((part) => part.jobId === job_id))
  }
  const never = end("bash_1", "not_started")
  expect(never.get("[data-testid='tool-not-started']").text()).toBe("not started")
  expect(never.text()).not.toContain("\u2717")
  const failed = end("bash_2", "error")
  expect(failed.find("[data-testid='tool-not-started']").exists()).toBe(false)
  expect(failed.text()).toContain("\u2717")
})

it("takes the waits of a history read, unless the stream has said something newer", () => {
  const chat = useChatStore()
  const now = Date.now()
  const waitOf = (id) => chat.runningJobs[id].waitingFor?.id
  const job = (extra) => ({ name: "edit", type: "tool", tab: "root", startedAt: now, ...extra })
  const old = { waitingFor: { id: "gone_1", name: "bash" }, waitChangedAt: now - 5000 }
  chat.runningJobs = {
    missed: job(),
    over: job(old),
    newer: job({ waitingFor: null, waitChangedAt: now + 5000 }),
    elsewhere: job({ ...old, tab: "other" }),
  }
  const holder = { id: "bash_9", tool: "bash", about: "npm run dev" }
  chat._restoreWaits("root", { missed: holder, newer: holder }, now)
  expect(chat.runningJobs.missed.waitingFor).toEqual({
    id: "bash_9",
    name: "bash",
    about: "npm run dev",
    window: "",
  })
  expect(["over", "newer", "elsewhere"].map(waitOf)).toEqual([undefined, undefined, "gone_1"])
})

it("does not claim that a call runs while its machine is away", async () => {
  const tc = { type: "tool", id: "t1", jobId: "j1", name: "bash", kind: "tool", status: "running" }
  const wrapper = mountBlock({ ...tc, startedAt: Date.now() - 5000 })
  const chat = useChatStore()
  expect(wrapper.text()).toContain("\u2699")
  chat.sessionInfo = { ...chat.sessionInfo, homeNode: "desk" }
  const cluster = useClusterStore()
  cluster.$patch({ mode: "lab-host", away: [{ nodeId: "desk", since: 1, sessions: ["g1"] }] })
  await flushPromises()
  expect(wrapper.text()).not.toContain("\u2699")
  expect(wrapper.text()).not.toMatch(/\d+(\.\d)?s/)
  expect(wrapper.text()).toContain("away")
  expect(wrapper.text()).toContain("desk is away. How this went shows once it is back.")
  expect(wrapper.findAll("button").some((b) => b.text().includes("bg"))).toBe(false)
})

it("shows in which window of the user's desktop a call works, with a stop beside it", async () => {
  const chat = useChatStore()
  chat.messagesByTab = { root: [] }
  chat._instanceGraphId = "g1"
  const send = (activity_type, extra) =>
    chat._handleActivity("root", {
      activity_type,
      name: "computer_do[a1b2c3]",
      job_id: "do_1",
      ...extra,
    })
  send("tool_start", { args: {} })
  const [tc] = chat.messagesByTab.root.flatMap((m) => m.parts).filter((p) => p.type === "tool")
  const wrapper = mountBlock(tc)
  const line = () => wrapper.find("[data-testid='work-window']")
  expect(line().exists()).toBe(false)

  const waits = { waiting_for: "user", waiting_for_tool: "you", waiting_for_about: "x" }
  send("tool_waiting", waits)
  await flushPromises()
  const waiting = wrapper.get("[data-testid='tool-waiting']")
  expect(waiting.text()).toContain("waits until you give the screen back")
  send("tool_waiting", { ...waits, waiting_for_window: "Notes" })
  await flushPromises()
  expect(waiting.text()).toContain("waits while you work in Notes")
  expect(line().exists()).toBe(false)
  const stop = vi.spyOn(terrariumAPI, "stopCreatureTask").mockResolvedValue({})
  await wrapper.get("[data-testid='tool-waiting-stop']").trigger("click")
  await vi.waitFor(() => expect(stop).toHaveBeenCalledWith("g1", "root", "do_1"))
  stop.mockClear()
  chat.runningJobs.do_1.cancelling = false
  send("tool_waiting", { waiting_for: "" })
  send("tool_window", { works_in: "Notes", works_in_users: false })
  await flushPromises()
  expect(line().text()).toContain("Works in Notes")
  expect(wrapper.find("[data-testid='work-window-yours']").exists()).toBe(false)
  send("tool_window", { works_in: "Heart - Krita", works_in_users: true })
  await flushPromises()
  expect(line().text()).toContain("Works in Heart - Krita")
  expect(wrapper.get("[data-testid='work-window-yours']").text()).toBe("your window")

  await wrapper.get("[data-testid='work-window-stop']").trigger("click")
  await vi.waitFor(() => expect(stop).toHaveBeenCalledWith("g1", "root", "do_1"))
  send("tool_done", { result: "ok" })
  await flushPromises()
  expect(line().exists()).toBe(false)
})

describe("the tokens of a sub-agent on its card", () => {
  const used = (prompt, completion, cached) => ({
    total_tokens: prompt + completion,
    prompt_tokens: prompt,
    completion_tokens: completion,
    cached_tokens: cached,
  })
  const line = (part) => {
    const usage = mountBlock(part).find('[data-testid="subagent-usage"]')
    return usage.exists() ? usage.text().replace(/\s+/g, " ") : ""
  }
  const run = { name: "explore", job_id: "agent_1" }

  it("show the cached part of the input, live and replayed, running and finished", () => {
    const chat = useChatStore()
    chat.messagesByTab = { root: [] }
    const live = (activity_type, extra) =>
      chat._handleActivity("root", { activity_type, subagent: "explore", ...run, ...extra })
    const part = () => chat.messagesByTab.root.at(-1).parts[0]

    live("subagent_start", { args: { task: "scan" } })
    live("subagent_token_update", used(500, 20, 0))
    expect(line(part())).toBe("500 in, 20 out")
    live("subagent_token_update", used(1500, 40, 1200))
    expect(line(part())).toBe("1.5K in (1.2K of it cached), 40 out")
    live("subagent_done", { result: "found", turns: 2, ...used(2500, 60, 2200) })
    expect(line(part())).toBe("2.5K in (2.2K of it cached), 60 out")

    const event = (type, extra) => ({ type, ...run, ...extra })
    const replayed = (...events) => _replayEvents([], events).messages.at(-1).parts[0]
    const running = [
      event("subagent_call", { task: "scan" }),
      event("subagent_token_usage", used(1500, 40, 1200)),
    ]
    expect(line(replayed(...running))).toBe("1.5K in (1.2K of it cached), 40 out")
    const result = event("subagent_result", { output: "found", ...used(2500, 60, 2200) })
    // A late report of the running sub-agent leaves the final figures alone.
    expect(line(replayed(...running, result, running[1]))).toBe(
      "2.5K in (2.2K of it cached), 60 out",
    )
  })
})

it.each([
  ["bash", true, false],
  ["bash", false, true],
  ["read", true, true],
])(
  "offers the background while %s runs and an approval of bash waits (%s): %s",
  (name, open, offered) => {
    const chat = useChatStore()
    chat.runningJobs = { j1: { promotable: true } }
    const payload = { tool: "bash", options: [{ id: "allow_once" }, { id: "deny" }] }
    const ask = {
      role: "ui_event",
      eventId: "w1",
      uiEventType: "confirm",
      interactive: true,
      replied: !open,
      payload,
    }
    chat.messagesByTab = { ada: [ask], root: [] }
    const tc = { type: "tool", id: "j1", jobId: "j1", name, kind: "tool", status: "running" }
    const w = mountBlock({ ...tc, startedAt: Date.now() - 5000 }, true, { messageTab: ref("ada") })
    expect(w.find('[data-testid="tool-promote"]').exists()).toBe(offered)
  },
)

describe("a call that a service refused", () => {
  const NO_KEY = "No key for DeepSeek is saved.\nRun: kt config key set deepseek"
  const DENIED = "notes (MCP) does not let KT in without a valid sign-in.\nHTTP 401 from notes"
  const block = (name, error, expanded = true) =>
    mountBlock(
      { type: "tool", id: "j1", name, kind: "tool", status: "error", result: `ERROR: ${error}` },
      expanded,
    )
  const open = (row) => row.find("[data-action=refused-open]")

  it.each([
    ["web_search", NO_KEY, "providers", "options of web_search"],
    ["image_gen", "Nobody is signed in to ChatGPT.", "providers", "Sign in"],
    ["image_gen", "Your sign-in at ChatGPT has expired.", "providers", "Sign in again"],
    ["mcp_call", DENIED, "mcp", "HTTP 401 from notes"],
  ])("leads from %s to the settings that help", async (name, error, section, said) => {
    const row = block(name, error)
    expect(row.text()).toContain(said)
    expect(row.text()).not.toMatch(/ERROR|chat\.refused|kt config/)
    await open(row).trigger("click")
    expect(activeSection.value).toBe(section)
  })

  it.each([
    ["web_fetch", "example.com has no such page. It said: HTTP 404", "HTTP 404"],
    ["web_search", "DuckDuckGo gets too many requests.", "DuckDuckGo gets too many requests"],
  ])("offers no button where the settings do not help: %s", (name, error, said) => {
    const row = block(name, error)
    expect(row.text()).toContain(said)
    expect(open(row).exists()).toBe(false)
  })

  it("sends somebody who may not change the settings to whoever runs this KT", () => {
    useAuthStore().capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
    const row = block("web_search", NO_KEY)
    expect(row.text()).toContain("whoever runs this KT")
    expect(open(row).exists()).toBe(false)
  })

  it("is told in the language of the user, closed and in the notes of a session", async () => {
    await loadLocale("de")
    useLocaleStore().locale = "de"
    const { t } = useI18n()
    const title = (kind, service) => t(`chat.refused.title.${kind}`, { service })
    expect(block("web_search", NO_KEY, false).text()).toContain(title("no_key", "DeepSeek"))
    const missing = fileNoteText(t, { kind: "mcp_missing", server: "notes", error: DENIED })
    expect(missing).toContain(title("denied", "notes (MCP)"))
    const failed = { kind: "plugin_failed", plugin: "limit", hook: "on_load", error: "no file" }
    expect(fileNoteText(t, failed)).toMatch(/„limit“ .*on_load[^]*no file/)
    const unchecked = { ...failed, kind: "call_unchecked", tool: "write" }
    expect(fileNoteText(t, unchecked)).toMatch(/„limit“ .*write[^]*no file/)
    const from = { part: "scan", package: "shopkit 1.0.0" }
    const held = { ...from, kind: "held_up", hook: "pre_llm_call", seconds: 7 }
    expect(fileNoteText(t, held)).toMatch(/„scan · pre_llm_call \(shopkit 1\.0\.0\)“ .* 7 s/)
    const output = { ...from, kind: "output_failed", error: "no paper" }
    expect(fileNoteText(t, output)).toMatch(/„scan \(shopkit 1\.0\.0\)“ [^]*no paper/)
    expect(fileNoteText(t, { ...from, kind: "text_repeated" })).toContain("„scan (shopkit 1.0.0)“")
    const lost = { kind: "key_missing", key: "notes.env.KEY", command: "kt config key set k1" }
    expect(fileNoteText(t, lost)).toMatch(/notes\.env\.KEY.*„kt config key set k1“/)
    expect(fileNoteText(t, { ...lost, file: "ann.yaml" })).toContain("ann.yaml")
    const picture = { kind: "picture_left_out", count: 1, service: "acme", said: "Invalid image." }
    expect(fileNoteText(t, picture)).toContain(
      t("chat.refused.said", { service: "acme", said: "Invalid image." }),
    )
    expect(fileNoteText(t, { ...picture, subagent: "explore" })).toContain("explore")
    useLocaleStore().locale = "en"
  })
})

it.each([
  ["group_send", { delivered: false, to: "scout", held_for: "quarry", note: "waits" }, /quarry/],
  ["send_channel", { channel: "team", held_for: ["quarry", "attic"] }, /quarry, attic/],
  ["group_send", { delivered: false, to: "scout", team_comes_back: true }, /team is just coming/],
  ["group_send", { delivered: true, to: "scout" }, null],
  ["read", { held_for: "quarry" }, null],
])("says that the message of %s waits for a machine that was away", (name, result, said) => {
  const tc = { type: "tool", name, status: "done", args: {}, result: JSON.stringify(result) }
  const line = mountBlock(tc, false).find("[data-testid='tool-held']")
  expect(line.exists()).toBe(!!said)
  if (said) expect(line.text()).toMatch(said)
})
