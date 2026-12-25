/**
 * Applies an add plan (see addPlan.js) against a running session, step by
 * step, stopping at the first failure. Returns {done, createdId,
 * createdIds}. On failure throws {step, index, error, createdId, startedIn}; passing
 * `steps.slice(index)` and those two back resumes where it stopped. `startedIn` is the
 * session of a creature that started on another machine and has not joined yet.
 */

import api, { detached } from "@/platform/api/api"

import { NEW } from "./addPlan"

const enc = (v) => encodeURIComponent(v)

/** The HTTP calls the plan runner makes; injectable so tests run without a server. */
export const addApi = {
  async addChannel(sid, name, description) {
    const { data } = await api.post(`/sessions/topology/${enc(sid)}/channels`, {
      name,
      channel_type: "broadcast",
      description,
    })
    return data
  },
  async addCreature(sid, body) {
    const { data } = await detached.post(`/sessions/active/${enc(sid)}/creatures`, {
      ...body,
      watched: true,
    })
    return data
  },
  async startThere(body) {
    const { data } = await detached.post("/sessions/active/creature", {
      ...body,
      // it names the creature, not the session it joins
      name_suggested: true,
      watched: true,
    })
    return data
  },
  async join(sid, from, creature, channel, direction) {
    const { data } = await api.post(
      `/sessions/topology/${enc(sid)}/merge/${enc(from)}`,
      undefined,
      { params: { creature, channel, direction } },
    )
    return data
  },
  async addOutput(sid, from, to) {
    const { data } = await api.post(`/sessions/wiring/${enc(sid)}/creatures/${enc(from)}/outputs`, {
      to,
      with_content: true,
    })
    return data
  },
  async wire(sid, creature, channel, direction) {
    const { data } = await api.post(
      `/sessions/topology/${enc(sid)}/creatures/${enc(creature)}/wire`,
      {
        channel,
        direction,
      },
    )
    return data
  },
  async applyRecipe(sid, configPath) {
    const { data } = await detached.post(`/sessions/active/${enc(sid)}/recipes`, {
      config_path: configPath,
      watched: true,
    })
    return data
  },
}

export async function runAddPlan(
  sessionId,
  steps,
  client = addApi,
  { createdId: resumeId = null, startedIn: resumeIn = null } = {},
) {
  let createdId = resumeId
  let startedIn = resumeIn
  let createdIds = resumeId ? [resumeId] : []
  const who = (ref) => (ref === NEW ? createdId : ref)
  for (const [index, step] of steps.entries()) {
    try {
      switch (step.op) {
        case "addChannel":
          await client.addChannel(sessionId, step.name, step.description)
          break
        case "addCreature": {
          const res = await client.addCreature(sessionId, step.body)
          createdId = res?.creature_id || step.body.name
          createdIds = [createdId]
          break
        }
        case "startThere": {
          const res = await client.startThere(step.body)
          startedIn = res.session_id
          createdId = res.creatures[0].creature_id
          createdIds = [createdId]
          break
        }
        case "join":
          await client.join(sessionId, startedIn, who(step.creature), step.channel, step.direction)
          break
        case "wire":
          await client.wire(sessionId, who(step.creature), step.channel, step.direction)
          break
        case "addOutput":
          await client.addOutput(sessionId, who(step.from), who(step.to))
          break
        case "applyRecipe": {
          const res = await client.applyRecipe(sessionId, step.configPath)
          createdIds = res?.creature_ids || []
          break
        }
        default:
          throw new Error(`unknown step ${step.op}`)
      }
    } catch (error) {
      throw { step, index, error, createdId, startedIn }
    }
  }
  return { done: steps.length, createdId, createdIds }
}

export { apiErrorDetail as errorText } from "@/platform/api/apiErrors"
