/** Letting a creature become two, and taking the second one back, over HTTP. */

import api from "@/platform/api/api"

const at = (sessionId, creatureId, what) => {
  const [session, creature] = [sessionId, creatureId].map(encodeURIComponent)
  return `/sessions/${session}/creatures/${creature}/${what}`
}

export const buddingAPI = {
  /** `{cannot, name, folder, same_folder}`: why it cannot, else what the bud would get. */
  before: async (sessionId, creatureId) => (await api.get(at(sessionId, creatureId, "bud"))).data,
  /** `{creature_id, session_id, name, folder, branch, carried, left}`; a copy of a large project takes its time. */
  make: async (sessionId, creatureId, asked) =>
    (await api.post(at(sessionId, creatureId, "bud"), asked, { timeout: 0 })).data,
  /** `{creature_id, name}` of the creature that gets what the bud learned. */
  giveBack: async (sessionId, creatureId) =>
    (await api.post(at(sessionId, creatureId, "give-back"), {}, { timeout: 0 })).data,
}
