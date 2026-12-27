import { LANGUAGES } from "@/platform/i18n/languages"
import { browserLocale } from "@/platform/i18n/browserLocale"
import { bringFont } from "@/platform/i18n/chineseFont"
import { CHOSEN } from "@/platform/i18n/spoken"
import { loadLocale, localeReady } from "@/platform/i18n/locales"
import { editorLanguage } from "@/platform/desktop/vscode/editor"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

export const DEFAULT_LOCALE = "en"
export const SUPPORTED_LOCALES = LANGUAGES
export const LOCALE_DISPLAY_NAMES = {
  en: "English",
  "zh-TW": "繁體中文",
  "zh-CN": "简体中文",
  ja: "日本語",
  de: "Deutsch",
  ko: "한국어",
}
export const LOCALE_PREF_KEY = CHOSEN

function normalizeLocale(value) {
  if (typeof value !== "string") return DEFAULT_LOCALE
  const requested = value.trim().toLowerCase()
  if (!requested) return DEFAULT_LOCALE
  const exact = SUPPORTED_LOCALES.find((code) => code.toLowerCase() === requested)
  if (exact) return exact
  // Host languages arrive as BCP-47 tags (``zh-cn``, ``en-us``). Fall back to
  // the primary subtag so ``zh-cn`` selects the shared ``zh-CN`` dictionary.
  const primary = requested.split(/[-_]/)[0]
  return SUPPORTED_LOCALES.find((code) => code.toLowerCase() === primary) ?? DEFAULT_LOCALE
}

const preferred = () =>
  normalizeLocale(
    getHybridPrefSync(LOCALE_PREF_KEY, editorLanguage() || browserLocale() || DEFAULT_LOCALE),
  )

/** Load the texts of `locale`, and its font where the computer has no good one. */
function load(locale) {
  bringFont(locale)
  return loadLocale(locale).catch((err) => console.error("Failed to load the language:", err))
}

/** Load the language the user chose, so the first screen is drawn in it. */
export function loadPreferredLocale() {
  return load(preferred())
}

let latestSwitch = 0

export const useLocaleStore = defineStore("locale", {
  state: () => ({
    locale: preferred(),
  }),

  getters: {
    /** Convenience alias used by surfaces that don't want to know
     *  whether the field is called ``locale`` or ``current``. */
    current: (state) => state.locale,
    /** Human-readable display name for the current locale. */
    displayName: (state) => LOCALE_DISPLAY_NAMES[state.locale] ?? state.locale,
    /** Ordered list of supported locales — used by the cycle button
     *  AND by the Settings dropdown so they share the same source of
     *  truth. */
    supported: () => [...SUPPORTED_LOCALES],
  },

  actions: {
    setLocale(value) {
      const locale = normalizeLocale(value)
      setHybridPref(LOCALE_PREF_KEY, locale)
      return this._show(locale)
    },

    /** Rotate to the next supported locale. Invoked by the rail
     *  footer's tiny ``en``/``zh-TW``/... button. */
    cycle() {
      const idx = SUPPORTED_LOCALES.indexOf(this.locale)
      const next = SUPPORTED_LOCALES[(idx + 1) % SUPPORTED_LOCALES.length]
      this.setLocale(next)
    },

    /** Switch the screen to `locale`, once its texts are here. */
    _show(locale) {
      const switching = ++latestSwitch
      const show = () => {
        if (switching !== latestSwitch) return
        this.locale = locale
        this.apply()
      }
      if (localeReady(locale)) return show()
      return load(locale).then(show)
    },

    apply() {
      if (typeof document !== "undefined") {
        document.documentElement.lang = this.locale
      }
    },

    init() {
      return this._show(preferred())
    },
  },
})
