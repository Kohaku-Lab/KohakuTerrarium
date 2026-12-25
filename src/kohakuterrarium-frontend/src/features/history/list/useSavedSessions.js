import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { giveSession } from "@/features/accounts/giving/giveCopy"
import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { MARKS } from "@/features/history/list/markEntries"
import { historyRow, knownBy, liveOf, statusNow } from "@/features/history/list/historyRows"
import {
  editSummary,
  regenerateSummary,
  renameSession,
} from "@/features/history/list/sessionLabelActions"
import { exportSession } from "@/features/history/list/exports"
import { importSession } from "@/features/history/list/importSession"
import { openSaved } from "@/features/history/list/openSaved"
import { useChosenSessions } from "@/features/history/list/useChosenSessions"
import { useComingBack } from "@/features/history/list/useComingBack"
import { useNarrowing } from "@/features/history/list/useNarrowing"
import { useResumeSession } from "@/features/history/list/useResumeSession"
import { openCreatureInStudio, placeIn } from "@/features/shell/rail/studioDoor"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { projectLabel } from "@/features/shell/store/projectName"
import { NO_PROJECT, projectNode, useProjectsStore } from "@/features/shell/store/projects"
import { namesOf, useSessionMarksStore } from "@/features/shell/store/sessionMarks"
import { useListInStep } from "@/features/shell/store/useListInStep"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useShellKind } from "@/platform/device/useShellKind"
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
/** The order offered as well while there is a search. */
const BEST = { value: "relevance", label: "history.bestMatch" }

/**
 * Every saved session, as the History of either shell lists it: search, sort,
 * filters by project, month and creature, grouping, and what can be done with a row. `tab` gives the
 * History tab, which keeps the filter and the grouping.
 *
 * The list comes in pages (`page`) or, when `endless`, grows at its end
 * (`more`) and is read again as far as it is shown. `place` is an earlier
 * `leave()` to go on from. A search shows what is found at once and goes on while the
 * server still reads what was said (`unread`). Pinned sessions stand first, and those put away
 * are left out and counted (`away`) unless `showAway` is on; a search finds them. The
 * conversations of Studio are among those left out, also of a search.
 */
