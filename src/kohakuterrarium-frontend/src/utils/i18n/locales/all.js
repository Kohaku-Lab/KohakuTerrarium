/** Every language at once, for hosts that ship one file and for tests. */

import { addLocale } from "./index"
import de from "./de"
import ja from "./ja"
import ko from "./ko"
import zhCN from "./zh-CN"
import zhTW from "./zh-TW"

addLocale("de", de)
addLocale("ja", ja)
addLocale("ko", ko)
addLocale("zh-CN", zhCN)
addLocale("zh-TW", zhTW)
