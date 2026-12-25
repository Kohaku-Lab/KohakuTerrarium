import {
  ensureUIPrefsLoaded,
  getHybridPrefSync,
  readLocalPref,
  setHybridPref,
  writeLocalPref,
} from "@/platform/prefs/uiPrefs"
import { inEditor, watchEditorTheme } from "@/platform/desktop/vscode/editor"
import { tellGround } from "@/platform/device/phoneApp"

export const MIN_UI_ZOOM = 0.6
export const MAX_UI_ZOOM = 2
export const DEFAULT_DESKTOP_ZOOM = 1
export const DEFAULT_MOBILE_ZOOM = 1
export const DEFAULT_READING_SIZE = "default"
const THEMES = ["light", "dark"]
// Inside VS Code the page looks as VS Code does until it is switched there.
const EDITOR_THEME = "kt.vscode.theme"
export const READING_SIZES = ["smaller", DEFAULT_READING_SIZE, "larger"]
// Stored values of an earlier scale, whose "large" is today's default.
const LEGACY_READING_SIZES = { large: DEFAULT_READING_SIZE }

function normalizeReadingSize(value) {
  const size = LEGACY_READING_SIZES[value] ?? value
  return READING_SIZES.includes(size) ? size : DEFAULT_READING_SIZE
}

/** "light" or "dark" as chosen for this place, or "system". */
const chosenTheme = () =>
  (inEditor() ? readLocalPref(EDITOR_THEME) : getHybridPrefSync("theme", "system")) || "system"

/** The light / dark setting around the page: `{matches, addEventListener}`. */
const systemTheme = () =>
  inEditor() ? watchEditorTheme() : window.matchMedia("(prefers-color-scheme: dark)")

function clampZoom(value, fallback) {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) return fallback
  return Math.round(Math.max(MIN_UI_ZOOM, Math.min(MAX_UI_ZOOM, parsed)) * 100) / 100
}

