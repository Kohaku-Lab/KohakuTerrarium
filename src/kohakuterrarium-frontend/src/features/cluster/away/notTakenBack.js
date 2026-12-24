import { ElMessage } from "element-plus"

/** Say that a message the user took back is on its way all the same. */
export const sayNotTakenBack = (t) => ElMessage.error(t("machine.notTakenBack"))
