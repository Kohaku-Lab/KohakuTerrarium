import { computed } from "vue"

import { provideStickers } from "@/features/chat/markdown/stickers"
import { stickerPicture } from "@/features/stickers/api"
import {
  askMatch,
  loadStickers,
  marksFound,
  matchOf,
  picturesByToken,
  stickersHere,
} from "@/features/stickers/store"

/**
 * Lets the messages below the calling component show stickers. `gem()` is the Gems that
 * speaks here, null for any other creature: `{look}`. Its answers name a mood, and the
 * sticker for it is asked for.
 */
export function useStickerMarks(gem = () => null) {
  const known = computed(() => (stickersHere() ? picturesByToken.value : null))
  const speaker = computed(() => {
    const one = gem()
    return one ? one.look || "" : null
  })
  provideStickers({
    pictures: known,
    want: () => stickersHere() || loadStickers(),
    chooses: computed(() => speaker.value !== null),
    found: computed(marksFound),
    /** The address of the picture for `words`; "" while there is none. */
    chosen(words) {
      const key = matchOf(speaker.value, words)
      return key ? stickerPicture(key) : ""
    },
    choose: (words) => askMatch(speaker.value, words),
  })
}
