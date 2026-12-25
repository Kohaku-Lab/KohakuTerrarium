/**
 * What a new session is made of and the start of it, for the dialog and the
 * phone's sheet: a creature or a recipe (`mode`, `configPath`), its name, the
 * machine and the working directory, which starts as the one last worked in on that
 * machine, or as the folder open in VS Code around the page; what was last started there is chosen already. `initial` may give
 * `{ mode, config, pwd, node, name, fixed }`; with `fixed` its config stays the one given, and
 * the session is called after it.
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { lastConfig, rememberConfig } from "@/features/shell/newSession/lastConfig"
import { lastWorkdir, rememberWorkdir } from "@/features/shell/newSession/lastWorkdir"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { configAPI, projectsAPI } from "@/platform/api/api"
import { editorFolder } from "@/platform/desktop/vscode/editor"
import { besideEditor } from "@/platform/hosts/besideEditor"
import { randomNameFor } from "@/features/shell/newSession/randomName"

const KINDS = ["creature", "terrarium"]

export function useNewSession(initial = {}) {
  const tabs = useTabsStore()

  const mode = ref(KINDS.includes(initial.mode) ? initial.mode : KINDS[0])
  const name = ref(initial.name || "")
  const given = initial.fixed ? initial.config : ""
  const namePlaceholder = ref(
    given ? given.split(/[\\/]/).filter(Boolean).pop() : randomNameFor(mode.value),
  )
  const onNode = ref(initial.node || "_host")
  const pwd = ref(initial.pwd || "")
  const pwdTouched = ref(Boolean(initial.pwd))
  const projects = ref([])
  const nodeProjects = computed(() => {
    return projects.value.filter((p) => !p.hidden && (p.node || "_host") === onNode.value)
  })
  const configPath = ref(initial.config || lastOf())
  const starting = ref(false)
  const error = ref("")
  let pwdRequest = 0

  const canSubmit = computed(
    () => !starting.value && !!onNode.value && !!pwd.value.trim() && !!configPath.value.trim(),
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
    if (!name.value.trim()) namePlaceholder.value = randomNameFor(next)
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

  async function refreshPwd() {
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
      })
      rememberWorkdir(onNode.value, workdir)
      rememberConfig(onNode.value, { kind: mode.value, configPath: config })
      return id
    } catch (err) {
      error.value = err?.response?.data?.detail || err?.message || String(err)
      return null
    } finally {
      starting.value = false
    }
  }

  onMounted(() => {
    refreshPwd()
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
    pwd,
    nodeProjects,
    configPath,
    starting,
    error,
    canSubmit,
    setMode,
    choose,
    setPwd,
    rerollName,
    start,
  }
}
