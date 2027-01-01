import {
  ensureUIPrefsLoaded,
  getHybridPrefSync,
  readLocalPref,
  setHybridPref,
  writeLocalPref,
} from "@/platform/prefs/uiPrefs"
import { inEditor, watchEditorTheme } from "@/platform/desktop/vscode/editor"
import { setPageZoom } from "@/platform/device/pageZoom"
import { tellGround } from "@/platform/device/phoneApp"
import { paintTopEdge } from "@/platform/device/topEdge"

export const MIN_UI_ZOOM = 0.6
export const MAX_UI_ZOOM = 2
export const DEFAULT_DESKTOP_ZOOM = 1
export const DEFAULT_MOBILE_ZOOM = 1
export const DEFAULT_READING_SIZE = "default"
export const THEMES = ["light", "dark", "system"]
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
function chosenTheme() {
  const kept = inEditor() ? readLocalPref(EDITOR_THEME) : getHybridPrefSync("theme", "system")
  return THEMES.includes(kept) ? kept : "system"
}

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
    /** One of THEMES. */
    choice: chosenTheme(),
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
  }),

  getters: {
    /** Whether the size for a phone is the one in use here. */
    sizedForPhone: (state) => state._isMobile,
    uiZoom: (state) => (state._isMobile ? state.mobileZoom : state.desktopZoom),
  },

  actions: {
    /** Switch light / dark; from then on the choice is kept instead of the system's. */
    toggle() {
      this.choose(this.dark ? "light" : "dark")
    },

    /** Keep one of THEMES for this place. */
    choose(theme) {
      if (inEditor()) writeLocalPref(EDITOR_THEME, theme)
      else setHybridPref("theme", theme)
      this.applyChoice()
    },

    applyChoice() {
      this.choice = chosenTheme()
      this.dark = this.choice === "system" ? systemTheme().matches : this.choice === "dark"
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
      setPageZoom(
        clampZoom(this.uiZoom, this._isMobile ? DEFAULT_MOBILE_ZOOM : DEFAULT_DESKTOP_ZOOM),
      )
    },

    apply() {
      const root = document.documentElement
      root.classList.toggle("dark", this.dark)
      // The desktop app gives its window the theme chosen here.
      root.dataset.chosenTheme = this.choice
      // The browser paints its own bar, and the clock's line of a home-screen page, like the top bar.
      const ground = getComputedStyle(root).getPropertyValue("--v2-chrome").trim()
      const bar = document.querySelector('meta[name="theme-color"]')
      if (bar) bar.content = ground
      tellGround(ground)
      paintTopEdge()
    },

    /** Follow the system's setting, and what another window of this browser chooses. */
    followOthers() {
      const follow = () => this.applyChoice()
      systemTheme().addEventListener?.("change", follow)
      window.addEventListener("storage", (event) => {
        if (["theme", EDITOR_THEME].includes(event.key)) follow()
      })
    },

    /** Show what this browser keeps now: something else than this page changed it. */
    readAgain() {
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
      this.applyChoice()
      this.applyZoom()
      this.applyReadingSize()
    },

    init() {
      this.readAgain()
      this.followOthers()
      // What this device lost comes back with the preferences of the server.
      void ensureUIPrefsLoaded().then(() => this.readAgain())
    },
  },
})
