/** What a call was given and gave back, whole: what the page has, or what the server keeps. */

import { computed, inject, provide, shallowRef, toValue, watch } from "vue"

import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { formatBytes } from "@/design/format/bytes"
import { extractTextContent, resultWithError } from "@/features/chat/tools/callResult"
import { toolName } from "@/features/chat/tools/chatToolGrouping"
import { argumentRows } from "@/features/chat/tools/given/argumentRows"
import { useChatStore } from "@/features/chat/store/chat"
import { useSharedT } from "@/platform/i18n/sharedT"

const PLACE = Symbol("kt-calls-of")

/**
 * Where the server keeps the calls drawn below: `place()` is `{live, session, agent}`, with
 * `job` for the calls of the sub-agent of that job and `calls` for them in their order.
 */
export const provideCallsOf = (place) => provide(PLACE, place)

/** The place of the calls in the conversation `tab` of a chat store. */
export function placeInChat(chat, tab) {
  const shown = String(chat._instanceId || "")
  const saved = shown.startsWith("session:")
  const session = saved ? shown.slice("session:".length) : chat._instanceGraphId || ""
  return { live: !saved, session, agent: tab || chat.activeTab || "" }
}

/** What the server is asked for, `[job, which]`, or null for a call it does not know by itself. */
function askedFor(call, { job, calls } = {}) {
  if (!job) return call.jobId ? [call.jobId, {}] : null
  if (call.toolCallId) return [job, { inside: call.toolCallId }]
  const line = call.args?.info
  if (!line) return call.id ? [job, { inside: call.id }] : null
  const same = (calls || []).filter((one) => one.name === call.name && one.args?.info === line)
  return [job, { line, nth: Math.max(0, same.indexOf(call)) }]
}

/**
 * The call of `call()` whole. `rows(typed)` are its arguments, `text` its result as text, `cut`
 * what its tool left out. `lacks` says that the page has less than the server; `load()` brings
 * the rest, `lost` that nobody has it. `parts(typed)` and `read` are for `WholeWindow.vue`.
 */
export function useWholeCall(call, place = null) {
  const t = useSharedT()
  const chat = inject("chatStore", null) || useChatStore()
  const tab = inject("messageTab", null)
  const given = place || inject(PLACE, () => placeInChat(chat, toValue(tab)))
  const came = shallowRef(null)
  // The server has no more of it either.
  const lost = shallowRef(false)

  // A call of a sub-agent is drawn from the lines that tell of it.
  const isLine = computed(() => Boolean(given().job && call().args?.info))
  const lacks = computed(() => !came.value && Boolean(call().cut || call().argsCut || isLine.value))
  const shown = computed(() => {
    const { value } = came
    if (!value) return call()
    return { ...call(), args: value.args, argsCut: false }
  })
  const rows = (typed = false) => argumentRows(shown.value, { typed })
  const text = computed(() => {
    const { value } = came
    const ended = value && value.output != null
    return extractTextContent(
      ended || value?.error ? resultWithError(value.output || "", value) : call().result || "",
    )
  })
  const cut = computed(() => came.value?.cut || null)

  function fetchCall(more = {}) {
    const { live, session, agent } = given()
    const asked = askedFor(call(), given())
    if (!asked || !session) return Promise.reject({ response: { status: 404 } })
    const [job, which] = asked
    return (live ? terrariumAPI : sessionAPI).getCall(session, agent, job, { ...which, ...more })
  }

  let loading = null
  /** Bring what the page lacks; rejects when nobody has it. */
  function load() {
    loading ||= fetchCall()
      .then((value) => {
        came.value = value
        lost.value = false
      })
      .catch((error) => {
        lost.value = lacks.value && error.response?.status === 404
        throw error
      })
      .finally(() => (loading = null))
    return loading
  }
  // The result of a call that ran when it was asked for.
  watch(
    () => call().status,
    () => {
      came.value = null
      lost.value = false
    },
  )

  const note = computed(() => {
    const { left_out: bytes, path, here } = cut.value || {}
    if (!bytes || here) return ""
    return t(path ? "chat.whole.gone" : "chat.whole.lost", { size: formatBytes(bytes), path })
  })

  function parts(typed) {
    const result = {
      key: "result",
      name: t("chat.whole.result"),
      text: text.value,
      note: note.value,
      read: cut.value?.here ? (at) => fetchCall({ at }) : null,
    }
    const args = rows(typed).map((row, at) => ({
      ...row,
      key: `given-${at}`,
      name: row.name || t("chat.whole.given"),
      mono: Boolean(row.name),
    }))
    return result.text || result.read ? [...args, result] : args
  }

  /** The props of the window. The server is asked when it may know more than the page. */
  function windowProps() {
    const more = lacks.value || (!came.value && /\[output truncated: \d+ of/.test(text.value))
    return { title: toolName(call().name), mono: true, parts, load: more ? loadForWindow : null }
  }
  async function loadForWindow() {
    try {
      await load()
    } catch (error) {
      if (lacks.value) throw error
    }
  }

  return { lacks, rows, text, cut, load, lost, came, windowProps }
}
