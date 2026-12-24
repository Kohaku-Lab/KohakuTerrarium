import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { historyRow, knownBy, liveOf, statusNow } from "@/features/history/list/historyRows"
import {
  editSummary,
  regenerateSummary,
  renameSession,
} from "@/features/history/list/sessionLabelActions"
import { openSaved } from "@/features/history/list/openSaved"
import { useChosenRows } from "@/features/history/list/useChosenRows"
import { useComingBack } from "@/features/history/list/useComingBack"
import { useResumeSession } from "@/features/history/list/useResumeSession"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { NO_PROJECT, projectNode, useProjectsStore } from "@/features/shell/store/projects"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { downloadUrl } from "@/platform/links/imageLightbox"
import { loadPart } from "@/platform/pageVersion/lazyView"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

export const PAGE = 30
/** The most the server gives in one reply; an `endless` list under project headings reads this much. */
export const WHOLE = 500

export const SORTS = [
  { value: "last_active", label: "lab.history.recent" },
  { value: "created_at", label: "lab.history.created" },
]

/**
 * Every saved session, as the History of either shell lists it: search, sort,
 * project filter, grouping, what can be done with a row or with several. `tab` gives the
 * History tab, which keeps the filter and the grouping.
 *
 * The list comes in pages (`page`) or, when `endless`, grows at its end
 * (`more`) and is read again as far as it is shown. `place` is an earlier
 * `leave()` to go on from.
 */
