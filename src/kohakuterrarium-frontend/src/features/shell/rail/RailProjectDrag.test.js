import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"

import RailProjects from "./RailProjects.vue"
import RailProjectRow from "./RailProjectRow.vue"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useChatStore } from "@/features/chat/store/chat"
import { useProjectsStore } from "@/features/shell/store/projects"
import ChatComposerBar from "@/features/session/chat/ChatComposerBar.vue"
import { useComposerSend } from "@/features/session/chat/useComposerSend"
import { projectMoveMessage } from "@/features/shell/store/projectMove"
import projectDragStrings from "@/platform/i18n/locales/projectDrag"

const { projects, sessions, terrarium, toast } = vi.hoisted(() => ({
  projects: {
    list: vi.fn(),
    reorder: vi.fn(),
    add: vi.fn(),
    update: vi.fn(),
    forget: vi.fn(),
    getSessionOrder: vi.fn(),
    setSessionOrder: vi.fn(),
  },
  sessions: { list: vi.fn(), listOpen: vi.fn(), moveToProject: vi.fn() },
  terrarium: { executeCreatureCommand: vi.fn() },
  toast: { error: vi.fn(), warning: vi.fn() },
}))
vi.mock("@/platform/api/api", () => ({
  projectsAPI: projects,
  sessionAPI: sessions,
  attachAPI: {},
  terrariumAPI: terrarium,
  agentAPI: {},
}))
vi.mock("element-plus", () => ({ ElMessage: toast, ElMessageBox: {} }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
  translate: (_locale, key) => key,
  conflictCodeText: () => null,
}))
vi.mock("@/features/shell/newSession/NewSessionDialog.vue", () => ({
  default: { template: "<div />" },
}))
vi.mock("@/design/folders/DirectoryPickerDialog.vue", () => ({
  default: { template: "<div />" },
}))

const project = (id, pinned = false, node = null) => ({
  id,
  path: `/work/${id}`,
  name: id,
  node,
  pinned,
  session_count: 1,
})
const pinned = project("pin", true)
const source = project("source")
const target = project("target")
const remote = project("remote", false, "worker")
const session = { name: "session.kohakutr", title: "Example" }
const open = (project, pending = false) => ({
  id: "conversation",
  runtime_id: "runtime",
  saved_name: session.name,
  is_live: true,
  project,
  pwd_change_pending: pending,
})
const heading = (w, id) => w.get(`[data-test="project-${id}"] [data-test="project-row"]`)
const row = (w, id, name = session.name) =>
  w.find(`[data-test="project-${id}"] [data-test="project-session-${name}"]`)
const names = (w) => w.findAll('[data-test="project-name"]').map((n) => n.text())
const shown = (w, id) =>
  w
    .findAll(
      `[data-test="project-${id}"] [data-test^="project-session-"]:not([data-test="project-session-running"])`,
    )
    .map((r) => r.attributes("data-test").slice("project-session-".length))
const insertionLine = '[data-test="project-insertion-line"]'

function transfer() {
  const types = []
  return { types, setData: (type) => types.push(type) }
}

function dragEvent(element, type, dataTransfer, clientY) {
  const event = new MouseEvent(type, { bubbles: true, cancelable: true, clientY })
  Object.assign(event, { dataTransfer })
  element.element.dispatchEvent(event)
  return event
}

async function drop(from, onto, clientY = 1) {
  const dataTransfer = transfer()
  await from.trigger("dragstart", { dataTransfer })
  dragEvent(onto, "dragover", dataTransfer, clientY)
  dragEvent(onto, "drop", dataTransfer, clientY)
  await from.trigger("dragend", { dataTransfer })
  return dataTransfer.dropEffect
}

async function mountRail({ expand = false, attachTo, rowUpdated } = {}) {
  const w = mount(RailProjects, {
    attachTo,
    global: {
      stubs: { teleport: true },
      mixins: [
        {
          updated() {
            if (this.$props.project?.id === target.id) rowUpdated?.()
          },
        },
      ],
    },
  })
  await flushPromises()
  if (expand) {
    await heading(w, source.id).trigger("click")
    await heading(w, target.id).trigger("click")
    await flushPromises()
  }
  return w
}

let indexedAt
let openRows
let storedOrders
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.removeItem("kt.rail.projects.expanded")
  vi.resetAllMocks()
  indexedAt = source.id
  openRows = []
  storedOrders = { [source.id]: [session.name], [target.id]: [] }
  projects.getSessionOrder.mockImplementation(async (id) => ({ order: storedOrders[id] || [] }))
  projects.setSessionOrder.mockImplementation(async (id, order) => {
    storedOrders[id] = [...order]
    return { order: storedOrders[id] }
  })
  projects.list.mockImplementation(async () => ({ projects: [pinned, source, target, remote] }))
  sessions.list.mockImplementation(async ({ project }) => ({
    sessions: project === indexedAt ? [session] : [],
  }))
  sessions.listOpen.mockImplementation(async () => openRows)
})