export const useThemeStore = defineStore("theme", {
  state: () => ({
    dark: chosenTheme() === "dark",
    desktopZoom: clampZoom(
      getHybridPrefSync("kt-desktop-zoom", DEFAULT_DESKTOP_ZOOM),
      DEFAULT_DESKTOP_ZOOM,
    ),
    mobileZoom: clampZoom(
      getHybridPrefSync("kt-mobile-zoom", DEFAULT_MOBILE_ZOOM),
      DEFAULT_MOBILE_ZOOM,
    ),
    readingSize: normalizeReadingSize(getHybridPrefSync("kt-reading-size", DEFAULT_READING_SIZE)),
    _isMobile: false,
    _readingSizeChanged: false,
  }),

  getters: {
    uiZoom: (state) => (state._isMobile ? state.mobileZoom : state.desktopZoom),
  },

  actions: {
    /** Switch light / dark; from then on the choice is kept instead of the system's. A phone keeps its own. */
    toggle() {
      this.dark = !this.dark
      const theme = this.dark ? "dark" : "light"
      if (inEditor()) writeLocalPref(EDITOR_THEME, theme)
      else if (this._isMobile) writeLocalPref("theme", theme)
      else setHybridPref("theme", theme)
      this.apply()
    },

    setMobileMode(isMobile) {
      this._isMobile = isMobile
      this.applyZoom()
    },

    setDesktopZoom(value) {
      this.desktopZoom = clampZoom(value, DEFAULT_DESKTOP_ZOOM)
      setHybridPref("kt-desktop-zoom", this.desktopZoom)
      this.applyZoom()
    },

    setMobileZoom(value) {
      this.mobileZoom = clampZoom(value, DEFAULT_MOBILE_ZOOM)
      setHybridPref("kt-mobile-zoom", this.mobileZoom)
      this.applyZoom()
    },

    setZoom(value) {
      if (this._isMobile) {
        this.setMobileZoom(value)
      } else {
        this.setDesktopZoom(value)
      }
    },

    setReadingSize(value) {
      this._readingSizeChanged = true
      this.readingSize = normalizeReadingSize(value)
      setHybridPref("kt-reading-size", this.readingSize)
      this.applyReadingSize()
    },

    applyReadingSize() {
      const el = document.documentElement
      if (!el) return
      el.dataset.readingSize = normalizeReadingSize(this.readingSize)
    },

    applyZoom() {
      // Apply zoom to ``<html>`` (documentElement), NOT ``#app``.  Vue
      // ``<Teleport to="body">`` (rail drawer, host-picker modal) and
      // every Element Plus dialog / drawer / popover / select dropdown
      // mount as direct children of ``<body>`` — i.e. OUTSIDE #app.
      // Scoping zoom to #app left those teleported surfaces at 1.0×
      // while the rest of the UI scaled, producing the "navbar super
      // small / dropdown overflows on mobile" mismatch the user sees
      // every time they tune the zoom preference.  Setting zoom on
      // ``<html>`` covers everything inside the document, including
      // teleported content.
      const el = document.documentElement
      if (!el) return
      const z = clampZoom(this.uiZoom, this._isMobile ? DEFAULT_MOBILE_ZOOM : DEFAULT_DESKTOP_ZOOM)
      el.style.zoom = z === 1.0 ? "" : String(z)
    },

    apply() {
      const root = document.documentElement
      root.classList.toggle("dark", this.dark)
      // The browser paints its own bar, and the clock's line of a home-screen page, like the top bar.
      const ground = getComputedStyle(root).getPropertyValue("--v2-chrome").trim()
      const bar = document.querySelector('meta[name="theme-color"]')
      if (bar) bar.content = ground
      tellGround(ground)
    },

    /** Take the system's light / dark setting until the user has chosen one. */
    followSystem() {
      const system = systemTheme()
      const follow = () => {
        if (THEMES.includes(chosenTheme())) return
        this.dark = system.matches
        this.apply()
      }
      follow()
      system.addEventListener?.("change", follow)
    },

    /** Show what this browser keeps now: something else than this page changed it. */
    readAgain() {
      const chosen = chosenTheme()
      this.dark = THEMES.includes(chosen) ? chosen === "dark" : systemTheme().matches
      this.desktopZoom = clampZoom(
        getHybridPrefSync("kt-desktop-zoom", DEFAULT_DESKTOP_ZOOM),
        DEFAULT_DESKTOP_ZOOM,
      )
      this.mobileZoom = clampZoom(
        getHybridPrefSync("kt-mobile-zoom", DEFAULT_MOBILE_ZOOM),
        DEFAULT_MOBILE_ZOOM,
      )
      this.readingSize = normalizeReadingSize(
        getHybridPrefSync("kt-reading-size", DEFAULT_READING_SIZE),
      )
      this.apply()
      this.applyZoom()
      this.applyReadingSize()
    },

    init() {
      this.dark = chosenTheme() === "dark"
      this.desktopZoom = clampZoom(
        getHybridPrefSync("kt-desktop-zoom", DEFAULT_DESKTOP_ZOOM),
        DEFAULT_DESKTOP_ZOOM,
      )
      this.mobileZoom = clampZoom(
        getHybridPrefSync("kt-mobile-zoom", DEFAULT_MOBILE_ZOOM),
        DEFAULT_MOBILE_ZOOM,
      )
      const localReadingSize = readLocalPref("kt-reading-size")
      this.readingSize = normalizeReadingSize(
        getHybridPrefSync("kt-reading-size", DEFAULT_READING_SIZE),
      )
      this._readingSizeChanged = false
      setHybridPref("kt-desktop-zoom", this.desktopZoom)
      setHybridPref("kt-mobile-zoom", this.mobileZoom)
      if (localReadingSize != null) {
        setHybridPref("kt-reading-size", this.readingSize)
      } else {
        void ensureUIPrefsLoaded().then(() => {
          if (this._readingSizeChanged) return
          const loadedReadingSize = getHybridPrefSync("kt-reading-size", null)
          if (loadedReadingSize == null) return
          this.readingSize = normalizeReadingSize(loadedReadingSize)
          if (this.readingSize !== loadedReadingSize) {
            setHybridPref("kt-reading-size", this.readingSize)
          }
          this.applyReadingSize()
        })
      }
      this.apply()
      this.followSystem()
      this.applyZoom()
      this.applyReadingSize()
    },
  },
})