export function useSavedSessions(tab, { endless = false, place = null } = {}) {
  const { t } = useI18n()
  const { awaySentence, onReturn } = useMachineTexts()
  const tabs = useTabsStore()
  const conversations = useConversationsStore()
  const cluster = useClusterStore()
  const projects = useProjectsStore()
  const marks = useSessionMarksStore()
  const { resuming, resume: resumeRow } = useResumeSession()
  const { hasStudio } = useShellKind()

  const sessions = ref(place?.sessions || [])
  const total = ref(place?.total || 0)
  // How many rows the server has given of an endless list.
  const read = ref(place?.read || 0)
  const offset = ref(0)
  const loading = ref(false)
  const adding = ref(false)
  const error = ref("")
  const moreError = ref("")
  const withStudio = Boolean(tab()?.studio)
  const wanted = tabs.takeSearch(tab()?.id)
  const search = ref(wanted || place?.search || "")
  const sort = ref(place?.sort || SORTS[0].value)
  const unread = ref(0)
  const reading = ref(false)
  const away = ref(place?.away || 0)
  const showAway = ref(withStudio || Boolean(place?.showAway))
  const resumeOn = ref(place?.resumeOn || "")
  const narrowing = useNarrowing(place)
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
      const marked = { pinned: marks.isPinned(row.key), hidden: marks.isHidden(row.key) }
      return { ...row, ...marked, live, status, failed: row.failed && !busy }
    }),
  )
  const filtered = computed(() => !!search.value.trim())
  /** Whether the whole list of a project is shown in which teams of others work. */
  const teamsHere = computed(
    () =>
      !filtered.value &&
      !narrowing.narrowed.value &&
      conversations.teamsIn(project.value).length > 0,
  )
  const sorts = computed(() => (filtered.value ? [...SORTS, BEST] : SORTS))
  const size = computed(() => (endless && grouped.value ? WHOLE : PAGE))
  const hasMore = computed(() => endless && read.value < total.value)
  const projectOptions = computed(() => {
    const list = projects.projects.map((p) => ({
      id: p.id,
      name: projectLabel(p) || p.path,
      count: p.session_count,
      node: (p.above !== p.node && projectNode(p)) || "",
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
    const listed = filtered.value ? {} : { pinnedFirst: true, hidden: showAway.value }
    return sessionAPI.list({
      search: search.value.trim(),
      sort: sort.value,
      studio: showAway.value,
      ...params,
      ...filter,
      ...listed,
      ...narrowing.params.value,
    })
  }

  function take(data) {
    sessions.value = data?.sessions || []
    total.value = data?.total || 0
    away.value = data?.hidden || 0
    read.value = sessions.value.length
    return data?.unread || 0
  }

  const span = () => ({
    limit: endless ? Math.min(WHOLE, Math.max(size.value, read.value)) : PAGE,
    offset: offset.value,
  })

  /** Search on in the `left` sessions the server had not read, as long as that gets less. */
  async function searchOn(mine, left) {
    reading.value = true
    try {
      while (mine === generation && left) {
        const rowsBefore = read.value
        const data = await ask({ ...span(), read: true })
        if (mine !== generation) return
        // Rows that were added meanwhile are not in this answer.
        if (adding.value || read.value !== rowsBefore) continue
        unread.value = take(data)
        if (unread.value >= left) return
        left = unread.value
      }
    } catch {
      // What is found so far stays, and the page says how much is not looked through.
    } finally {
      if (mine === generation) reading.value = false
    }
  }

  /** Read the list; `known` asks for it as the server knows it, and leaves what is owed owed. */
  async function fetchSessions(refresh = false, quiet = false, known = false) {
    const mine = ++generation
    clearTimeout(searchTimer)
    owed ||= refresh
    loading.value = !quiet
    adding.value = false
    reading.value = false
    unread.value = 0
    error.value = ""
    moreError.value = ""
    try {
      const data = await ask({ ...span(), refresh: owed && !known })
      if (mine !== generation) return
      owed &&= known
      const left = take(data)
      if (left) void searchOn(mine, left)
      // A session that came back with its machine can be running before the open list knows.
      if (rows.value.some((row) => row.status === "running" && !row.live)) conversations.fetchAll()
    } catch (err) {
      if (mine === generation) error.value = apiErrorDetail(err)
    } finally {
      if (mine === generation) loading.value = false
    }
  }

  /** Read the list as the server knows it, then once more when it still owes a look at its files. */
  async function fetchKnown(quiet = false) {
    const first = fetchSessions(false, quiet, true)
    const mine = generation
    await first
    if (mine === generation && owed) await fetchSessions(false, true)
  }

  useListInStep(sessions, (held) => {
    total.value = Math.max(0, total.value - held)
    read.value = Math.max(0, read.value - held)
  })
  useComingBack(rows, () => fetchSessions(false, true))
  useServerChanged(["returns", "saved_sessions", "projects"], () => fetchSessions(false, true))
  watch(
    () => marks.version,
    () => fetchKnown(true),
  )
  // An endless list is read again by its own page whenever a session starts or ends.
  watch(
    () => [...conversations.liveBySavedName.keys()].sort().join("\n"),
    () => {
      const waited = sessions.value.some((session) => session.stop_reason === "coming")
      const ended = rows.value.some((row) => row.status === "running" && !row.live)
      // One that was put away is listed as long as it runs.
      const passing = !showAway.value && (away.value || rows.value.some((row) => row.hidden))
      if (!endless && (waited || ended || passing)) fetchSessions(ended, true)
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
    if (!filtered.value && sort.value === BEST.value) sort.value = SORTS[0].value
    else searchTimer = setTimeout(() => fetchSessions(), 300)
  })
  watch([narrowing.month, narrowing.creature, showAway, sort], () => {
    startOver()
    fetchKnown()
  })
  watch(project, (value) => {
    startOver()
    if (tab()?.id) tabs.setHistoryView(tab().id, { project: value })
    fetchKnown()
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
      if (!value) return
      if (tab().studio) showAway.value = true
      search.value = tabs.takeSearch(tab().id)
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

  /** Go on with a session; one that Studio goes on with is opened there, where there is a Studio. */
  async function resume(row, attachMode = "chat") {
    const place = attachMode === "chat" && hasStudio.value && row.studio?.now && placeIn(row.studio)
    if (place && (await openCreatureInStudio(place))) return
    await resumeRow(row, { attachMode, onNode: resumeOn.value })
  }

  const namesOfRow = (row) => namesOf(row.key, row.parts)

  async function remove(row) {
    const { deleteSession } = await loadPart(
      () => import("@/features/history/list/deletion/deleteSession"),
    )
    const session = { name: row.key, label: knownBy(row), live: !!row.live }
    if (await deleteSession(t, session)) await fetchWithout([row])
  }

  const chosen = useChosenSessions(
    t,
    () => rows.value,
    (gone) => fetchWithout(gone),
    (chosenRows, changes) => marks.mark(chosenRows.flatMap(namesOfRow), changes),
  )

  /** Read the list again; the deleted rows go at once. */
  async function fetchWithout(gone) {
    const names = new Set(gone.map((row) => row.key))
    sessions.value = sessions.value.filter((session) => !names.has(session.name))
    await fetchSessions(true)
    if (!endless && !rows.value.length && offset.value) await page(-1)
  }

  async function importFile() {
    if (await importSession(t)) await fetchSessions(true)
  }

  async function relabel(saving) {
    if (await saving) await fetchSessions(true)
  }

  function buildEmbeddings(row, rebuild) {
    embeddings.value = { row, rebuild, open: true }
  }

  /** Do what a row's menu offers, by the name of the entry. */
  function act(command, row) {
    if (command === "view") return openSaved(row, search.value.trim())
    if (MARKS[command]) return marks.mark(namesOfRow(row), MARKS[command])
    if (command.startsWith("export-")) return exportSession(row.key, command)
    if (command === "resume") return resume(row)
    if (command === "resumeInspector") return resume(row, "both")
    if (command === "delete") return remove(row)
    if (command === "give") return giveSession(knownBy(row), row.key)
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
    away: away.value,
    showAway: showAway.value,
    resumeOn: resumeOn.value,
    month: narrowing.month.value,
    creature: narrowing.creature.value,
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
    void narrowing.load()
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
    sorts,
    unread,
    reading,
    narrowing,
    chosen,
    importFile,
    project,
    projectOptions,
    grouped,
    away,
    showAway,
    resumeOn,
    resuming,
    embeddings,
    filtered,
    teamsHere,
    fetchSessions,
    more,
    page,
    takeoverOf,
    view: (row) => openSaved(row, search.value.trim()),
    resume,
    act,
    leave,
  }
}
