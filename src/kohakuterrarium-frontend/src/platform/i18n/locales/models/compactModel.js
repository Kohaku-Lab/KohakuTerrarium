// Texts of the settings of compactions, in Settings and in Studio.
export default {
  en: {
    "modelChoice.another": "Another model",
    "compactModel.title": "Model for compaction",
    "compactModel.hint":
      "Writes the summary when a conversation gets long, for example a cheaper model; openrouter/deepseek-v4.1-flash-1214 did well in our trial. If it fails, the creature's own model does it.",
    "compactModel.own": "The creature's own model",
    "compactModel.asInSettings": "As in Settings",
    "compactModel.saved": "Compactions use {model} from now on",
    "compactModel.savedOwn": "Compactions use the creature's own model from now on",
    "compactIdle.title": "Compact while idle",
    "compactIdle.hint":
      "Summarizes a long conversation once when nobody has written for a while, shortly before the provider's cache of it runs out, so that coming back costs less. Only when that is cheaper. Works where the provider says how long its cache lasts: Claude at Anthropic or OpenRouter, GPT-5.6 and later with an API key. As after every compaction, details may be lost.",
    "compactIdle.from": "from tokens",
    "compactIdle.creatureHint":
      "From this many tokens on, shortly before the provider's cache runs out. 0 = never, empty = as in Settings.",
  },
  "zh-TW": {
    "modelChoice.another": "另選模型",
    "compactModel.title": "壓縮用的模型",
    "compactModel.hint":
      "對話變長時由它撰寫摘要，例如選一個比較便宜的模型；我們試過 openrouter/deepseek-v4.1-flash-1214，效果不錯。它失敗時，改用生物自己的模型。",
    "compactModel.own": "生物自己的模型",
    "compactModel.asInSettings": "依照設定",
    "compactModel.saved": "之後的壓縮會使用 {model}",
    "compactModel.savedOwn": "之後的壓縮會使用生物自己的模型",
    "compactIdle.title": "閒置時壓縮",
    "compactIdle.hint":
      "長對話一段時間沒人說話時，在供應商的快取到期前做一次摘要，回來繼續時比較省。只在真的比較省時才做。適用於供應商說明了快取保留多久的模型：Anthropic 或 OpenRouter 的 Claude、使用 API 金鑰的 GPT-5.6 及之後的模型。和每次壓縮一樣，可能會少掉一些細節。",
    "compactIdle.from": "起始 token 數",
    "compactIdle.creatureHint":
      "從這個 Token 數起，在供應商的快取到期前壓縮。0 = 從不，留空 = 依照設定。",
  },
  "zh-CN": {
    "modelChoice.another": "另选模型",
    "compactModel.title": "压缩用的模型",
    "compactModel.hint":
      "上下文变长时由它撰写摘要，例如选一个比较便宜的模型；我们试过 openrouter/deepseek-v4.1-flash-1214，效果不错。它失败时，改用生物自己的模型。",
    "compactModel.own": "生物自己的模型",
    "compactModel.asInSettings": "按照设置",
    "compactModel.saved": "之后的压缩会使用 {model}",
    "compactModel.savedOwn": "之后的压缩会使用生物自己的模型",
    "compactIdle.title": "闲置时压缩",
    "compactIdle.hint":
      "上下文很长、又一段时间没人说话时，在供应商的缓存到期前做一次摘要，回来继续时比较省。只在真的比较省时才做。适用于供应商说明了缓存保留多久的模型：Anthropic 或 OpenRouter 的 Claude、使用 API 密钥的 GPT-5.6 及之后的模型。和每次压缩一样，可能会少掉一些细节。",
    "compactIdle.from": "起始 token 数",
    "compactIdle.creatureHint":
      "从这个 Token 数起，在供应商的缓存到期前压缩。0 = 从不，留空 = 按照设置。",
  },
  ja: {
    "modelChoice.another": "別のモデル",
    "compactModel.title": "圧縮に使うモデル",
    "compactModel.hint":
      "会話が長くなったときに要約を書くモデルです。安価なモデルも選べます。試した中では openrouter/deepseek-v4.1-flash-1214 が良好でした。失敗したときはクリーチャー自身のモデルが書きます。",
    "compactModel.own": "クリーチャー自身のモデル",
    "compactModel.asInSettings": "設定に従う",
    "compactModel.saved": "今後の圧縮には {model} を使います",
    "compactModel.savedOwn": "今後の圧縮にはクリーチャー自身のモデルを使います",
    "compactIdle.title": "待機中に圧縮",
    "compactIdle.hint":
      "長い会話にしばらく書き込みがないとき、プロバイダーのキャッシュが切れる直前に一度だけ要約し、戻ったときの費用を抑えます。安くなる場合だけ行います。キャッシュの期間が示されている場合に働きます：Anthropic か OpenRouter の Claude、API キーで使う GPT-5.6 以降。ほかの圧縮と同じく、細部が失われることがあります。",
    "compactIdle.from": "開始トークン数",
    "compactIdle.creatureHint":
      "このトークン数から、プロバイダーのキャッシュが切れる直前に圧縮します。0 = しない、空欄 = 設定に従う。",
  },
  ko: {
    "modelChoice.another": "다른 모델",
    "compactModel.title": "압축에 쓰는 모델",
    "compactModel.hint":
      "대화가 길어지면 요약을 쓰는 모델입니다. 더 저렴한 모델을 고를 수 있으며, 시험해 본 openrouter/deepseek-v4.1-flash-1214는 결과가 좋았습니다. 실패하면 크리처 자신의 모델이 씁니다.",
    "compactModel.own": "크리처 자신의 모델",
    "compactModel.asInSettings": "설정을 따름",
    "compactModel.saved": "이제부터 압축에 {model} 모델을 사용합니다",
    "compactModel.savedOwn": "이제부터 압축에 크리처 자신의 모델을 사용합니다",
    "compactIdle.title": "대기 중에 압축",
    "compactIdle.hint":
      "긴 대화에 한동안 아무도 쓰지 않으면 제공자의 캐시가 만료되기 직전에 한 번 요약해, 돌아왔을 때 비용을 줄입니다. 더 저렴할 때만 합니다. 캐시 유지 시간이 알려진 경우에 작동합니다: Anthropic 또는 OpenRouter의 Claude, API 키로 쓰는 GPT-5.6 이후 모델. 모든 압축과 마찬가지로 세부 내용이 사라질 수 있습니다.",
    "compactIdle.from": "시작 토큰 수",
    "compactIdle.creatureHint":
      "이 토큰 수부터 제공자의 캐시가 만료되기 직전에 압축합니다. 0 = 안 함, 비우면 설정을 따름.",
  },
  de: {
    "modelChoice.another": "Anderes Modell",
    "compactModel.title": "Modell für die Verdichtung",
    "compactModel.hint":
      "Schreibt die Zusammenfassung, wenn ein Gespräch lang wird, zum Beispiel ein günstigeres Modell; openrouter/deepseek-v4.1-flash-1214 hat sich in unserem Versuch bewährt. Schlägt es fehl, übernimmt das Modell der Kreatur.",
    "compactModel.own": "Das Modell der Kreatur",
    "compactModel.asInSettings": "Wie in den Einstellungen",
    "compactModel.saved": "Verdichtungen nutzen ab jetzt {model}",
    "compactModel.savedOwn": "Verdichtungen nutzen ab jetzt das Modell der Kreatur",
    "compactIdle.title": "Im Leerlauf verdichten",
    "compactIdle.hint":
      "Fasst ein langes Gespräch einmal zusammen, wenn eine Weile niemand geschrieben hat, kurz bevor der Cache des Anbieters abläuft; das Zurückkommen kostet dann weniger. Nur wenn es billiger ist. Geht, wo der Anbieter sagt, wie lange sein Cache hält: Claude bei Anthropic oder OpenRouter, GPT-5.6 und neuer mit API-Schlüssel. Wie bei jeder Verdichtung können Einzelheiten verloren gehen.",
    "compactIdle.from": "ab Tokens",
    "compactIdle.creatureHint":
      "Ab so vielen Tokens, kurz bevor der Cache des Anbieters abläuft. 0 = nie, leer = wie in den Einstellungen.",
  },
}
