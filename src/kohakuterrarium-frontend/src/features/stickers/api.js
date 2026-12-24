/** The stickers of the server over HTTP. */

import api from "@/platform/api/api"

const data = async (request) => (await request).data

/** Where the page finds the picture of a sticker, `pack/name`. */
export const stickerPicture = (key) =>
  `/api/stickers/${key.split("/").map(encodeURIComponent).join("/")}`

export const stickersAPI = {
  /** `{packs, stickers, offer}` */
  list: () => data(api.get("/stickers")),
  /** Gets KT's own pack; answers with the new list. */
  download: () => data(api.post("/stickers/download", null, { timeout: 0 })),
  /** The key of the sticker for each of `words`, null where none fits. */
  match: (look, words) => data(api.post("/stickers/match", { look, words })),
}
