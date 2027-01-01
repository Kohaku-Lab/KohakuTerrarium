/**
 * What a new session is made of and the start of it, for the dialog and the
 * phone's sheet: a creature or a recipe (`mode`, `configPath`), its name, the
 * machine and the working directory, which starts as the one last worked in on that
 * machine, or as the folder open in VS Code around the page; what was last started there is chosen already. `initial` may give
 * `{ mode, config, pwd, node, name, fixed }`; with `fixed` its config stays the one given, and
 * the session is called after it. `begin` is what the first session begins with, `{practice, message, waits, waiting}`:
 * no folder is chosen beforehand, and `practice`, for who only wants to try, is not the last worked in.
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { forgetConfig, lastConfig, rememberConfig } from "@/state/newSession/lastConfig"
import { lastWorkdir, rememberWorkdir } from "@/state/newSession/lastWorkdir"
import { useTabsStore } from "@/state/tabs/tabs"
import { configAPI, projectsAPI } from "@/platform/api/api"
import { editorFolder } from "@/platform/desktop/vscode/editor"
import { besideEditor } from "@/platform/hosts/besideEditor"
import { refusalText } from "@/features/worksAt/reasons"
import { usePackageTools } from "@/features/worksAt/usePackageTools"
import { placeNode, placeOf } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"
import { firstBegun } from "@/state/setup/firstBegun"
import { placeText, usePlacesStore } from "@/state/places/places"
import { randomNameFor } from "@/features/newSession/randomName"

const KINDS = ["creature", "terrarium"]

export function useNewSession(initial = {}) {
  const tabs = useTabsStore()
  const { t } = useI18n()
  const places = usePlacesStore()

  const mode = ref(KINDS.includes(initial.mode) ? initial.mode : KINDS[0])
  const name = ref(initial.name || "")
  const given = initial.fixed ? initial.config : ""
  const namePlaceholder = ref(
    given ? given.split(/[\\/]/).filter(Boolean).pop() : randomNameFor(mode.value),
  )
  const startsAt = placeOf(initial.node)
  const onNode = ref(startsAt?.home || initial.node || "_host")
  /** The place its tools work at, "" for the machine it lives on. */
  const place = ref(startsAt?.place || "")
  /** The node whose folders are chosen from. */
  const base = computed(() => places.choiceOf(place.value)?.base || place.value)
  const filesNode = computed(() =>
    base.value ? placeNode(onNode.value, base.value) : onNode.value,
  )
  const pwd = ref(initial.pwd || "")
  const pwdTouched = ref(Boolean(initial.pwd || initial.begin))
  const projects = ref([])
  const nodeProjects = computed(() => {
    return projects.value.filter((p) => !p.hidden && (p.node || "_host") === filesNode.value)
  })
  const configPath = ref(initial.config || lastOf())
  const starting = ref(false)
  /** The system of the machine whose folders are asked for, as its server names it. */
  const system = ref("")
  const error = ref("")
  /** The path of what is not there any more: the one given, or the one last started, which another one stands in for. */
  const gone = ref("")
  let pwdRequest = 0
  const { names: packageNames, allowed: packageTools } = usePackageTools({
    config: () => configPath.value,
    place: () => place.value,
    node: () => onNode.value,
  })

  // At another place no folder means the home folder there.
  const canSubmit = computed(
    () =>
      !starting.value &&
      !!onNode.value &&
      !!(pwd.value.trim() || place.value) &&
      !!configPath.value.trim() &&
      configPath.value !== gone.value,
  )

  /** The creature or recipe last started on this machine, when `mode` is its kind. */
  function lastOf() {
    const last = lastConfig(onNode.value)
    return last?.kind === mode.value ? last.configPath : ""
  }

  function setMode(next) {
    if (next === mode.value) return
    mode.value = next
    configPath.value = lastOf()
    error.value = ""
    void findGone()
    if (!name.value.trim()) namePlaceholder.value = randomNameFor(next)
  }

  const listed = (node) =>
    mode.value === "terrarium"
      ? configAPI.listTerrariums()
      : configAPI.listCreatures({ onNode: node })

  /** What was deleted since it was last started gives its place to the first of the list. */
  async function findGone() {
    const path = configPath.value
    const node = onNode.value
    // Another machine has files of its own, and a package may be on its way.
    if (!path || node !== "_host" || initial.begin?.waits) return
    const isGone = await configAPI.beforeStart(path).then(
      () => false,
      (err) => err?.response?.status === 404,
    )
    if (!isGone || configPath.value !== path) return
    gone.value = path
    if (path === initial.config) return
    forgetConfig(node)
    const rows = await listed(node).catch(() => [])
    if (configPath.value === path && onNode.value === node)
      configPath.value = rows?.find((row) => row.path !== path)?.path || ""
  }

  function rerollName() {
    namePlaceholder.value = randomNameFor(mode.value)
    name.value = ""
  }

  /** Use this folder, also after the machine changes. */
  function setPwd(path) {
    pwd.value = path
    pwdTouched.value = true
  }

  /** Work at `at.place`, in the folder saved with it or the one last used there; or live on `at.node`. */
  function workAt(at) {
    const before = place.value
    place.value = at.place
    if (at.place) {
      pwdRequest += 1
      pwdTouched.value = false
      onNode.value = at.node
      pwd.value = at.folder || lastWorkdir(filesNode.value)
      error.value = ""
      return
    }
    if (before) pwdTouched.value = false
    if (onNode.value !== at.node) onNode.value = at.node
    else if (before) refreshPwd()
  }

  async function refreshPwd() {
    if (place.value) return
    const request = ++pwdRequest
    if (!pwdTouched.value) {
      const open = onNode.value === "_host" && besideEditor() ? editorFolder() : ""
      pwd.value = open || lastWorkdir(onNode.value)
      if (open) return
    }
    if (!onNode.value) return
    const known = pwd.value
    try {
      const info = await configAPI.getServerInfo({ onNode: onNode.value })
      if (request === pwdRequest) system.value = info?.platform || ""
      // The server also knows the sessions that did not begin on this page.
      const folder = info?.last_workdir || known || info?.workdir || info?.cwd
      if (request === pwdRequest && folder && !pwdTouched.value) pwd.value = folder
    } catch {
      /* the field stays editable */
    }
  }

  // Paths are machine-specific: a new machine has its own last config and directory.
  watch(
    onNode,
    () => {
      configPath.value = given || lastOf()
      error.value = ""
      void findGone()
      refreshPwd()
    },
    { flush: "sync" },
  )

  /** Start this creature or recipe. */
  function choose({ kind, configPath: path }) {
    setMode(kind)
    configPath.value = path
    error.value = ""
  }

  /** Start it and open `openMode`; its id, or null with `error` set. */
  async function start(openMode = "chat") {
    if (!canSubmit.value) return null
    starting.value = true
    error.value = ""
    try {
      const workdir = pwd.value.trim()
      const config = configPath.value.trim()
      const id = await tabs.createSession({
        kind: mode.value,
        configPath: config,
        pwd: workdir,
        name: name.value.trim() || namePlaceholder.value,
        nameSuggested: !name.value.trim(),
        attachMode: openMode,
        onNode: onNode.value,
        ...(place.value
          ? {
              pwd: "",
              worksAt: placeText(places.choiceOf(place.value)?.id || place.value, workdir),
              packageTools: packageTools.value,
            }
          : {}),
      })
      if (workdir !== initial.begin?.practice) rememberWorkdir(filesNode.value, workdir)
      rememberConfig(onNode.value, { kind: mode.value, configPath: config })
      // Here, for the page around may be gone by now.
      if (initial.begin) void firstBegun(id, initial.begin)
      return id
    } catch (err) {
      error.value = refusalText(err, t)
      return null
    } finally {
      starting.value = false
    }
  }

  onMounted(() => {
    refreshPwd()
    void findGone()
    projectsAPI
      .list()
      .then(({ projects: rows }) => {
        projects.value = rows ?? []
      })
      .catch(() => {})
  })
  onBeforeUnmount(() => {
    pwdRequest += 1
  })

  return {
    mode,
    name,
    namePlaceholder,
    onNode,
    place,
    filesNode,
    workAt,
    packageNames,
    packageTools,
    pwd,
    nodeProjects,
    configPath,
    starting,
    error,
    gone,
    canSubmit,
    system,
    setMode,
    choose,
    setPwd,
    rerollName,
    start,
  }
}
