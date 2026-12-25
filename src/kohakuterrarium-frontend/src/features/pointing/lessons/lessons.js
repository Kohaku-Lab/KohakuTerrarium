/**
 * The short lessons on the pages, and what this user has seen of them.
 *
 * `lessons.json` of the server says which there are; `pointing` shows their steps. One opens
 * by itself (`useLesson`) once, for a user who was new when KT first asked, or asks them first
 * (`asks`, `LessonQuestion`); everybody has them at the `LessonEntry` of a page and in Settings.
 */

import { reactive } from "vue"
import { ElMessage } from "element-plus"

import LESSONS from "../../../../../kohakuterrarium/studio/lessons/lessons.json"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { elementOf, isDialogOpen, isWriting, point, step } from "@/features/pointing/pointing"
import { controlOf } from "@/features/pointing/controls"
import { wanted } from "@/features/places/wanted"
import { connectModel, followed, loadSetup, setup } from "@/state/setup/state"
import { openPlace } from "@/features/places/places"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import api from "@/platform/api/api"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useShellKind } from "@/platform/device/useShellKind"
import { accountKey } from "@/platform/hosts/accountKey"
import { useAuthStore } from "@/platform/hosts/auth"

export { LESSONS }

/** `isNew`: lessons may open by themselves. `way`: `creature` or `gem`, empty while not chosen. */
export const kept = reactive({ of: "", isNew: false, way: "", seen: [], loaded: false })

let asking = null

/** Ask the server what this user has seen; once for every account. */
export function loadKept() {
  const of = accountKey("lessons")
  if (kept.of === of) return asking || Promise.resolve()
  Object.assign(kept, { of, isNew: false, way: "", seen: [], loaded: false })
  const mine = api
    .get("/lessons")
    .then(({ data }) => {
      if (kept.of === of) Object.assign(kept, { isNew: data.new, way: data.way, seen: data.seen })
    })
    // Without an answer nothing opens by itself.
    .catch(() => {})
    .finally(() => {
      if (kept.of === of) kept.loaded = true
      if (asking === mine) asking = null
    })
  return (asking = mine)
}

/** Remember what the user wants first; empty asks again. */
export async function chooseWay(way) {
  await api.post("/lessons/way", { way })
  kept.way = way
}

const onPhone = () => useShellKind().kind.value === "touch"

function stepsOf(id) {
  const { steps, phone } = LESSONS[id]
  return (onPhone() && phone) || steps
}

/** Whether this user has lesson `id` on this device. */
export function hasLesson(id) {
  const { phone, needs } = LESSONS[id]
  if (phone === false && onPhone()) return false
  if (needs === "app") return onThisPhone()
  return needs !== "host" || useAuthStore().mayChangeHost
}

/** How many creatures `session` has; one that was not opened here has only their number. */
const creaturesIn = (session) => session?.creatures?.length || session?.creature_count || 0

/** The session on the shown tab. */
function shownSession() {
  const { activeTab } = useTabsStore()
  if (activeTab?.kind !== "attach") return null
  return useInstancesStore().list.find((one) => one.id === activeTab.target) || null
}

/** A session with `n` creatures or more: the shown one, else the first that has them. */
function sessionWith(n) {
  const fits = (one) => creaturesIn(one) >= n
  const shown = shownSession()
  return fits(shown) ? shown : useInstancesStore().list.find(fits)
}

const SIZES = { session: 1, two: 2 }

/** What has to be there before lesson `id`, such as "model"; empty when all is. */
async function missing(id) {
  if (!hasLesson(id)) return "place"
  const { needs } = LESSONS[id]
  if (needs === "model") {
    if (!setup.view) await loadSetup()
    return hasModel() ? "" : needs
  }
  if (SIZES[needs]) {
    await useInstancesStore().fetchAll()
    return sessionWith(SIZES[needs]) ? "" : needs
  }
  if (needs === "pearl" && !isInView(id)) {
    const { total } = await pearlsAPI.everywhere({ limit: 1 })
    return total ? "" : needs
  }
  return ""
}

const hasModel = () =>
  setup.view?.audience === "owner" ? setup.view.connected : !setup.view?.needed

/** Begin lesson `id`; what is missing for it, empty when it is shown. `guide` is that of a manager. */
export async function showLesson(id, guide = "") {
  const lacking = await missing(id)
  if (lacking) return lacking
  const { needs, place } = LESSONS[id]
  if (SIZES[needs] && (place === "session" || onPhone()) && !isInView(id)) {
    openPlace(["session", sessionWith(SIZES[needs]).id])
  }
  point(stepsOf(id), guide, id)
  void begun(id).catch(() => {})
  return ""
}

/** The user asks for lesson `id`: begin it, or say what it needs first. */
export async function askLesson(id, t) {
  let lacking
  try {
    lacking = await showLesson(id)
  } catch (err) {
    return ElMessage.error(err.response?.data?.detail || err.message)
  }
  if (lacking === "model") {
    const from = useTabsStore().activeTab
    return connectModel({ from: from && { ...from }, then: () => askLesson(id, t) })
  }
  if (lacking) ElMessage.info(t(`lesson.needs.${lacking}`))
}

async function begun(id, byItself = false) {
  if (!kept.seen.includes(id)) kept.seen.push(id)
  return (await api.post(`/lessons/${id}`, { by_itself: byItself })).data.begins
}

/** Whether lesson `id` may still open by itself for this user. */
export const isPending = (id) =>
  hasLesson(id) && !(kept.loaded && (!kept.isNew || kept.seen.includes(id)))

const placeOf = ({ control, place }) => place || controlOf(control).place

/** Whether a control of the page that lesson `id` begins on is to be seen. */
function isInView(id) {
  const steps = stepsOf(id)
  const [first] = steps
  const here = steps.filter((one) => placeOf(one) === placeOf(first))
  const { behind } = controlOf(first.control)
  return Boolean((behind && elementOf(behind)) || here.some((one) => elementOf(one.control)))
}

/** Whether the page may ask this user if they want lesson `id`. */
export const mayAsk = (id) =>
  kept.loaded && isPending(id) && !step.value && !wanted.value && !followed.value

/** The user does not want lesson `id` now; it is not offered again. */
export const declineLesson = (id) => void begun(id).catch(() => {})

/** Whether nothing is going on that lesson `id` would disturb, and all it needs is here. */
export function mayBegin(id) {
  if (!kept.loaded || !isPending(id)) return false
  if (step.value || wanted.value || followed.value) return false
  if (document.visibilityState !== "visible" || isDialogOpen() || isWriting()) return false
  const { needs } = LESSONS[id]
  if (needs === "model" && !(setup.view && hasModel())) return false
  if (needs === "session" && !useInstancesStore().list.length) return false
  if (needs === "two" && creaturesIn(shownSession()) < 2) return false
  return isInView(id)
}

/** Lesson `id` opens by itself, unless another device of the user began it meanwhile. */
export async function beginByItself(id) {
  const begins = await begun(id, true).catch(() => false)
  if (begins && !step.value && !isDialogOpen() && !isWriting()) point(stepsOf(id), "", id)
}
