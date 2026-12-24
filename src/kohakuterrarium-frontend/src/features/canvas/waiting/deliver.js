/** Brings waiting texts to their pearls, and says what became of those that cannot be saved. */

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { pearlFileName } from "@/features/canvas/cards/pearlText"
import { parsePearlKey, usePearlStore } from "@/features/canvas/store/pearls"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { claim, release } from "@/features/canvas/waiting/claim"
import { waitingIn } from "@/features/canvas/waiting/waitingTexts"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { saveBlob } from "@/platform/clipboard/clipboardMedia"
import { useI18n } from "@/platform/i18n/i18n"

// A machine that has just come back lists its sessions a moment later.
const SURE_MS = 10000
const MEDIA = { page: "text/html", doc: "text/markdown" }
const REFUSED = [400, 403, 413, 422]
const statusOf = (error) => error?.response?.status

/** Since when a session, or the creature of a text, was found stopped or gone. */
const missing = new Map()
/** The texts without a place that this page has told about. */
const told = new Set()

/** Save the texts of `waiting`, `{session: [pearl key]}`, whose creatures are there. */
export async function deliverTexts(waiting) {
  for (const [session, keys] of Object.entries(waiting)) {
    const found = await whereIs(session)
    if (found.creatures) for (const key of keys) await deliver(session, key, found)
    else if (found.state && isSure(session, found.state))
      for (const key of keys) tellMissing(session, key, found.state)
  }
}

/** `{id, creatures}` of a running session, `{state}` of a "stopped" or "gone" one, else nothing. */
async function whereIs(session) {
  try {
    const { id, creatures } = await useInstancesStore().peek(session)
    missing.delete(session)
    return { id, creatures }
  } catch (error) {
    if (statusOf(error) !== 404) return {}
  }
  if (await useInstancesStore().peekAway(session)) {
    missing.delete(session)
    return {}
  }
  try {
    await sessionAPI.describeDeletion(session)
    return { state: "stopped" }
  } catch (error) {
    return statusOf(error) === 404 ? { state: "gone" } : {}
  }
}

function isSure(session, state) {
  const before = missing.get(session)
  if (before?.state !== state) missing.set(session, { state, since: Date.now() })
  return before?.state === state && Date.now() - before.since >= SURE_MS
}

async function deliver(session, key, { id, creatures }) {
  const { creature, pearlId } = parsePearlKey(key)
  const there = creatures.find((one) => one.name === creature)
  if (there?.status === "away") return
  const name = `${session} ${key}`
  if (!(await claim(name))) return
  try {
    if (!waitingIn(session).includes(key)) return
    const scope = { session: id, creature: there?.creature_id || creature }
    await save(session, { key, creature, pearl_id: pearlId, scope })
  } finally {
    release(name)
  }
}

async function save(session, pearl) {
  const { t } = useI18n()
  const pearls = usePearlStore(session)
  const { title, content, kind } = pearls.keptDraft(pearl.key)
  const say = (level, body) => tell(session, pearl, { level, title, body })
  try {
    return await pearls.saveDraft(pearl)
  } catch (error) {
    const status = statusOf(error)
    const there = pearls.find(pearl.creature, pearl.pearl_id)
    if (status === 409 && there && pearls.isBehind(there)) {
      const { number, made_by: by } = there.latest
      pearls.setDraft(pearl.key, { waits: false })
      const line = by === "user" ? "pearl.newerYours" : "pearl.newer"
      return say("warn", t(line, { n: number, name: pearl.creature }))
    }
    if (REFUSED.includes(status)) return refused(error)
    if (status !== 404) return
  }
  // The pearl was deleted, or is on another branch of the conversation.
  try {
    const isNew = await pearls.saveAnew(pearl, { kind: kind || "doc", title, content })
    if (isNew) say("info", t("pearl.keptAnew"))
  } catch (error) {
    if (REFUSED.includes(statusOf(error))) return refused(error)
    // Its creature has left the session.
    const name = `${session} ${pearl.key}`
    if (statusOf(error) === 404 && isSure(name, "gone")) tellMissing(session, pearl.key, "gone")
  }

  function refused(error) {
    pearls.setDraft(pearl.key, { waits: false })
    say("error", t("pearl.saveFailed", { error: error.response.data?.detail || error.message }))
  }
}

/** Say `body` until the user closes it; `Open` leads to the pearl. */
function tell(session, { creature, pearl_id: pearlId }, { level, title, body, actions }) {
  const { t } = useI18n()
  const open = () => {
    useTabsStore().openTab({ kind: "attach", id: `attach:${session}`, target: session })
    if (pearlId) useWantedPearl().want(session, { pearlId, creature })
  }
  const buttons = actions || [{ label: t("pearl.open"), run: open }]
  useNotificationsStore().push({ level, title, body, actions: buttons, timeoutMs: 0 })
}

function tellMissing(session, key, state) {
  const { t } = useI18n()
  const pearls = usePearlStore(session)
  const draft = pearls.keptDraft(key)
  if (!draft) return
  const { title, content } = draft
  if (state === "stopped") {
    if (draft.told) return
    pearls.setDraft(key, { told: true })
    return tell(session, {}, { level: "info", title, body: t("pearl.waitsStopped") })
  }
  const name = `${session} ${key}`
  if (told.has(name)) return
  told.add(name)
  const drop = () => pearls.setDraft(key, null)
  const download = () => {
    const type = MEDIA[draft.kind] || "text/plain"
    saveBlob(new Blob([content], { type }), pearlFileName(title, type))
    drop()
  }
  const actions = [
    { label: t("pearl.download"), run: download },
    { label: t("pearl.discard"), run: drop },
  ]
  tell(session, {}, { level: "warn", title, body: t("pearl.nowhere"), actions })
}
