import { raiseAPI } from "@/features/studio/store/api"

import { leaveForKeeper } from "./begun"

/** Make an empty creature, for the keeper to build what `wish` says; its name. */
export async function beginWith(wish, t) {
  const { name } = await raiseAPI.begin(wish.trim())
  if (wish.trim()) leaveForKeeper(name, t("raise.wish", { wish: wish.trim() }))
  return name
}
