import { createApp } from "vue"
import { ElMessageBox } from "element-plus"
import { createPinia } from "pinia"
import { startDesktopContext } from "@/ext/host/work/desktopContext"
import { createRouter, createWebHistory } from "vue-router"
import App from "./App.vue"

import { startUiExtensions } from "@/ext/host/loader"
import { startMainNavigation } from "@/ext/host/mainNavigation"
import { registerHud } from "@/ext/hud"
import { overlayKeyFromSearch, startOverlayWindows } from "@/ext/overlay/overlayWindows"
import { installSharedModules } from "@/ext/host/shared"
import { initializeAttentionPrefs } from "@/state/attention/attentionPrefs"
import { ADDRESSES, isRetired } from "@/platform/navigation/addresses"
import { useAuthStore } from "@/platform/hosts/auth"
import { installChatLabels } from "@/features/markdown/chatLabels"
import { meetBrowser } from "@/platform/i18n/browserLocale"
import { loadPreferredLocale, useLocaleStore } from "@/platform/i18n/locale"
import { loadLaterTexts } from "@/platform/i18n/locales"
import { useI18n } from "@/platform/i18n/i18n"
import { takeInvitation } from "@/features/accounts/auth/invitation"
import { tabKindRegistry } from "@/state/tabs/tabKindRegistry"
import { useThemeStore } from "@/platform/prefs/theme"
import { registerViewWidgetRenderer } from "@/features/chat/widgets/view/register"
import { registerBuiltinTabKinds } from "@/features/shell/macro/registerBuiltins"
import { registerConnect } from "@/features/connect/register"
import { registerSetupSection } from "@/features/setup/section"
import { loadFirstScreen } from "@/features/shell/macro/lazyParts"
import { beginSidebar } from "@/state/sessions/sidebarStart"
import { takePlace } from "@/features/places/places"
import { closeQuestionsOnBack } from "@/platform/navigation/windowBack"
import { takeConnectLink } from "@/features/accounts/hosts/useConnectIntent"
import { restoredTabKind } from "@/state/tabs/useTabPersistence"
import { installExternalLinkGuard } from "@/platform/links/openLinks"
import { watchApp } from "@/platform/desktop/vscode/app"
import { watchAway } from "@/platform/desktop/vscode/away"
import { listenToEditor } from "@/platform/desktop/vscode/inbox"
import { watchVersions } from "@/platform/desktop/vscode/versions"
import { installDefaultContextMenuGuard } from "@/platform/desktop/defaultContextMenu"
import { installPictureMenu } from "@/features/pictures/pictureMenu"
import { installCutWords } from "@/design/dom/cutWords"
import { installElementLocale } from "@/platform/i18n/elementLocale"
import { afterFirstList, awaitFirstList } from "@/platform/pageVersion/firstList"
import { loadLaterIcons } from "@/platform/pageVersion/laterIcons"
import { loadView, prefetchViews } from "@/platform/pageVersion/lazyView"
import { watchPageVersion } from "@/platform/pageVersion/pageVersion"
import { watchTyping } from "@/platform/pageVersion/unsavedWork"
import { takeShow } from "@/platform/device/phoneApp"
import { savesToPhone } from "@/platform/device/phoneSaves"
import { installHeardParts } from "@/platform/device/heardParts"
import { installInStep } from "@/platform/device/inStep"
import { installLayers } from "@/platform/keyboard/focus/layers"
import { installRegions } from "@/platform/keyboard/focus/regions"
import { installInputMethodGuard } from "@/platform/keyboard/inputMethod"
import { watchKeys } from "@/platform/keyboard/send/realKeyboard"
import { installArrowKeys } from "@/platform/keyboard/keys/arrowKeys"
import { installOnePress } from "@/platform/keyboard/keys/onePress"
import { installPlainFields } from "@/platform/keyboard/plainFields"
import { popoutScopeFromSearch } from "@/features/shell/popout/popout"
import { returnPopoutWindow } from "@/platform/desktop/hostBridge"
import { ensureUIPrefsLoaded } from "@/platform/prefs/uiPrefs"

import "./fonts.css"
import "uno.css"
import "./style.css"
import "./print.css"
import "./design/surfaces.css"
import "./platform/theme/less-motion.css"
import "./platform/theme/forced-colors.css"

savesToPhone(window)
meetBrowser()
const invitation = takeInvitation()
takeConnectLink()
const place = takePlace()
const show = takeShow()

const router = createRouter({ history: createWebHistory(), routes: ADDRESSES })
router.beforeEach((to) => (isRetired(to.path) ? "/" : undefined))

async function bootstrap() {
  const overlayKey = overlayKeyFromSearch(location.search)
  const popoutScope = popoutScopeFromSearch(location.search)
  const secondary = Boolean(overlayKey || popoutScope)
  registerBuiltinTabKinds()
  registerConnect()
  registerSetupSection()
  // The tab this window opens on starts loading now, not once the shell is up.
  const opening = secondary
    ? null
    : loadView(tabKindRegistry.get(restoredTabKind())?.component).catch(() => {})
  // Bounded wait: prefs from the backend are nice-to-have at first
  // paint (theme/zoom without flash), but a slow or dead backend
  // must never block app mount. The fetch keeps running past the
  // timeout and fills the cache when it lands.
  const prefs = ensureUIPrefsLoaded({ timeoutMs: 2500 })
  const [root] = await Promise.all([
    overlayKey
      ? import("@/ext/overlay/OverlayWindowApp.vue")
      : popoutScope
        ? import("@/features/shell/popout/PopoutApp.vue")
        : { default: App },
    prefs,
    secondary && loadLaterIcons(),
    loadPreferredLocale(),
    secondary ? loadLaterTexts().catch(() => {}) : loadFirstScreen().catch(() => {}),
  ])
  // The preferences may name another language than this browser remembered.
  await loadPreferredLocale()
  initializeAttentionPrefs()

  const pinia = createPinia()
  const app = createApp(
    root.default,
    overlayKey ? { overlayKey } : popoutScope ? { scope: popoutScope } : { place, show },
  )

  app.use(pinia)
  useAuthStore().invitation = invitation
  if (!secondary) {
    awaitFirstList()
    beginSidebar()
  }
  installElementLocale(app)
  installChatLabels(app, (key) => useI18n().t(key))
  app.use(router)

  registerViewWidgetRenderer()
  registerHud()
  installSharedModules()

  if (secondary) {
    useThemeStore().init()
    useLocaleStore().init()
    installExternalLinkGuard()
  }
  watchKeys()
  installInputMethodGuard()
  installOnePress()
  installLayers()
  installRegions()
  installArrowKeys()
  installPlainFields()
  installHeardParts()
  installInStep()
  installPictureMenu()
  installDefaultContextMenuGuard()
  installCutWords()
  closeQuestionsOnBack(ElMessageBox)
  watchPageVersion()
  watchTyping()
  watchVersions()
  watchAway()
  watchApp()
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
  void afterFirstList().then(loadLaterIcons)
  listenToEditor()
  startUiExtensions()
  if (!secondary) {
    startMainNavigation()
    startOverlayWindows()
    prefetchViews(opening)
  }
}

bootstrap()
