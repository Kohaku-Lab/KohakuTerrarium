/** What the side bar says of the audit page; its other words come with Settings. */
export default {
  en: {
    "audit.fresh": ({ n }) =>
      `${n === 1 ? "1 thing was" : `${n} things were`} opened since you last looked`,
  },
  "zh-TW": {
    "audit.fresh": "上次看過之後，多開放了 {n} 項",
  },
  "zh-CN": {
    "audit.fresh": "上次查看之后，多开放了 {n} 项",
  },
  ja: {
    "audit.fresh": "前回見てから {n} 件が新しく開放されました",
  },
  ko: {
    "audit.fresh": "마지막으로 본 뒤 {n}개가 새로 열렸습니다",
  },
  de: {
    "audit.fresh": ({ n }) =>
      `${n === 1 ? "1 Punkt wurde" : `${n} Punkte wurden`} seit deinem letzten Besuch geöffnet`,
  },
}
