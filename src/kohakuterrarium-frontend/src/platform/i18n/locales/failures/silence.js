// Texts of a request that a service has taken and not begun to answer.
export default {
  en: {
    "silence.silent": "The service of {service} has the request and has not begun to answer",
    "silence.works": "The service of {service} is at work and has not begun to answer",
    "silence.thinks": "The model of {service} is thinking and has not begun to answer",
    "silence.again":
      "The service of {service} did not answer and is asked again, try {try} of {of}",
  },
  "zh-TW": {
    "silence.silent": "{service} 的服務收到了請求，還沒有開始回答",
    "silence.works": "{service} 的服務正在處理，還沒有開始回答",
    "silence.thinks": "{service} 的模型正在思考，還沒有開始回答",
    "silence.again": "{service} 的服務沒有回答，正在再問一次（第 {try} 次，最多 {of} 次）",
  },
  "zh-CN": {
    "silence.silent": "{service} 的服务收到了请求，还没有开始回答",
    "silence.works": "{service} 的服务正在处理，还没有开始回答",
    "silence.thinks": "{service} 的模型正在思考，还没有开始回答",
    "silence.again": "{service} 的服务没有回答，正在再问一次（第 {try} 次，最多 {of} 次）",
  },
  ja: {
    "silence.silent": "{service} のサービスはリクエストを受け取り、まだ答え始めていません",
    "silence.works": "{service} のサービスは処理中で、まだ答え始めていません",
    "silence.thinks": "{service} のモデルは考え中で、まだ答え始めていません",
    "silence.again":
      "{service} のサービスが答えなかったため、もう一度尋ねています（{of} 回中 {try} 回目）",
  },
  ko: {
    "silence.silent": "{service} 서비스가 요청을 받았고 아직 답을 시작하지 않았습니다",
    "silence.works": "{service} 서비스가 처리 중이며 아직 답을 시작하지 않았습니다",
    "silence.thinks": "{service} 모델이 생각하는 중이며 아직 답을 시작하지 않았습니다",
    "silence.again": "{service} 서비스가 답하지 않아 다시 묻고 있습니다({of}번 중 {try}번째)",
  },
  de: {
    "silence.silent":
      "Der Dienst von {service} hat die Anfrage und hat noch nicht zu antworten begonnen",
    "silence.works": "Der Dienst von {service} arbeitet und hat noch nicht zu antworten begonnen",
    "silence.thinks":
      "Das Modell von {service} denkt nach und hat noch nicht zu antworten begonnen",
    "silence.again":
      "Der Dienst von {service} hat nicht geantwortet und wird noch einmal gefragt, Versuch {try} von {of}",
  },
}
