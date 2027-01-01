import { computed, onMounted, reactive, ref, watch } from "vue"

import { useUpdateProgressStore } from "@/features/update/updateProgress"
import { appUpdateAPI } from "@/features/update/appUpdateApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

export const UPDATE_CHANNELS = ["stable", "beta", "nightly"]
export const UPDATE_MODES = ["manual", "notify-on-launch", "auto-on-launch"]
// What of the form says which release is the newest.
const ASKED_ABOUT = ["channel", "feedKind", "feedRepo", "feedUrl", "pinned"]
const DEFAULT_REPO = "Kohaku-Lab/KohakuTerrarium"

/**
 * State and actions of the self-update surface: the active install, the update
 * settings form, the channel probe, starting an update and rollback.
 */
export function useAppUpdate() {
  const { t } = useI18n()

  const form = reactive({
    channel: "stable",
    feedKind: "github_releases",
    feedRepo: DEFAULT_REPO,
    feedUrl: "",
    pinned: null,
    updateMode: "notify-on-launch",
    checkCacheHours: 24,
    keepVersions: 1,
  })
  const state = reactive({
    active: null,
    followed_channel: null,
    installed: [],
    returns: null,
    launcher_install: false,
    container: false,
    package: null,
    platform: null,
    py_abi: null,
    last_check_at: null,
    last_check_error: null,
  })
  const probe = reactive({
    latest: null,
    updateAvailable: null,
    reinstall: null,
    site: "",
    releases: [],
    checkedAt: null,
  })
  const busy = ref(false)
  const loaded = ref(false)
  const error = ref("")
  const progress = useUpdateProgressStore()
  const node = useNodeProcessStore()

  const managed = computed(() => state.launcher_install && !state.package)
  // Whether the server tells of its install; the source mode of the desktop app does not.
  const known = computed(() => Boolean(state.platform))
  // A candidate of the next release follows the candidates, also under "stable".
  const channel = computed(() =>
    form.channel === "stable" ? state.followed_channel || "stable" : form.channel,
  )
  const target = computed(() => form.pinned || probe.latest)
  const previous = computed(
    () => (state.installed || []).find((item) => item.version !== state.active?.version) || null,
  )
  const canRollback = computed(
    () => managed.value && !busy.value && !progress.running && previous.value !== null,
  )

  // waiting: another KT was put in the place of the one that runs, and starts next;
  // unmanaged: neither the launcher nor a package manager, `container` when KT runs in one;
  // unknown: not probed yet; reinstall: the newest release needs a Python that only a new
  // installation brings.
  const status = computed(() => {
    if (node.replaced?.version) return "waiting"
    if (!managed.value && !state.package) return state.container ? "container" : "unmanaged"
    if (probe.updateAvailable === null) return "unknown"
    if (probe.reinstall) return "reinstall"
    return probe.updateAvailable ? "available" : "current"
  })
  // The version the user went back from, while the next start of the desktop app installs it.
  const returns = computed(() => (form.updateMode === "auto-on-launch" && state.returns) || "")
  const checkedAt = computed(() => probe.checkedAt || state.last_check_at || null)

  function applySettings(payload) {
    const feed = payload.feed || {}
    form.channel = payload.channel || "stable"
    form.feedKind = feed.kind || "github_releases"
    form.feedRepo = feed.repo || DEFAULT_REPO
    form.feedUrl = feed.url || ""
    form.pinned = payload.pinned_version || null
    form.updateMode = payload.update?.mode || "notify-on-launch"
    form.checkCacheHours = payload.update?.["check-cache-hours"] || 24
    form.keepVersions = payload.update?.["keep-versions"] || 1
  }

  function applyState(payload) {
    state.active = payload.active || null
    state.followed_channel = payload.followed_channel || null
    state.installed = payload.installed || []
    state.returns = payload.returns || null
    state.launcher_install = !!payload.launcher_install
    state.container = !!payload.container
    state.package = payload.package || null
    state.platform = payload.platform || null
    state.py_abi = payload.py_abi || null
    state.last_check_at = payload.last_check_at || null
    state.last_check_error = payload.last_check_error || null
  }

  async function load() {
    try {
      const payload = await appUpdateAPI.getState()
      applyState(payload)
      applySettings(payload.settings || {})
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.loadFailed"))
    } finally {
      loaded.value = true
    }
  }

  async function probeFeed() {
    const data = await appUpdateAPI.probeFeed()
    state.followed_channel = data.channel || state.followed_channel
    probe.latest = data.latest_version || null
    probe.updateAvailable = data.update_available ?? null
    probe.reinstall = data.reinstall || null
    probe.site = data.site || ""
    probe.releases = data.releases || []
    probe.checkedAt = new Date().toISOString()
  }

  async function checkNow() {
    busy.value = true
    error.value = ""
    try {
      await probeFeed()
      await load()
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.checkFailed"))
    } finally {
      busy.value = false
    }
  }

  function set(patch) {
    Object.assign(form, patch)
  }

  // Change form fields and persist them in one step.
  function edit(patch) {
    set(patch)
    return save({ asks: ASKED_ABOUT.some((field) => field in patch) })
  }

  /** Persist the form; `asks`: what was changed can make another release the newest. */
  async function save({ asks = true } = {}) {
    if (form.feedKind === "custom" && !form.feedUrl) return
    busy.value = true
    error.value = ""
    try {
      const echoed = await appUpdateAPI.putSettings({
        feed: {
          kind: form.feedKind,
          repo: form.feedRepo || DEFAULT_REPO,
          url: form.feedKind === "custom" ? form.feedUrl : null,
        },
        channel: form.channel,
        pinned_version: form.pinned || null,
        update: {
          mode: form.updateMode,
          "check-cache-hours": form.checkCacheHours,
          "keep-versions": form.keepVersions,
        },
      })
      applySettings(echoed)
      if (asks && managed.value) await probeFeed()
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.saveFailed"))
    } finally {
      busy.value = false
    }
  }

  async function startUpdate() {
    if (progress.running) return
    error.value = ""
    try {
      await appUpdateAPI.startUpdate()
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.updateFailed"))
      return
    }
    progress.follow(appUpdateAPI.openProgressStream)
  }

  watch(
    () => progress.status,
    (now) => {
      if (now !== "ok") return
      void node.refresh()
      void load()
        .then(probeFeed)
        .catch(() => {})
    },
  )

  async function rollBack() {
    busy.value = true
    error.value = ""
    try {
      const result = await appUpdateAPI.rollback()
      if (!result.ok) {
        error.value = result.error || t("software.rollbackFailed")
        return
      }
      await Promise.all([load(), node.refresh()])
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.rollbackFailed"))
    } finally {
      busy.value = false
    }
  }

  onMounted(async () => {
    await load()
    if ((!managed.value && !state.package) || form.updateMode === "manual") return
    try {
      await probeFeed()
    } catch (err) {
      error.value = apiErrorDetail(err, t("software.checkFailed"))
    }
  })

  useServerChanged(["settings"], () => busy.value || load())

  return {
    form,
    state,
    probe,
    busy,
    loaded,
    error,
    progress,
    managed,
    known,
    channel,
    target,
    previous,
    canRollback,
    status,
    returns,
    checkedAt,
    save,
    checkNow,
    set,
    edit,
    startUpdate,
    rollBack,
  }
}
