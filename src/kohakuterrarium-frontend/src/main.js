import { createApp } from "vue"
import { ElDialog, ElDrawer, ElMessageBox } from "element-plus"
import { createPinia } from "pinia"
import { startDesktopContext } from "@/ext/desktopContext"
import { createRouter, createWebHistory } from "vue-router"
import { routes } from "vue-router/auto-routes"
import App from "./App.vue"

import { startUiExtensions } from "@/ext/loader"
import { startMainNavigation } from "@/ext/mainNavigation"
import { registerHud } from "@/ext/hud"
import { overlayKeyFromSearch, startOverlayWindows } from "@/ext/overlayWindows"
import { installSharedModules } from "@/ext/shared"
import { initializeAttentionPrefs } from "@/stores/attentionPrefs"
import { useAuthStore } from "@/stores/auth"
import { registerBuiltinPanels } from "@/stores/layoutPanels"
import { installChatLabels } from "@/public/chat/chatLabels"
import { loadPreferredLocale, useLocaleStore } from "@/stores/locale"
import { useI18n } from "@/utils/i18n"
import { takeInvitation } from "@/utils/invitation"
import { tabKindRegistry } from "@/stores/tabKindRegistry"
import { useThemeStore } from "@/stores/theme"
import { registerViewWidgetRenderer } from "@/components/chat/widgets/view/register"
import { registerBuiltinTabKinds } from "@/components/shell/registerBuiltins"
import { loadFirstTouchScreen } from "@/components/shell/touch/lazyParts"
import { closeDialogsOnBack, closeQuestionsOnBack } from "@/nav/windowBack"
import { restoredTabKind } from "@/composables/useTabPersistence"
import { installExternalLinkGuard } from "@/utils/externalLinks"
import { installDefaultContextMenuGuard } from "@/utils/defaultContextMenu"
import { installElementLocale } from "@/utils/elementLocale"
import { loadView, prefetchViews } from "@/utils/lazyView"
import { watchPageVersion } from "@/utils/pageVersion/pageVersion"
import { watchTyping } from "@/utils/pageVersion/unsavedWork"
import { popoutScopeFromSearch } from "@/utils/popout"
import { returnPopoutWindow } from "@/utils/hostBridge"
import { ensureUIPrefsLoaded } from "@/utils/uiPrefs"

import "./fonts.css"
import "element-plus/es/components/message/style/css"
import "element-plus/es/components/message-box/style/css"
import "element-plus/es/components/notification/style/css"
// kt.ui widgets import these components directly, so the resolver adds no styles for them.
import "element-plus/es/components/button/style/css"
import "element-plus/es/components/checkbox/style/css"
import "element-plus/es/components/date-picker/style/css"
import "element-plus/es/components/input/style/css"
import "element-plus/es/components/input-number/style/css"
import "element-plus/es/components/option/style/css"
import "element-plus/es/components/radio/style/css"
import "element-plus/es/components/radio-group/style/css"
import "element-plus/es/components/select/style/css"
import "element-plus/es/components/slider/style/css"
import "element-plus/es/components/switch/style/css"
import "element-plus/es/components/tab-pane/style/css"
import "element-plus/es/components/tabs/style/css"
import "uno.css"
import "./style.css"
import "./print.css"
import "./components/session-v2/surfaces.css"

const invitation = takeInvitation()

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Backward-compat guard for bookmarks to retired URLs. v1's NavRail
// page-per-route tree (`/instances/<id>`, `/sessions`, `/settings`,
// `/registry`, `/studio/*`, `/new`) and the `/mobile/*` mobile page
// tree are gone — anyone hitting those gets quietly sent to "/" so
// MacroShell can take over and restore tabs from persistence.
const RETIRED_PREFIXES = [
  "/mobile",
  "/instances",
  "/sessions",
  "/settings",
  "/registry",
  "/studio",
  "/new",
]
router.beforeEach((to) => {
  if (RETIRED_PREFIXES.some((p) => to.path === p || to.path.startsWith(p + "/"))) {
    return "/"
  }
  return undefined
})

async function bootstrap() {
  const overlayKey = overlayKeyFromSearch(location.search)
  const popoutScope = popoutScopeFromSearch(location.search)
  const secondary = Boolean(overlayKey || popoutScope)
  registerBuiltinTabKinds()
  // The tab this window opens on starts loading now, not once the shell is up.
  if (!secondary) loadView(tabKindRegistry.get(restoredTabKind())?.component).catch(() => {})
  // Bounded wait: prefs from the backend are nice-to-have at first
  // paint (theme/zoom without flash), but a slow or dead backend
  // must never block app mount. The fetch keeps running past the
  // timeout and fills the cache when it lands.
  const prefs = ensureUIPrefsLoaded({ timeoutMs: 2500 })
  const [root] = await Promise.all([
    overlayKey
      ? import("@/ext/OverlayWindowApp.vue")
      : popoutScope
        ? import("@/components/shell/PopoutApp.vue")
        : { default: App },
    prefs,
    loadPreferredLocale(),
    secondary ? null : loadFirstTouchScreen().catch(() => {}),
  ])
  // The preferences may name another language than this browser remembered.
  await loadPreferredLocale()
  initializeAttentionPrefs()

  const pinia = createPinia()
  const app = createApp(
    root.default,
    overlayKey ? { overlayKey } : popoutScope ? { scope: popoutScope } : undefined,
  )

  app.use(pinia)
  useAuthStore().invitation = invitation
  installElementLocale(app)
  installChatLabels(app, (key) => useI18n().t(key))
  app.use(router)

  registerBuiltinPanels()
  registerViewWidgetRenderer()
  registerHud()
  installSharedModules()

  if (secondary) {
    useThemeStore().init()
    useLocaleStore().init()
    installExternalLinkGuard()
  }
  installDefaultContextMenuGuard()
  closeQuestionsOnBack(ElMessageBox)
  for (const component of [ElDialog, ElDrawer]) closeDialogsOnBack(component)
  watchPageVersion()
  watchTyping()
  const contextReady = await startDesktopContext(
    overlayKey ? "overlay" : popoutScope ? "popout" : "main",
    () => {
      app.unmount()
      void returnPopoutWindow()
    },
  )
  if (contextReady === false) {
    void returnPopoutWindow()
    return
  }
  app.mount("#app")
  startUiExtensions()
  if (!secondary) {
    startMainNavigation()
    startOverlayWindows()
    prefetchViews()
  }
}

bootstrap()
