/** The Gems of this account over HTTP. */

import { zoneHere } from "@/state/gems/clock"
import api from "@/platform/api/api"

const one = (id, rest = "") => `/gems/${encodeURIComponent(id)}${rest}`
const placePath = (bot, place) =>
  `/chat/links/${encodeURIComponent(bot)}/places/${encodeURIComponent(place)}`
const data = async (request) => (await request).data

/** Where the page finds the picture of an emoji or sticker. */
export const symbolPicture = (id, key) =>
  `/api${one(id, "/chat/symbols/picture")}?key=${encodeURIComponent(key)}`

export const gemsAPI = {
  list: () => data(api.get("/gems")),
  options: () => data(api.get("/gems/options")),
  /** `{measured, rhythms: {day: {tokens, usd}}}`: about what a month uses with `model`, of a
      new one without `gem`; `usd` is null where it is not paid by use. */
  memoryModel: (params) => data(api.get("/gems/options/memory-model", { params })),
  month: (params) => data(api.get("/gems/options/month", { params })),
  get: (id) => data(api.get(one(id))),
  /** Its day follows the clock of this device. */
  create: (values) => data(api.post("/gems", { ...values, page_zone: zoneHere() })),
  change: (id, values) => data(api.patch(one(id), values)),
  remove: (id) => data(api.delete(one(id))),
  /** `{session_id, creature_id}` of the session to talk to it in. */
  open: (id) => data(api.post(one(id, "/open"))),
  wake: (id) => data(api.post(one(id, "/wake"))),
  /** Until tomorrow morning; `{end: true}` ends the rest. */
  rest: (id, values = {}) => data(api.post(one(id, "/rest"), values)),
  /** `{entries, more}`, newest first; `before` is the `seq` of the last one known. */
  diary: (id, params = {}) => data(api.get(one(id, "/diary"), { params })),
  /** `{days, tokens}` with its cost: its own session and those it started. */
  used: (id) => data(api.get(one(id, "/used"))),
  work: (id) => data(api.get(one(id, "/work"))),
  addWork: (id, values) => data(api.post(one(id, "/work"), values)),
  changeWork: (id, item, values) =>
    data(api.patch(one(id, `/work/${encodeURIComponent(item)}`), values)),
  removeWork: (id, item) => data(api.delete(one(id, `/work/${encodeURIComponent(item)}`))),
  results: (id) => data(api.get(one(id, "/results"))),
  /** `{apps, links}`: the chat apps to choose from, and the bots with their places. */
  chat: (id) => data(api.get(one(id, "/chat"))),
  /** `[{token, key}]`: the emoji and stickers of its chat apps, by their names in a text. */
  symbols: (id) => data(api.get(one(id, "/chat/symbols"))),
  /** `{app, token, language}`; answers with the row of the bot. */
  addBot: (id, values) => data(api.post(one(id, "/chat/links"), values)),
  checkBot: (id, bot) => data(api.post(one(id, `/chat/links/${encodeURIComponent(bot)}/check`))),
  removeBot: (id, bot) => data(api.delete(one(id, `/chat/links/${encodeURIComponent(bot)}`))),
  changePlace: (id, bot, place, values) => data(api.patch(one(id, placePath(bot, place)), values)),
  removePlace: (id, bot, place) => data(api.delete(one(id, placePath(bot, place)))),
  opened: (id, result) => data(api.post(one(id, `/results/${encodeURIComponent(result)}/opened`))),
}
