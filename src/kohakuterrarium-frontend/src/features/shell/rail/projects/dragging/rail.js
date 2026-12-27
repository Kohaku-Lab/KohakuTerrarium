import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"

import RailProjects from "@/features/shell/rail/projects/RailProjects.vue"
import { useConversationsStore } from "@/state/sessions/conversations"
import { resetServer } from "./server"

const LINE = "[data-test=project-insertion-line]"
const SESSION = "[data-test^=project-session-]:not([data-test=project-session-running])"

function fire(element, type, dataTransfer, clientY = 1, more = {}) {
  const event = new MouseEvent(type, { bubbles: true, cancelable: true, clientY, ...more })
  Object.assign(event, { dataTransfer })
  element.dispatchEvent(event)
  return event
}

/** What a drag of the browser carries; `types` for one that began elsewhere. */
export const carried = (...types) => ({
  types,
  setData: (type) => types.push(type),
  dropEffect: "none",
})

/**
 * The Projects of the side bar with these sessions (see `resetServer`), the open ones
 * named by `expand`. A place is `source` for the row of a project and `source/talk` for one
 * of its sessions; `edge` is "before" or "after" the middle of what is pointed at.
 */
export async function openRail({ sessions, expand = ["source", "target"], mixins = [] } = {}) {
  localStorage.clear()
  setActivePinia(createPinia())
  resetServer(sessions)
  await useConversationsStore().fetchAll()
  const wrapper = mount(RailProjects, {
    attachTo: document.body,
    global: { stubs: { teleport: true, NewSession: true, DirectoryPicker: true }, mixins },
  })
  await flushPromises()

  const block = (id) => wrapper.find(`[data-test="project-${id}"]`).element
  const place = (at) => {
    if (at === "tail") return wrapper.find("[data-test=projects-tail-dropzone]").element
    if (at === "title") return wrapper.find("[data-test=projects-title]").element
    const [id, name] = at.split("/")
    if (name === "none") return block(id).querySelector("[data-test=project-sessions-empty]")
    const row = name ? `[data-test="project-session-${name}"]` : "[data-test=project-row]"
    return block(id).querySelector(row)
  }
  const rail = {
    wrapper,
    place,
    /** The projects, or the sessions shown in one, from top to bottom. */
    projects: () => wrapper.findAll("[data-test=project-name]").map((one) => one.text()),
    sessions: (id) =>
      [...block(id).querySelectorAll(SESSION)].map((one) =>
        one.dataset.test.slice("project-session-".length),
      ),
    /** The lines that tell where a drop goes: `after source`, `before target/one`. */
    line: () =>
      wrapper.findAll(LINE).map(({ element }) => {
        const [id] = [element.closest("[data-project-drop-block]").dataset.test.slice(8)]
        const row = element.parentElement.querySelector(`:scope > ${SESSION}`)
        const whole = element.parentElement === block(id) ? "all of " : ""
        const name = row ? `/${row.dataset.test.slice("project-session-".length)}` : ""
        return `${element.dataset.placement} ${whole}${id}${name}`
      }),
    toggle: async (id) => {
      place(id).click()
      await flushPromises()
    },
    lift: async (at) => {
      const drag = carried()
      fire(place(at), "dragstart", drag)
      await wrapper.vm.$nextTick()
      return drag
    },
    fire: async (type, at, drag, edge = "after", more = {}) => {
      const event = fire(place(at), type, drag, edge === "after" ? 1 : -1, more)
      await wrapper.vm.$nextTick()
      return event
    },
    drag: async (from, onto, edge) => {
      const drag = await rail.lift(from)
      await rail.fire("dragover", onto, drag, edge)
      const line = rail.line()
      await rail.fire("drop", onto, drag, edge)
      return line
    },
    leave: () => wrapper.unmount(),
  }
  for (const id of expand) await rail.toggle(id)
  return rail
}
