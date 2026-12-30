/** What is said and what is read: `llm/voice` of the server. */

import api from "@/platform/api/api"

export const voiceAPI = {
  /** Every model that writes speech down, the chosen one, and the user's own words. */
  async settings(options) {
    return (await api.get("/settings/voice", options)).data
  },
  async choose(model) {
    return (await api.put("/settings/voice", { model })).data
  },
  async saveWords(words) {
    return (await api.put("/settings/voice/words", { words })).data
  },
  async addModel(model) {
    return (await api.post("/settings/voice/models", model)).data
  },
  async removeModel(provider, model) {
    return (await api.delete("/settings/voice/models", { params: { provider, model } })).data
  },
  /** Keep the key of a service that KT offers for speech. */
  async addService(service, key) {
    return (await api.post("/settings/voice/services", { service, key })).data
  },
  /** The models for this computer, and how far a download is. */
  async local() {
    return (await api.get("/settings/voice/local")).data.local
  },
  async download(id) {
    return (await api.post(`/settings/voice/local/${encodeURIComponent(id)}`)).data.local
  },
  async stopDownload(id) {
    const at = `/settings/voice/local/${encodeURIComponent(id)}`
    return (await api.delete(at, { params: { stop: true } })).data.local
  },
  async deleteLocal(id) {
    return (await api.delete(`/settings/voice/local/${encodeURIComponent(id)}`)).data.local
  },
  /** The text of the WAV file `wav`; `names` may be said in it, and the branch of `folder`. */
  async hear(wav, { names = [], folder = "", language = "" } = {}, signal = undefined) {
    const line = `${JSON.stringify({ names, folder, language })}\n`
    const body = new Blob([line, wav])
    const headers = { "Content-Type": "application/octet-stream" }
    return (await api.post("/voice/hear", body, { headers, signal, timeout: 0 })).data
  },
  /** The voices that packages bring. */
  async voices() {
    return (await api.get("/voice/voices")).data.voices
  },
  /** `text` as a sound file, in the voice of a package. */
  async say(text, { voice, language = "" }, signal = undefined) {
    const asked = { responseType: "blob", signal, timeout: 0 }
    return (await api.post("/voice/say", { text, voice, language }, asked)).data
  },
}