describe("rail project drag", () => {
  it.each([false, true])(
    "moves projects to their group's end from the tail with expanded=%s",
    async (expand) => {
      const w = await mountRail({ expand })
      const store = useProjectsStore()
      projects.reorder.mockImplementation(async () => ({ projects: [...store.projects] }))
      const tail = w.get('[data-test="projects-tail-dropzone"]')

      for (const id of [source.id, target.id]) {
        const dataTransfer = transfer()
        await heading(w, id).trigger("dragstart", { dataTransfer })
        expect(dragEvent(tail, "dragover", dataTransfer, 100).defaultPrevented).toBe(true)
        await w.vm.$nextTick()
        const last = id === source.id ? target.id : source.id
        const block = w.get(`[data-test="project-${last}"]`)
        const line = block.get(insertionLine)
        expect(line.attributes("data-placement")).toBe("after")
        expect(line.element.parentElement).toBe(block.element)
        dragEvent(tail, "drop", dataTransfer, 100)
        await flushPromises()
        expect(store.projects.filter((p) => !p.pinned && !p.node).at(-1).id).toBe(id)
        expect(store.projects[0].id).toBe(pinned.id)
        expect(projects.reorder).toHaveBeenLastCalledWith(
          expect.objectContaining({
            node: null,
            pinned: false,
            order: expect.arrayContaining([
              expect.objectContaining({ id: source.id }),
              expect.objectContaining({ id: target.id }),
            ]),
          }),
        )
      }
      expect(projects.reorder).toHaveBeenCalledTimes(2)
      expect(w.find(insertionLine).exists()).toBe(false)
      w.unmount()
    },
  )

  it("does not reorder a group already at its end or move sessions or foreign files from the tail", async () => {
    const w = await mountRail({ expand: true })
    const tail = w.get('[data-test="projects-tail-dropzone"]')
    for (const id of [target.id, pinned.id, remote.id]) {
      await drop(heading(w, id), tail)
      await flushPromises()
      expect(projects.reorder).not.toHaveBeenCalled()
      expect(w.find(insertionLine).exists()).toBe(false)
    }
    await drop(row(w, source.id), tail)
    await flushPromises()
    expect(sessions.moveToProject).not.toHaveBeenCalled()
    expect(projects.reorder).not.toHaveBeenCalled()
    const files = { types: ["Files"], dropEffect: "copy" }
    expect(dragEvent(tail, "dragover", files, 100).defaultPrevented).toBe(false)
    expect(dragEvent(tail, "drop", files, 100).defaultPrevented).toBe(false)
    expect(files.dropEffect).toBe("copy")
    w.unmount()
  })

  it("drops a project after an expanded folder and clears the line when leaving its sessions", async () => {
    sessions.list.mockImplementation(async ({ project }) => ({
      sessions:
        project === target.id ? [{ name: "target-saved" }] : project === source.id ? [session] : [],
    }))
    const w = await mountRail({ expand: true })
    const store = useProjectsStore()
    projects.reorder.mockImplementation(async () => ({ projects: [...store.projects] }))
    const block = w.get(`[data-test="project-${target.id}"]`)
    block.element.getBoundingClientRect = () => ({ top: 100, height: 200 })
    const body = row(w, target.id, "target-saved")
    const dataTransfer = transfer()
    await heading(w, source.id).trigger("dragstart", { dataTransfer })
    dragEvent(body, "dragover", dataTransfer, 290)
    await w.vm.$nextTick()
    const line = block.get(insertionLine)
    expect(line.element.parentElement).toBe(block.element)
    expect(line.attributes("data-placement")).toBe("after")
    await body.trigger("dragleave", { relatedTarget: document.body })
    expect(w.find(insertionLine).exists()).toBe(false)
    dragEvent(body, "dragover", dataTransfer, 290)
    dragEvent(body, "drop", dataTransfer, 290)
    await flushPromises()
    expect(store.projects.filter((p) => !p.pinned && !p.node).at(-1).id).toBe(source.id)
    expect(projects.reorder).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it("cancels dragenter inside the rail for our drags without changing the insertion line or foreign drags", async () => {
    const w = await mountRail({ expand: true })
    const projectName = heading(w, source.id).get('[data-test="project-name"]')
    const sessionRow = row(w, source.id)
    const dataTransfer = transfer()
    await sessionRow.trigger("dragstart", { dataTransfer })
    dataTransfer.dropEffect = "none"
    expect(dragEvent(projectName, "dragenter", dataTransfer, 1).defaultPrevented).toBe(true)
    expect(dataTransfer.dropEffect).toBe("move")
    await w.vm.$nextTick()
    expect(w.find(insertionLine).exists()).toBe(false)

    dragEvent(heading(w, target.id), "dragover", dataTransfer, 1)
    await w.vm.$nextTick()
    expect(w.find(insertionLine).exists()).toBe(true)
    for (const el of [projectName, sessionRow]) {
      dataTransfer.dropEffect = "none"
      const enter = dragEvent(el, "dragenter", dataTransfer, 1)
      await w.vm.$nextTick()
      expect(enter.defaultPrevented).toBe(true)
      expect(dataTransfer.dropEffect).toBe("move")
      expect(w.find(insertionLine).exists()).toBe(true)
    }

    const foreign = transfer()
    foreign.types = ["Files", "text/plain"]
    foreign.dropEffect = "copy"
    for (const el of [projectName, sessionRow]) {
      expect(dragEvent(el, "dragenter", foreign, 1).defaultPrevented).toBe(false)
      expect(foreign.dropEffect).toBe("copy")
    }
    expect(w.find(insertionLine).exists()).toBe(true)

    window.dispatchEvent(new Event("dragend"))
    expect(dragEvent(projectName, "dragenter", dataTransfer, 1).defaultPrevented).toBe(false)
    w.unmount()
  })

  it("keeps our cursor steady on invalid rail targets and clears no-op drops without handling foreign drags", async () => {
    const w = await mountRail({ expand: true })
    const root = w.get('[data-test="rail-projects"]')
    const title = root.get("span.uppercase")
    const dataTransfer = transfer()
    for (const destination of [heading(w, source.id), row(w, source.id), root, title]) {
      await row(w, source.id).trigger("dragstart", { dataTransfer })
      dragEvent(heading(w, target.id), "dragover", dataTransfer, 1)
      await w.vm.$nextTick()
      expect(w.find(insertionLine).exists()).toBe(true)
      dataTransfer.dropEffect = "none"
      const over = dragEvent(destination, "dragover", dataTransfer, 1)
      await w.vm.$nextTick()
      expect(over.defaultPrevented).toBe(true)
      expect(dataTransfer.dropEffect).toBe("move")
      expect(w.find(insertionLine).exists()).toBe(false)
      expect(dragEvent(destination, "drop", dataTransfer, 1).defaultPrevented).toBe(true)
      await flushPromises()
      expect(sessions.moveToProject).not.toHaveBeenCalled()
      expect(projects.setSessionOrder).not.toHaveBeenCalled()
      expect(projects.reorder).not.toHaveBeenCalled()
      expect(dragEvent(heading(w, target.id), "dragover", dataTransfer, 1).defaultPrevented).toBe(
        false,
      )
      expect(w.find(insertionLine).exists()).toBe(false)
    }
    await row(w, source.id).trigger("dragstart", { dataTransfer })
    const foreign = transfer()
    foreign.types = ["Files", "text/plain"]
    foreign.dropEffect = "copy"
    for (const destination of [heading(w, source.id), row(w, source.id), root, title]) {
      expect(dragEvent(destination, "dragover", foreign, 1).defaultPrevented).toBe(false)
      expect(dragEvent(destination, "drop", foreign, 1).defaultPrevented).toBe(false)
      expect(foreign.dropEffect).toBe("copy")
    }
    expect(sessions.moveToProject).not.toHaveBeenCalled()
    expect(projects.setSessionOrder).not.toHaveBeenCalled()
    expect(projects.reorder).not.toHaveBeenCalled()
    w.unmount()
  })
  it("keeps identical drag targets stable without updating the hovered row, but updates changed edges and keys", async () => {
    const saved = [{ name: "first" }, { name: "second" }]
    sessions.list.mockImplementation(async ({ project }) => ({
      sessions: project === target.id ? saved : project === source.id ? [session] : [],
    }))
    const rowUpdated = vi.fn()
    const w = await mountRail({ expand: true, rowUpdated })
    const targetRow = w
      .findAllComponents(RailProjectRow)
      .find((r) => r.props("project").id === target.id)
    const dataTransfer = transfer()
    await row(w, source.id).trigger("dragstart", { dataTransfer })
    const hover = async (element, y) => {
      const event = dragEvent(element, "dragover", dataTransfer, y)
      await w.vm.$nextTick()
      expect(event.defaultPrevented).toBe(true)
      expect(dataTransfer.dropEffect).toBe("move")
    }
    const repeat = async (element, y) => {
      const identity = targetRow.props("dropTarget")
      rowUpdated.mockClear()
      for (let i = 0; i < 5; i++) {
        dataTransfer.dropEffect = "none"
        await hover(element, y)
        expect(targetRow.props("dropTarget")).toBe(identity)
      }
      expect(rowUpdated).not.toHaveBeenCalled()
    }
    await hover(heading(w, target.id), 1)
    expect(targetRow.props("dropTarget").zone).toBe("block")
    await repeat(heading(w, target.id), 1)
    const first = row(w, target.id, "first")
    first.element.parentElement.getBoundingClientRect = () => ({ top: 0, height: 40 })
    await hover(first, 1)
    expect(targetRow.props("dropTarget")).toMatchObject({ key: "first", placement: "before" })
    expect(rowUpdated).toHaveBeenCalledTimes(1)
    await repeat(first, 1)
    await hover(first, 39)
    expect(targetRow.props("dropTarget")).toMatchObject({ key: "first", placement: "after" })
    expect(first.element.parentElement.querySelector(insertionLine)?.dataset.placement).toBe(
      "after",
    )
    expect(rowUpdated).toHaveBeenCalledTimes(1)
    await repeat(first, 39)
    await hover(row(w, target.id, "second"), -1)
    expect(targetRow.props("dropTarget")).toMatchObject({ key: "second", placement: "before" })
    expect(first.element.parentElement.querySelector(insertionLine)).toBeNull()
    expect(
      row(w, target.id, "second").element.parentElement.querySelector(insertionLine)?.dataset
        .placement,
    ).toBe("before")
    expect(rowUpdated).toHaveBeenCalledTimes(1)
    await repeat(row(w, target.id, "second"), -1)
    dragEvent(row(w, source.id), "dragover", dataTransfer, 1)
    await w.vm.$nextTick()
    expect(targetRow.props("dropTarget")).toBeNull()
    rowUpdated.mockClear()
    dragEvent(row(w, source.id), "dragover", dataTransfer, 1)
    await w.vm.$nextTick()
    expect(targetRow.props("dropTarget")).toBeNull()
    expect(rowUpdated).not.toHaveBeenCalled()
    w.unmount()
  })
  it.each([
    {
      live: true,
      collapsed: true,
      targetLive: 1,
      targetSaved: 1,
      expected: "header",
      placement: "after",
    },
    {
      live: true,
      collapsed: false,
      targetLive: 0,
      targetSaved: 2,
      expected: "saved-0",
      placement: "before",
    },
    {
      live: true,
      collapsed: false,
      targetLive: 2,
      targetSaved: 1,
      expected: "live-0",
      placement: "before",
    },
    {
      live: false,
      collapsed: false,
      targetLive: 2,
      targetSaved: 2,
      expected: "saved-0",
      placement: "before",
    },
    {
      live: false,
      collapsed: false,
      targetLive: 2,
      targetSaved: 0,
      expected: "live-1",
      placement: "after",
    },
  ])(
    "anchors block line for $live live / $collapsed collapsed / $targetLive running / $targetSaved saved",
    async ({ live, collapsed, targetLive, targetSaved, expected, placement }) => {
      const running = Array.from({ length: targetLive }, (_, i) => ({ name: `live-${i}` }))
      const saved = Array.from({ length: targetSaved }, (_, i) => ({ name: `saved-${i}` }))
      const targetRows = [...running, ...saved]
      storedOrders[target.id] = targetRows.map((s) => s.name)
      openRows = [
        ...(live ? [open(source)] : []),
        ...running.map((s) => ({
          ...open(target),
          id: s.name,
          runtime_id: s.name,
          saved_name: s.name,
        })),
      ]
      await useConversationsStore().fetchAll()
      sessions.list.mockImplementation(async ({ project }) => ({
        sessions:
          project === target.id
            ? [...targetRows, ...(indexedAt === target.id ? [session] : [])]
            : indexedAt === source.id
              ? [session]
              : [],
      }))
      const w = await mountRail({ expand: true })
      if (collapsed) await heading(w, target.id).trigger("click")
      const dataTransfer = transfer()
      await row(w, source.id).trigger("dragstart", { dataTransfer })
      dragEvent(heading(w, target.id), "dragover", dataTransfer, 1)
      await w.vm.$nextTick()
      const block = w.get(`[data-test="project-${target.id}"]`)
      expect(block.classes()).not.toContain("ring-2")
      expect(block.findAll(insertionLine)).toHaveLength(1)
      const anchor =
        expected === "header"
          ? heading(w, target.id).element
          : row(w, target.id, expected).element.parentElement
      expect(anchor.querySelector(insertionLine)?.dataset.placement).toBe(placement)
      if (!collapsed) {
        const before = shown(w, target.id)
        const at = before.indexOf(expected) + Number(placement === "after")
        const result = [...before]
        result.splice(at, 0, session.name)
        sessions.moveToProject.mockImplementationOnce(async () => {
          indexedAt = target.id
          if (live)
            openRows = openRows.map((r) =>
              r.saved_name === session.name ? { ...r, project: target } : r,
            )
          return { project: target, pwd_change_pending: false }
        })
        dragEvent(heading(w, target.id), "drop", dataTransfer, 1)
        await flushPromises()
        expect(shown(w, target.id)).toEqual(result)
      }
      w.unmount()
    },
  )

  it("keeps the header line for an unloaded target after leaving the previous block", async () => {
    const w = await mountRail()
    await heading(w, source.id).trigger("click")
    await flushPromises()
    let finishTarget
    sessions.list.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishTarget = resolve
        }),
    )
    await heading(w, target.id).trigger("click")
    const dataTransfer = transfer()
    await row(w, source.id).trigger("dragstart", { dataTransfer })
    dragEvent(heading(w, target.id), "dragover", dataTransfer, 1)
    await w.vm.$nextTick()
    await heading(w, source.id).trigger("dragleave", {
      relatedTarget: heading(w, target.id).element,
    })
    const block = w.get(`[data-test="project-${target.id}"]`)
    expect(block.findAll(insertionLine)).toHaveLength(1)
    expect(heading(w, target.id).get(insertionLine).classes()).toContain("bottom-0")
    expect(block.classes()).not.toContain("ring-2")
    finishTarget({ sessions: [] })
    await flushPromises()
    expect(heading(w, target.id).get(insertionLine).classes()).toContain("bottom-0")
    w.unmount()
  })

  it("uses the header landing line for an empty project and the midpoint line for project headers", async () => {
    const w = await mountRail({ expand: true, attachTo: document.body })
    const block = w.get(`[data-test="project-${target.id}"]`)
    const list = block.get('[data-test="project-sessions"]')
    const listChild = list.get('[data-test="project-sessions-empty"]')
    const header = heading(w, target.id)
    const highlighted = "ring-2"
    const sessionDrag = transfer()
    const projectDrag = transfer()
    header.element.getBoundingClientRect = () => ({ top: 10, height: 20 })
    async function dragOver(element, dataTransfer, clientY = 0) {
      const event = dragEvent(element, "dragover", dataTransfer, clientY)
      await w.vm.$nextTick()
      return event.defaultPrevented
    }
    try {
      await row(w, source.id).trigger("dragstart", { dataTransfer: sessionDrag })
      expect(await dragOver(listChild, sessionDrag)).toBe(true)
      expect(sessionDrag.dropEffect).toBe("move")
      expect(block.classes()).not.toContain(highlighted)
      expect(header.get(insertionLine).classes()).toContain("bottom-0")
      expect(header.classes()).not.toContain(highlighted)
      await listChild.trigger("dragleave", { relatedTarget: header.element })
      expect(block.classes()).not.toContain(highlighted)
      expect(header.get(insertionLine).classes()).toContain("bottom-0")
      await listChild.trigger("dragleave", { relatedTarget: document.body })
      expect(block.find(insertionLine).exists()).toBe(false)
      await listChild.trigger("dragover", { dataTransfer: sessionDrag })
      sessions.moveToProject.mockResolvedValueOnce({ project: target })
      await listChild.trigger("drop", { dataTransfer: sessionDrag })
      await flushPromises()
      expect(sessions.moveToProject).toHaveBeenCalledWith(session.name, target.id)
      expect(block.classes()).not.toContain(highlighted)

      await heading(w, source.id).trigger("dragstart", { dataTransfer: projectDrag })
      expect(await dragOver(heading(w, pinned.id), projectDrag)).toBe(true)
      expect(projectDrag.dropEffect).toBe("move")
      expect(heading(w, pinned.id).find(insertionLine).exists()).toBe(false)
      projectDrag.dropEffect = "none"
      expect(await dragOver(list.get('[data-test="project-sessions-empty"]'), projectDrag)).toBe(
        true,
      )
      expect(projectDrag.dropEffect).toBe("move")
      expect(block.classes()).not.toContain(highlighted)
      expect(await dragOver(header, projectDrag, 11)).toBe(true)
      expect(projectDrag.dropEffect).toBe("move")
      expect(block.get(insertionLine).classes()).toContain("top-0")
      expect(block.get(insertionLine).element.parentElement).toBe(block.element)
      expect(await dragOver(header, projectDrag, 29)).toBe(true)
      expect(block.get(insertionLine).classes()).toContain("bottom-0")
      expect(block.get(insertionLine).element.parentElement).toBe(block.element)
      expect(header.classes()).not.toContain(highlighted)
      expect(block.classes()).not.toContain(highlighted)
      await heading(w, source.id).trigger("dragend", { dataTransfer: projectDrag })
      expect(header.find(insertionLine).exists()).toBe(false)
    } finally {
      w.unmount()
    }
  })

  it("shows the saved-group landing line over a running row and drops at that anchor", async () => {
    const live = { name: "running-target" }
    const saved = { name: "saved-target" }
    storedOrders[target.id] = [live.name, saved.name]
    openRows = [{ ...open(target), saved_name: live.name }]
    await useConversationsStore().fetchAll()
    sessions.list.mockImplementation(async ({ project }) => ({
      sessions: [
        ...(project === target.id ? [live, saved] : []),
        ...(project === indexedAt ? [session] : []),
      ],
    }))
    const w = await mountRail({ expand: true })
    const block = w.get(`[data-test="project-${target.id}"]`)
    const anchor = row(w, target.id, live.name)
    const drag = transfer()
    try {
      await row(w, source.id).trigger("dragstart", { dataTransfer: drag })
      expect(dragEvent(anchor, "dragover", drag, 1).defaultPrevented).toBe(true)
      await w.vm.$nextTick()
      expect(block.classes()).not.toContain("ring-2")
      expect(
        row(w, target.id, saved.name).element.parentElement.querySelector(insertionLine)?.dataset
          .placement,
      ).toBe("before")
      await anchor.trigger("dragleave", { relatedTarget: heading(w, target.id).element })
      expect(block.find(insertionLine).exists()).toBe(true)
      await anchor.trigger("dragleave", { relatedTarget: document.body })
      expect(block.find(insertionLine).exists()).toBe(false)

      sessions.moveToProject.mockImplementationOnce(async () => {
        indexedAt = target.id
        return { project: target, pwd_change_pending: false }
      })
      expect(dragEvent(anchor, "drop", drag, 1).defaultPrevented).toBe(true)
      await flushPromises()
      expect(sessions.moveToProject).toHaveBeenCalledExactlyOnceWith(session.name, target.id)
      const expected = [live.name, session.name, saved.name]
      expect(projects.setSessionOrder).toHaveBeenCalledExactlyOnceWith(target.id, expected)
      expect(shown(w, target.id)).toEqual(expected)
    } finally {
      w.unmount()
    }
  })

  it("inserts a session on a 200 header drop without showing a stale source row", async () => {
    const existing = { name: "already-there", title: "Existing" }
    storedOrders[target.id] = [existing.name]
    openRows = [open(source)]
    await useConversationsStore().fetchAll()
    sessions.list.mockImplementation(async ({ project }) => {
      if (project === source.id && indexedAt === target.id) throw new Error("source read failed")
      return {
        sessions:
          project === target.id
            ? [existing, ...(indexedAt === target.id ? [session] : [])]
            : [session],
      }
    })
    const w = await mountRail({ expand: true })
    const store = useProjectsStore()
    let finishStaleRead
    sessions.list.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishStaleRead = resolve
        }),
    )
    const staleRead = store.loadSessions(source.id, { force: true })
    await flushPromises()
    let finishOpen
    sessions.listOpen.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishOpen = resolve
        }),
    )
    let appearedDuringSave
    projects.setSessionOrder.mockImplementationOnce(async (id, order) => {
      finishStaleRead({ sessions: [session] })
      await staleRead
      appearedDuringSave = row(w, source.id).exists()
      storedOrders[id] = order
      return { order }
    })
    projects.list.mockClear()
    sessions.moveToProject.mockImplementationOnce(async () => {
      indexedAt = target.id
      return { pwd: target.path, project: target, pwd_change_pending: false }
    })
    expect(row(w, source.id).element.tagName).toBe("DIV")
    expect(row(w, source.id).attributes("draggable")).toBe("true")
    expect(await drop(row(w, source.id), heading(w, target.id))).toBe("move")
    await flushPromises()
    openRows = [open(target)]
    finishOpen(openRows)
    expect(appearedDuringSave).toBe(false)
    await flushPromises()
    expect(sessions.moveToProject).toHaveBeenCalledWith(session.name, target.id)
    expect(projects.list).toHaveBeenCalled()
    expect(sessions.listOpen).toHaveBeenCalled()
    expect(row(w, source.id).exists()).toBe(false)
    expect(shown(w, target.id)).toEqual([session.name, existing.name])
    expect(projects.setSessionOrder).toHaveBeenCalledExactlyOnceWith(target.id, [
      session.name,
      existing.name,
    ])
    expect(w.find('[data-test="project-move-pending"]').exists()).toBe(false)
    w.unmount()
  })

  it("reorders same-group rows and persists the exact slot after a pending move", async () => {
    const retained = { name: "retained", title: "Retained" }
    const sourceSaved = { name: "source-saved", title: "Source saved" }
    const left = { name: "left", title: "Left" }
    const right = { name: "right", title: "Right" }
    const archived = { name: "archived", title: "Archived" }
    const neighbor = (project, { name }) => ({
      ...open(project),
      id: `live-${name}`,
      runtime_id: name,
      saved_name: name,
    })
    storedOrders[source.id] = [session.name, retained.name, sourceSaved.name]
    storedOrders[target.id] = [left.name, right.name, archived.name]
    const unsaved = { ...neighbor(source, { name: "unsaved" }), saved_name: null }
    openRows = [
      open(source),
      neighbor(source, retained),
      neighbor(target, left),
      neighbor(target, right),
      unsaved,
    ]
    sessions.list.mockImplementation(async ({ project }) => ({
      sessions: [
        ...(project === source.id ? [retained, sourceSaved] : [left, right, archived]),
        ...(project === indexedAt ? [session] : []),
      ],
    }))
    const conversations = useConversationsStore()
    await conversations.fetchAll()
    const w = await mountRail({ expand: true })
    const retainedRow = row(w, source.id, retained.name)
    const leftRow = row(w, target.id, left.name)
    for (const anchor of [retainedRow, leftRow]) {
      anchor.element.parentElement.getBoundingClientRect = () => ({ top: 10, height: 20 })
    }
    const sameProject = transfer()
    await row(w, source.id).trigger("dragstart", { dataTransfer: sameProject })
    expect(dragEvent(heading(w, source.id), "dragover", sameProject, 11).defaultPrevented).toBe(
      true,
    )
    expect(
      dragEvent(row(w, source.id, sourceSaved.name), "dragover", sameProject, 11).defaultPrevented,
    ).toBe(true)
    expect(
      dragEvent(row(w, source.id, unsaved.id), "dragover", sameProject, -1).defaultPrevented,
    ).toBe(true)
    expect(
      dragEvent(row(w, source.id, unsaved.id), "dragover", sameProject, 1).defaultPrevented,
    ).toBe(true)
    await w.vm.$nextTick()
    expect(w.find(insertionLine).exists()).toBe(false)
    expect(dragEvent(retainedRow, "dragover", sameProject, 11).defaultPrevented).toBe(true)
    await w.vm.$nextTick()
    expect(w.get(insertionLine).attributes("data-placement")).toBe("before")
    expect(dragEvent(retainedRow, "dragover", sameProject, 29).defaultPrevented).toBe(true)
    await w.vm.$nextTick()
    expect(w.get(insertionLine).attributes("data-placement")).toBe("after")
    expect(w.get(insertionLine).classes()).toEqual(
      expect.arrayContaining(["h-[3px]", "bg-iolite-mark"]),
    )
    let rejectOrder
    projects.setSessionOrder.mockImplementationOnce(
      () =>
        new Promise((_resolve, reject) => {
          rejectOrder = reject
        }),
    )
    dragEvent(retainedRow, "drop", sameProject, 29)
    await w.vm.$nextTick()
    expect(shown(w, source.id)).toEqual([unsaved.id, retained.name, session.name, sourceSaved.name])
    expect(projects.setSessionOrder).toHaveBeenLastCalledWith(source.id, [
      retained.name,
      session.name,
      sourceSaved.name,
    ])
    expect(sessions.moveToProject).not.toHaveBeenCalled()
    rejectOrder(new Error("write failed"))
    await flushPromises()
    expect(shown(w, source.id)).toEqual([unsaved.id, session.name, retained.name, sourceSaved.name])
    expect(toast.error).toHaveBeenCalledWith("projectDrag.reorderFailed")
    await drop(retainedRow, row(w, source.id), -1)
    await flushPromises()
    expect(storedOrders[source.id]).toEqual([retained.name, session.name, sourceSaved.name])

    let acceptMove
    sessions.moveToProject.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          acceptMove = resolve
        }),
    )
    await drop(row(w, source.id), leftRow, 29)
    expect(sessions.moveToProject).toHaveBeenCalledExactlyOnceWith(session.name, target.id)
    expect(projects.setSessionOrder).toHaveBeenCalledTimes(2)
    await heading(w, target.id).trigger("click")
    useProjectsStore().invalidateSessions(target.id)
    const destinationRows = [
      neighbor(source, retained),
      neighbor(target, left),
      neighbor(target, right),
    ]
    indexedAt = target.id
    projects.list.mockResolvedValue({
      projects: [
        pinned,
        { ...source, session_count: 2, running_count: 1 },
        { ...target, session_count: 4, running_count: 3 },
        remote,
      ],
    })
    openRows = [open(target, true), ...destinationRows]
    acceptMove({ project: target, pwd_change_pending: true })
    await flushPromises()
    const expected = [left.name, session.name, right.name, archived.name]
    expect(projects.setSessionOrder).toHaveBeenLastCalledWith(target.id, expected)
    await heading(w, target.id).trigger("click")
    await flushPromises()
    expect(shown(w, target.id)).toEqual(expected)
    expect(
      w.get(`[data-test="project-${target.id}"] [data-test="project-move-pending"]`).text(),
    ).toBe("projectDrag.pendingBadge")
    expect(row(w, source.id).exists()).toBe(false)
    expect(useProjectsStore().byId(source.id).session_count).toBe(2)
    expect(useProjectsStore().byId(target.id).session_count).toBe(4)
    expect(useProjectsStore().byId(target.id).running_count).toBe(3)
    indexedAt = target.id
    openRows = [open(target), ...destinationRows]
    await conversations.fetchAll({ force: true })
    await flushPromises()
    expect(shown(w, target.id)).toEqual(expected)
    w.unmount()
  })

  it.each([false, true])(
    "persists a 202 header drop for a collapsed destination with order failure=%s",
    async (orderFails) => {
      const store = useProjectsStore()
      const conversations = useConversationsStore()
      openRows = [open(source)]
      await conversations.fetchAll()
      const w = await mountRail()
      await heading(w, source.id).trigger("click")
      await flushPromises()
      let finishOpen
      sessions.listOpen.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishOpen = resolve
          }),
      )
      let finishOrderRead
      projects.getSessionOrder.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishOrderRead = resolve
          }),
      )
      let acceptMove
      sessions.moveToProject.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            acceptMove = resolve
          }),
      )
      await drop(row(w, source.id), heading(w, target.id))
      await flushPromises()
      sessions.list.mockClear()
      await heading(w, target.id).trigger("click")
      await flushPromises()
      expect(sessions.list).not.toHaveBeenCalled()
      await heading(w, target.id).trigger("click")
      indexedAt = target.id
      acceptMove({ pwd: target.path, project: target, pwd_change_pending: true })
      await flushPromises()
      expect(sessions.moveToProject).toHaveBeenCalledExactlyOnceWith(session.name, target.id)
      expect(conversations.isPwdChangePending("runtime")).toBe(true)
      expect(conversations.isPwdChangePending("runtime", "other-host")).toBe(false)
      expect(row(w, source.id).exists()).toBe(false)
      expect(projects.setSessionOrder).not.toHaveBeenCalled()
      expect(store.sessions[target.id].pending).toBeTruthy()

      const refresh = store.load.bind(store)
      let finishRefresh
      vi.spyOn(store, "load").mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishRefresh = () => resolve(refresh({ force: true }))
          }),
      )
      if (orderFails) projects.setSessionOrder.mockRejectedValueOnce(new Error("order failed"))
      finishOrderRead({ order: ["retained"] })
      await flushPromises()
      expect(projects.setSessionOrder).toHaveBeenCalledExactlyOnceWith(target.id, [
        session.name,
        "retained",
      ])
      if (orderFails) expect(store.sessions[target.id].session_order).toEqual(["retained"])
      finishRefresh()
      indexedAt = target.id
      openRows = [open(target)]
      finishOpen(openRows)
      await flushPromises()
      expect(store.sessions[target.id]).toBeUndefined()
      expect(conversations.isPwdChangePending("runtime")).toBe(false)
      if (orderFails) expect(toast.error).toHaveBeenCalledWith("projectDrag.reorderFailed")
      else expect(toast.error).not.toHaveBeenCalled()
      await heading(w, target.id).trigger("click")
      await flushPromises()
      expect(shown(w, target.id)).toEqual([session.name])
      expect(w.find('[data-test="project-move-pending"]').exists()).toBe(false)
      w.unmount()
    },
  )

  it.each([
    [false, "move"],
    [true, "move"],
    [false, "order"],
    [true, "order"],
  ])(
    "places a cross-project row immediately and handles live=%s %s failure",
    async (live, failure) => {
      const left = { name: "left", title: "Left" }
      const right = { name: "right", title: "Right" }
      const from = {
        ...session,
        project: { id: source.id, name: source.name },
        pwd: source.path,
        node_id: null,
      }
      storedOrders[target.id] = [left.name, right.name]
      sessions.list.mockImplementation(async ({ project }) => ({
        sessions: [
          ...(project === target.id ? [left, right] : []),
          ...(project === indexedAt ? [from] : []),
        ],
      }))
      if (live)
        openRows = [
          open(source),
          { ...open(target), id: "left-live", runtime_id: "left", saved_name: left.name },
          { ...open(target), id: "right-live", runtime_id: "right", saved_name: right.name },
        ]
      const conversations = useConversationsStore()
      await conversations.fetchAll()
      const w = await mountRail({ expand: true })
      const store = useProjectsStore()
      const entries = Object.fromEntries(
        [source.id, target.id].map((id) => [
          id,
          { ...store.sessions[id], request: null, pending: null },
        ]),
      )
      const counts = store.projects.map((p) => ({ ...p }))
      const before = conversations.rows.map((r) => ({ ...r }))
      let acceptMove
      let rejectMove
      let rejectOrder
      sessions.moveToProject.mockImplementationOnce(
        () =>
          new Promise((resolve, reject) => {
            acceptMove = resolve
            rejectMove = reject
          }),
      )
      projects.setSessionOrder.mockImplementationOnce(
        () =>
          new Promise((_resolve, reject) => {
            rejectOrder = reject
          }),
      )
      let finishStaleRows
      sessions.list.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishStaleRows = resolve
          }),
      )
      const staleRows = store.loadSessions(source.id, { force: true })
      await flushPromises()
      const drag = transfer()
      try {
        await row(w, source.id).trigger("dragstart", { dataTransfer: drag })
        const anchor = row(w, target.id, right.name)
        anchor.element.parentElement.getBoundingClientRect = () => ({ top: 10, height: 20 })
        dragEvent(anchor, "drop", drag, 11)
        expect(store.sessions[source.id].rows).toEqual([])
        expect(store.sessions[target.id].session_order).toEqual([
          left.name,
          session.name,
          right.name,
        ])
        expect(store.sessions[target.id].rows.find((r) => r.name === session.name)).toMatchObject({
          project: { id: target.id, name: target.name },
          pwd: target.path,
        })
        expect(store.byId(source.id).session_count).toBe(source.session_count - 1)
        expect(store.byId(target.id).session_count).toBe(target.session_count + 1)
        await w.vm.$nextTick()
        expect(row(w, source.id).exists()).toBe(false)
        expect(shown(w, target.id)).toEqual([left.name, session.name, right.name])
        expect(w.find('[data-test="project-move-pending"]').exists()).toBe(false)
        if (live) {
          expect(conversations.rows.find((r) => r.id === "conversation")).toMatchObject({
            project: { id: target.id, name: target.name },
            pwd: target.path,
            pwd_change_pending: false,
          })
          expect(store.byId(source.id).running_count).toBe(0)
          expect(store.byId(target.id).running_count).toBe(1)
        }
        expect(projects.setSessionOrder).not.toHaveBeenCalled()
        await Promise.all([
          store.load({ force: true }),
          store.loadSessions(source.id, { force: true }),
          store.loadSessions(target.id, { force: true }),
          conversations.fetchAll({ force: true }),
        ])
        await flushPromises()
        expect(shown(w, target.id)).toEqual([left.name, session.name, right.name])
        if (failure === "move") {
          rejectMove({ response: { status: 409, data: { code: "sandbox_pinned" } } })
        } else {
          indexedAt = target.id
          openRows = openRows.map((row) =>
            row.id === "conversation"
              ? { ...row, project: target, pwd: target.path, pwd_change_pending: true }
              : row,
          )
          projects.list.mockResolvedValue({
            projects: counts.map((p) => ({
              ...p,
              session_count:
                p.session_count + (p.id === source.id ? -1 : p.id === target.id ? 1 : 0),
              ...(live && (p.id === source.id || p.id === target.id)
                ? { running_count: p.id === target.id ? 1 : 0 }
                : {}),
            })),
          })
          acceptMove({ project: target, pwd: target.path, pwd_change_pending: live })
          await flushPromises()
          expect(projects.setSessionOrder).toHaveBeenCalledExactlyOnceWith(target.id, [
            left.name,
            session.name,
            right.name,
          ])
          expect(w.find('[data-test="project-move-pending"]').exists()).toBe(live)
          await Promise.all([
            store.load({ force: true }),
            store.loadSessions(source.id, { force: true }),
            store.loadSessions(target.id, { force: true }),
            conversations.fetchAll({ force: true }),
          ])
          expect(store.sessions[source.id].rows).toEqual([])
          expect(shown(w, target.id)).toEqual([left.name, session.name, right.name])
          rejectOrder(new Error("order write failed"))
        }
        await flushPromises()
        finishStaleRows({ sessions: [{ name: "outdated.kohakutr" }] })
        await staleRows
        await flushPromises()
        if (failure === "move") {
          expect(store.sessions[source.id]).toMatchObject(entries[source.id])
          expect(store.sessions[target.id]).toMatchObject(entries[target.id])
          expect(store.projects).toEqual(counts)
          expect(conversations.rows).toEqual(before)
          expect(row(w, source.id).exists()).toBe(true)
          expect(shown(w, target.id)).toEqual([left.name, right.name])
        } else {
          expect(store.sessions[source.id].rows).toEqual([])
          expect(store.sessions[target.id].rows.map((row) => row.name)).toContain(session.name)
          expect(store.sessions[target.id].session_order).toEqual(storedOrders[target.id])
          expect(row(w, source.id).exists()).toBe(false)
          expect(shown(w, target.id)).toEqual([session.name, left.name, right.name])
          expect(store.byId(source.id).session_count).toBe(source.session_count - 1)
          expect(store.byId(target.id).session_count).toBe(target.session_count + 1)
          if (live)
            expect(conversations.rows.find((row) => row.id === "conversation")).toMatchObject({
              project: target,
              pwd: target.path,
              pwd_change_pending: true,
            })
        }
        expect(toast.error).toHaveBeenCalledExactlyOnceWith(
          failure === "move" ? "projectDrag.sandbox_pinned" : "projectDrag.reorderFailed",
        )
      } finally {
        w.unmount()
      }
    },
  )

  it("reports an immediate switch failure once through the open snapshot", async () => {
    const conversations = useConversationsStore()
    openRows = [open(source)]
    await conversations.fetchAll()
    const w = await mountRail({ expand: true })
    const error = { code: "sandbox_pinned" }
    sessions.moveToProject.mockImplementationOnce(async () => {
      openRows = [{ ...open(source), pwd_change_error: error }]
      return { pwd_change_error: error }
    })
    await drop(row(w, source.id), heading(w, target.id))
    await flushPromises()
    await conversations.fetchAll({ force: true })
    expect(toast.error).not.toHaveBeenCalled()
    expect(toast.warning).toHaveBeenCalledExactlyOnceWith("projectDrag.sandbox_pinned")
    expect(row(w, source.id).exists()).toBe(true)
    expect(row(w, target.id).exists()).toBe(false)
    w.unmount()
  })

  it.each([
    ["sandbox_pinned", "projectDrag.sandbox_pinned"],
    ["mixed_workspace_unsupported", "projectDrag.mixed_workspace_unsupported"],
    ["future_code", "projectDrag.moveFailed"],
  ])("keeps the session in place and localizes %s", async (code, key) => {
    const w = await mountRail({ expand: true })
    sessions.moveToProject.mockRejectedValueOnce({ response: { status: 409, data: { code } } })
    expect(await drop(row(w, source.id), heading(w, remote.id))).toBe("move")
    expect(sessions.moveToProject).not.toHaveBeenCalled()
    await drop(row(w, source.id), heading(w, target.id))
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith(key)
    if (code === "mixed_workspace_unsupported") {
      expect(projectMoveMessage((key) => projectDragStrings.en[key], code)).toBe(
        "This session's creatures work in different folders, so it can't be moved to another project",
      )
      expect(projectMoveMessage((key) => projectDragStrings["zh-CN"][key], code)).toBe(
        "会话中的生物在不同文件夹工作，不能整体移动到其他项目",
      )
    }
    expect(projects.setSessionOrder).not.toHaveBeenCalled()
    expect(row(w, source.id).exists()).toBe(true)
    expect(row(w, target.id).exists()).toBe(false)
    w.unmount()
  })

  it("locks the composer while pending and preserves the draft on a 409 race", async () => {
    const chat = useChatStore("project-move-test")
    chat._instanceId = "runtime"
    chat._instanceGraphId = "graph"
    chat._instanceType = "terrarium"
    chat._instanceRuntimeScope = null
    chat.activeTab = "worker"
    const conversations = useConversationsStore()
    chat.prepareSlashSend = vi.fn().mockResolvedValue(null)
    let composer
    const terrariumRow = { ...open(target, true), type: "terrarium" }
    openRows = [terrariumRow]
    await conversations.fetchAll()
    const w = mount(
      defineComponent({
        setup() {
          const tabKey = ref(chat.activeTab)
          const movePending = computed(() => chat.isWorkspaceMovePending(chat._instanceId))
          composer = useComposerSend({
            chat,
            tabKey,
            instance: ref({ id: "runtime" }),
            movePending,
          })
          return () =>
            h(ChatComposerBar, {
              composer,
              chat,
              tabKey: tabKey.value,
              movePending: movePending.value,
            })
        },
      }),
      {
        global: {
          stubs: { ComposerModelPicker: true, PhoneModelChip: true, ComposerContextMeter: true },
        },
      },
    )
    expect(w.get("textarea").element.disabled).toBe(true)
    expect(w.get('[role="status"]').text()).toBe("projectDrag.pendingHint")
    expect(chat.isWorkspaceMovePending(chat._instanceGraphId)).toBe(false)
    composer.inputText.value = "/btw hello"
    await composer.send()
    expect(terrarium.executeCreatureCommand).not.toHaveBeenCalled()

    openRows = [open(target)]
    await conversations.fetchAll()
    expect(w.get("textarea").element.disabled).toBe(false)
    let reject
    terrarium.executeCreatureCommand.mockImplementationOnce(
      () =>
        new Promise((_done, fail) => {
          reject = fail
        }),
    )
    const sending = composer.send()
    await flushPromises()
    expect(terrarium.executeCreatureCommand).toHaveBeenCalled()
    expect(composer.inputText.value).toBe("")
    openRows = [terrariumRow]
    reject({ response: { status: 409, data: { code: "pwd_change_pending" } } })
    await sending
    await flushPromises()
    expect(toast.warning).toHaveBeenCalledExactlyOnceWith("projectDrag.pendingHint")
    expect(toast.error).not.toHaveBeenCalled()
    expect(composer.inputText.value).toBe("/btw hello")
    expect(w.get("textarea").element.disabled).toBe(true)

    openRows = [{ ...terrariumRow, pwd_change_pending: false }]
    await conversations.fetchAll()
    terrarium.executeCreatureCommand.mockImplementationOnce(
      () =>
        new Promise((_done, fail) => {
          reject = fail
        }),
    )
    const retry = composer.send()
    await flushPromises()
    const extension = w.getComponent({ name: "ActionButtons" }).props("context")()
    extension.insertText("replacement")
    extension.setDraft("")
    reject({ response: { status: 409, data: { code: "pwd_change_pending" } } })
    await retry
    // What did not go out comes back, whatever became of the draft meanwhile.
    expect(composer.inputText.value).toBe("/btw hello")
    w.unmount()
  })

  it("uses the same hint for a WebSocket rejection and clears optimistic processing", async () => {
    const chat = useChatStore("project-move-ws")
    chat.tabs = ["root"]
    chat.processingByTab.root = true
    chat.messagesByTab.root = [{ id: "optimistic", role: "user" }]
    chat._onMessage({ type: "error", source: "root", status: 409, code: "pwd_change_pending" })
    await flushPromises()
    expect(toast.warning).toHaveBeenCalledExactlyOnceWith("projectDrag.pendingHint")
    expect(chat.processingByTab.root).toBe(false)
    expect(chat.messagesByTab.root.map(({ id }) => id)).toEqual(["optimistic"])
  })

  it("warns only for live sessions, once per code, with detail only for unknown codes", async () => {
    const conversations = useConversationsStore()
    const failed = {
      ...open(source),
      pwd_change_error: { code: "pwd_change_failed", detail: "Restart failed" },
    }
    openRows = [{ ...failed, is_live: false }]
    await conversations.fetchAll()
    await conversations.fetchAll()
    expect(toast.warning).not.toHaveBeenCalled()
    openRows = [failed]
    await conversations.fetchAll()
    openRows = []
    await conversations.fetchAll()
    openRows = [
      { ...failed, pwd_change_error: { ...failed.pwd_change_error, detail: "Still failed" } },
    ]
    await conversations.fetchAll()
    expect(toast.warning).toHaveBeenCalledExactlyOnceWith("projectDrag.moveFailed")
    openRows = [{ ...failed, pwd_change_error: { code: "future_code", detail: "New error" } }]
    await conversations.fetchAll()
    expect(toast.warning).toHaveBeenCalledTimes(2)
    expect(toast.warning).toHaveBeenLastCalledWith("New error")
    openRows = [{ ...failed, runtime_id: "resumed-runtime" }]
    await conversations.fetchAll()
    expect(toast.warning).toHaveBeenCalledTimes(3)
    expect(toast.warning).toHaveBeenLastCalledWith("projectDrag.moveFailed")
  })

  it("requests a fresh open snapshot when a previously queued refresh is already running", async () => {
    const conversations = useConversationsStore()
    let respond
    let respondQueued
    sessions.listOpen
      .mockImplementationOnce(
        () =>
          new Promise((done) => {
            respond = done
          }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((done) => {
            respondQueued = done
          }),
      )
    void conversations.fetchAll()
    void conversations.fetchAll({ force: true })
    respond([open(source)])
    await flushPromises()
    const afterMove = conversations.fetchAll({ force: true })
    openRows = [open(target, true)]
    respondQueued([open(source)])
    await afterMove
    expect(conversations.isPwdChangePending("runtime")).toBe(true)
  })

  it("runs a project refresh deferred by an in-flight reorder", async () => {
    const w = await mountRail()
    let resolve
    projects.reorder.mockImplementationOnce(
      () =>
        new Promise((done) => {
          resolve = done
        }),
    )
    await drop(heading(w, source.id), heading(w, target.id))
    const serverOrder = [pinned, target, source, { ...remote, session_count: 2 }]
    projects.list.mockResolvedValueOnce({ projects: serverOrder })
    const refresh = useProjectsStore().load({ force: true })
    resolve({ projects: [pinned, target, source, remote] })
    await refresh
    await flushPromises()
    expect(useProjectsStore().byId(remote.id).session_count).toBe(2)
    w.unmount()
  })

  it("ignores unrelated drops after a stale drag and resets on window dragend or drop", async () => {
    const w = await mountRail({ expand: true, attachTo: document.body })
    const destination = heading(w, target.id)
    const stale = transfer()
    await row(w, source.id).trigger("dragstart", { dataTransfer: stale })
    for (const type of ["Files", "text/plain", "application/x-kt-tab"]) {
      const external = { types: [type] }
      await destination.trigger("dragover", { dataTransfer: external })
      expect(external.dropEffect).toBeUndefined()
      await destination.trigger("drop", { dataTransfer: external })
    }
    await destination.trigger("drop", { dataTransfer: stale })
    expect(sessions.moveToProject).not.toHaveBeenCalled()
    for (const type of ["dragend", "drop"]) {
      const dataTransfer = transfer()
      await heading(w, source.id).trigger("dragstart", { dataTransfer })
      window.dispatchEvent(new Event(type))
      await destination.trigger("drop", { dataTransfer })
    }
    expect(projects.reorder).not.toHaveBeenCalled()
    w.unmount()
  })

  it("lets add, edit and forget proceed after a reorder settles", async () => {
    const w = await mountRail()
    let resolve
    projects.reorder.mockImplementationOnce(
      () =>
        new Promise((done) => {
          resolve = done
        }),
    )
    const added = project("added")
    projects.add.mockResolvedValueOnce(added)
    projects.update.mockResolvedValueOnce({ ...target, name: "Renamed" })
    await drop(heading(w, source.id), heading(w, target.id))
    const store = useProjectsStore()
    const adding = store.add(added.path)
    const editing = store.rename(target.id, "Renamed")
    const forgetting = store.forget(remote.id)
    expect(projects.add).not.toHaveBeenCalled()
    expect(projects.update).not.toHaveBeenCalled()
    expect(projects.forget).not.toHaveBeenCalled()
    resolve({ projects: [pinned, target, source, remote] })
    expect(await Promise.all([adding, editing, forgetting])).toEqual([added, true, true])
    expect(projects.add).toHaveBeenCalledWith({ path: added.path, node: null, name: null })
    expect(projects.update).toHaveBeenCalledWith(target.id, { name: "Renamed" })
    expect(projects.forget).toHaveBeenCalledWith(remote.id)
    w.unmount()
  })

  it("reorders one node and pin group optimistically, then uses the server order", async () => {
    const w = await mountRail()
    let resolve
    projects.reorder.mockImplementationOnce(
      () =>
        new Promise((done) => {
          resolve = done
        }),
    )
    await drop(heading(w, target.id), heading(w, source.id), -1)
    expect(names(w)).toEqual([pinned.id, target.id, source.id, remote.id])
    expect(projects.reorder).toHaveBeenCalledExactlyOnceWith({
      node: null,
      pinned: false,
      includeHidden: false,
      order: [target, source].map(({ id, path, node }) => ({ id, path, node })),
    })
    resolve({ projects: [pinned, remote, target, source] })
    await flushPromises()
    expect(names(w)).toEqual([pinned.id, remote.id, target.id, source.id])
    w.unmount()
  })

  it("ignores cross-group and cross-node drops and reverts a rejected reorder", async () => {
    const w = await mountRail()
    expect(await drop(heading(w, pinned.id), heading(w, target.id))).toBe("move")
    expect(await drop(heading(w, source.id), heading(w, remote.id))).toBe("move")
    expect(projects.reorder).not.toHaveBeenCalled()
    let reject
    projects.reorder.mockImplementationOnce(
      () =>
        new Promise((_done, fail) => {
          reject = fail
        }),
    )
    await drop(heading(w, source.id), heading(w, target.id))
    expect(names(w)).toEqual([pinned.id, target.id, source.id, remote.id])
    reject(new Error("save failed"))
    await flushPromises()
    expect(names(w)).toEqual([pinned.id, source.id, target.id, remote.id])
    expect(toast.error).toHaveBeenCalledExactlyOnceWith("projectDrag.reorderFailed")
    w.unmount()
  })
})
