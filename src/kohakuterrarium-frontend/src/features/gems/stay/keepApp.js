/** Tells the desktop app whether a Gem lives in it: KT then goes on when its window closes. */

import { effectScope, watchEffect } from "vue"

import { useStays } from "@/features/gems/stay/stays"
import { setClosingQuestion } from "@/platform/desktop/hostBridge"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import "@/platform/i18n/gemsTexts"

/** Begin to tell it; returns the function that ends it. */
export function startKeepingApp() {
  const scope = effectScope(true)
  scope.run(() => {
    const locale = useLocaleStore()
    const shell = useShellSettings()
    const { lives, way } = useStays()
    watchEffect(() => {
      if (lives.value === null) return
      if (way.value === "window")
        void setClosingQuestion(lives.value ? translate(locale.locale, "gems.stay.askClose") : "")
      else if (way.value === "tray" && shell.settings.value.gemLives !== lives.value)
        void shell.patch({ gemLives: lives.value })
    })
  })
  return () => scope.stop()
}
