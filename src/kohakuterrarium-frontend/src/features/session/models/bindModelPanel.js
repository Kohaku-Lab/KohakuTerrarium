import { computed, watch } from "vue"

import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useForNewCreatures } from "@/features/models/choice/forNewCreatures"
import { accessOf } from "@/features/models/inventory/modelAccess"
import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { useCreatureKeys } from "@/features/models/keys/useCreatureKeys"
import { usePictures } from "@/features/models/pictures/usePictures"
import { provideModelSwitcherContext } from "@/features/models/switcher/modelSwitcherContext"
import { contextOfCreature, modelOfCreature } from "@/features/session/model/phone/phoneModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { switchCreatureModel } from "@/features/session/phone/switchCreatureModel"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Bind the model panel below this component to the creature whose conversation `tab()` is; it is
 * disabled for a channel. `onOpenRequest` subscribes to what opens it from elsewhere.
 */
export function bindModelPanel({ tab, onOpenRequest = () => () => {} }) {
  const { t } = useI18n()
  const session = useSessionV2()
  const { chat, instance, sessionId } = session
  const hosts = useHostsStore()

  const name = computed(() =>
    tab() && !tab().startsWith("ch:") ? creatureNameFor(tab(), chat._rootSourceName) : "",
  )
  const creature = computed(
    () => (instance.value?.creatures || []).find((c) => c.name === name.value) || null,
  )
  const target = () => (creature.value ? name.value : "")
  const currentModel = computed(() => modelOfCreature(instance.value, chat, name.value))
  const context = computed(() => contextOfCreature(instance.value, chat, name.value))

  async function switchModel({ selector }) {
    if (!sessionId.value || !creature.value) throw Error("Open a creature's chat first")
    return switchCreatureModel(session, name.value, selector)
  }

  provideModelSwitcherContext({
    instance,
    isTerrarium: computed(() => false),
    targetOptions: computed(() => []),
    selectedTarget: computed(() => target() || null),
    currentModel,
    noModel: computed(() => (chat.machineAwayAt?.(tab()) ? t("switcher.awayModel") : "")),
    currentMaxContext: computed(() => context.value.limit),
    keptLength: computed(() => context.value.length),
    currentContextWindow: computed(() => context.value.contextWindow),
    modelAccess: computed(() => accessOf(creature.value)),
    selectTarget: () => {},
    switchModel,
    pictures: usePictures(() => sessionId.value, target),
    keys: useCreatureKeys(
      () => sessionId.value,
      target,
      () => currentModel.value,
    ),
    forNew: useForNewCreatures,
    inventory: useModelInventory(),
    onHostChange: (callback) => watch(() => hosts.activeHostId, callback),
    onOpenRequest,
  })
}