export function useSavedSessions(tab, { endless = false, place = null } = {}) {
  const { t } = useI18n()
  const { awaySentence, onReturn } = useMachineTexts()
  const tabs = useTabsStore()
  const conversations = useConversationsStore()
  const cluster = useClusterStore()
  const projects = useProjectsStore()
  const { resuming, resume: resumeRow } = useResumeSession()

  const sessions = ref(place?.sessions || [])
  const total = ref(place?.total || 0)
  // How many rows the server has given of an endless list.
  const read = ref(place?.read || 0)
  const offset = ref(0)
  const loading = ref(false)
  const adding = ref(false)
  const error = ref("")
  const moreError = ref("")
  const wanted = tabs.takeSearch(tab()?.id)
  const search = ref(wanted || place?.search || "")
  const sort = ref(place?.sort || SORTS[0].value)
  const resumeOn = ref(place?.resumeOn || "")
  const project = ref(tab()?.project || "")
  const grouped = ref(Boolean(tab()?.groupByProject))
  const embeddings = ref({ row: null, open: false, rebuild: false })
  let generation = 0
  // The server was asked to look at its files again and has not done so yet.
  let owed = false
  let searchTimer = null

  const rows = computed(() =>
    sessions.value.map((session) => {
      const row = historyRow(session)
      const live = liveOf(session, conversations.liveBySavedName)
      const status = statusNow(row, live)
      const busy = live?.creatures?.some((c) => ["running", "waiting"].includes(c.turn?.state))
      return { ...row, live, status, failed: row.failed && !busy }
    }),
  )
  const choice = useChosenRows(() => rows.value)
  const deleting = ref(false)
  const filtered = computed(() => !!search.value.trim())
  const size = computed(() => (endless && grouped.value ? WHOLE : PAGE))
  const hasMore = computed(() => endless && read.value < total.value)
  const projectOptions = computed(() => {
    const list = projects.projects.map((p) => ({
      id: p.id,
      name: p.name || p.path,
      count: p.session_count,
      node: projectNode(p) || "",
    }))
    const current = project.value
    if (current && current !== NO_PROJECT && !list.some((p) => p.id === current)) {
      const named = rows.value.find((row) => row.projectId === current)
      list.push({ id: current, name: named?.projectName || current })
    }
    return list
  })

  function ask(params) {
    const filter = project.value ? { project: project.value } : {}
    return sessionAPI.list({ search: search.value.trim(), sort: sort.value, ...params, ...filter })
  }

  async function fetchSessions(refresh = false, quiet = false) {
    const mine = ++generation
    clearTimeout(searchTimer)
    owed ||= refresh
    loading.value = !quiet
    adding.value = false
    error.value = ""
    moreError.value = ""
    try {
      const limit = endless ? Math.min(WHOLE, Math.max(size.value, read.value)) : PAGE
      const data = await ask({ limit, offset: offset.value, refresh: owed })
      if (mine !== generation) return
      owed = false
      sessions.value = data?.sessions || []
      total.value = data?.total || 0
      read.value = sessions.value.length
      // A session that came back with its machine can be running before the open list knows.
      if (rows.value.some((row) => row.status === "running" && !row.live)) conversations.fetchAll()
    } catch (err) {
      if (mine === generation) error.value = apiErrorDetail(err)
    } finally {
      if (mine === generation) loading.value = false
    }
  }

  useComingBack(rows, () => fetchSessions(false, true))
  useServerChanged(["returns"], () => fetchSessions(false, true))
  // An endless list is read again by its own page whenever a session starts or ends.
  watch(
    () => [...conversations.liveBySavedName.keys()].sort().join("\n"),
    () => {
      const waited = sessions.value.some((session) => session.stop_reason === "coming")
      const ended = rows.value.some((row) => row.status === "running" && !row.live)
      if (!endless && (waited || ended)) fetchSessions(ended, true)
    },
  )

  /** Read the next rows of an endless list. */
  async function more() {
    if (loading.value || adding.value || !hasMore.value) return
    const mine = generation
    adding.value = true
    moreError.value = ""
    try {
      const data = await ask({ limit: size.value, offset: read.value, refresh: false })
      if (mine !== generation) return
      const next = data?.sessions || []
      const known = new Set(sessions.value.map((session) => session.name))
      sessions.value = [...sessions.value, ...next.filter((session) => !known.has(session.name))]
      total.value = next.length ? data.total || 0 : read.value
      read.value += next.length
    } catch (err) {
      if (mine === generation) moreError.value = apiErrorDetail(err)
    } finally {
      if (mine === generation) adding.value = false
    }
  }

  function page(delta) {
    offset.value = Math.max(0, offset.value + delta * PAGE)
    return fetchSessions()
  }

  function startOver() {
    offset.value = 0
    read.value = 0
  }

  // Typing waits for a pause; a sort change reloads at once. Either way older replies are dropped.
  watch(search, () => {
    generation++
    clearTimeout(searchTimer)
    startOver()
    loading.value = true
    searchTimer = setTimeout(() => fetchSessions(), 300)
  })
  watch(sort, () => {
    startOver()
    fetchSessions()
  })
  watch(project, (value) => {
    startOver()
    if (tab()?.id) tabs.setHistoryView(tab().id, { project: value })
    fetchSessions()
  })
  watch(grouped, (value) => {
    if (tab()?.id) tabs.setHistoryView(tab().id, { groupByProject: value })
    if (value && hasMore.value) fetchSessions()
  })
  watch(
    () => cluster.awayKey,
    () => fetchSessions(true),
  )
  watch(
    () => tab()?.search,
    (value) => {
      if (value) search.value = tabs.takeSearch(tab().id)
    },
  )
  watch(
    () => tab()?.projectRequest,
    () => {
      if (typeof tab()?.project === "string") project.value = tab().project
    },
  )

  /** What resuming this row on the picked machine means while its own is away, or "". */
  function takeoverOf(row) {
    const machine = cluster.awayOf(row.key, row.status === "away" ? row.node : "")
    if (!machine || machine.returning || !resumeOn.value || resumeOn.value === machine.nodeId)
      return ""
    return `${awaySentence(machine)} ${onReturn(machine)}`
  }

  const resume = (row, attachMode = "chat") =>
    resumeRow(row, { attachMode, onNode: resumeOn.value })

  async function remove(row) {
    const { deleteSession } = await loadPart(
      () => import("@/features/history/list/deletion/deleteSession"),
    )
    if (await deleteSession(t, row.key, knownBy(row))) await fetchSessions(true)
  }

  /** Delete the picked rows after one question; those that could not be stay picked. */
  async function removeChosen() {
    const picked = [...choice.chosen.value.values()].map((row) => ({
      name: row.key,
      label: knownBy(row),
      live: Boolean(row.live),
    }))
    if (!picked.length || deleting.value) return
    const { deleteSessions } = await loadPart(
      () => import("@/features/history/list/deletion/deleteSession"),
    )
    const left = await deleteSessions(t, picked, (busy) => (deleting.value = busy))
    if (!left) return
    choice.keep(left)
    await fetchSessions(true)
    if (!endless && !rows.value.length && offset.value) await page(-1)
  }

  async function relabel(saving) {
    if (await saving) await fetchSessions(true)
  }

  function buildEmbeddings(row, rebuild) {
    embeddings.value = { row, rebuild, open: true }
  }

  /** Do what a row's menu offers, by the name of the entry. */
  function act(command, row) {
    if (command === "view") return openSaved(row)
    if (command === "resume") return resume(row)
    if (command === "resumeInspector") return resume(row, "both")
    if (command === "delete") return remove(row)
    if (command === "choose") return choice.start(row)
    if (command === "download") return downloadUrl(sessionAPI.fileUrl(row.key), "")
    if (command === "rename") {
      return relabel(renameSession(t, row.key, row.labelFrom === "title" ? row.label : ""))
    }
    if (command === "editSummary") return relabel(editSummary(t, row.key, row.summaryText))
    if (command === "regenerate") return relabel(regenerateSummary(t, row.key))
    return buildEmbeddings(row, command === "rebuildEmbeddings")
  }

  /** What `place` needs to go on here. */
  const leave = () => ({
    sessions: sessions.value,
    total: total.value,
    read: read.value,
    search: search.value,
    sort: sort.value,
    resumeOn: resumeOn.value,
  })

  /** The list as it is known, then with what the running sessions have written since. */
  async function openList() {
    const first = fetchSessions()
    const mine = generation
    await first
    if (mine === generation && rows.value.some((row) => row.live)) await fetchSessions(true)
  }

  onMounted(() => {
    void openList()
    if (!projects.loaded) void projects.load()
  })
  onBeforeUnmount(() => {
    generation++
    clearTimeout(searchTimer)
  })

  return {
    rows,
    total,
    offset,
    loading,
    adding,
    error,
    moreError,
    hasMore,
    search,
    sort,
    project,
    projectOptions,
    grouped,
    resumeOn,
    resuming,
    embeddings,
    filtered,
    fetchSessions,
    more,
    page,
    takeoverOf,
    view: openSaved,
    resume,
    act,
    choice,
    deleting,
    removeChosen,
    leave,
  }
}
