/** Texts for one's own account beside others: logins and whom to ask. */
export default {
  en: {
    "accountLogins.title": "Where you are logged in",
    "accountLogins.hint": "End what you do not know, or a device you no longer have.",
    "accountLogins.here": "This one",
    "accountLogins.end": "End",
    "accountLogins.endNamed": "End: {name}",
    "accountLogins.ended": "This login has ended.",
    "accountLogins.unknown": "Unknown device",
    "accountLogins.program": "{name} (KT on another address or an app)",
    "accountLogins.used": "Last used {time}",
    "accountLogins.password":
      "A new password ends every other login with a browser. API tokens and apps stay until you end them.",
    "accountLogins.passwordDone": ({ n }) =>
      n
        ? `Password changed. ${n} ${n === 1 ? "other login has" : "other logins have"} ended.`
        : "Password changed. You were not logged in anywhere else.",
    "accountLogins.passwordLeft": ({ n }) =>
      `${n} ${n === 1 ? "app or API token still gets" : "apps and API tokens still get"} in. End below what you do not want.`,
    "accountLogins.drafts":
      "What you typed and did not send is removed from this browser when you log out.",
    "contact.title": "Whom to ask",
    "contact.hint":
      "One line in your words, such as a name and how to reach them. It stands on the login page, and wherever KT says that an administrator is needed. Everybody who opens the page can read it.",
    "contact.placeholder": "For example: Ann, ann@example.com",
    "contact.saved": "Saved.",
  },
  "zh-TW": {
    "accountLogins.title": "你在哪些地方登入",
    "accountLogins.hint": "不認得的，或已經不在你手上的裝置，在這裡結束登入。",
    "accountLogins.here": "就是這裡",
    "accountLogins.end": "結束",
    "accountLogins.endNamed": "結束：{name}",
    "accountLogins.ended": "這個登入已經結束。",
    "accountLogins.unknown": "不明裝置",
    "accountLogins.program": "{name}（從別的網址或 App 使用 KT）",
    "accountLogins.used": "上次使用：{time}",
    "accountLogins.password":
      "換密碼後，其他瀏覽器都會被登出。API token 和 App 會保留，直到你結束它們。",
    "accountLogins.passwordDone": ({ n }) =>
      n ? `已變更密碼，並結束了另外 ${n} 個登入。` : "已變更密碼。你沒有在其他地方登入。",
    "accountLogins.passwordLeft": ({ n }) =>
      `還有 ${n} 個 App 或 API token 能連進來。不要的話在下面結束。`,
    "accountLogins.drafts": "登出時，你打了但沒有送出的內容會從這個瀏覽器移除。",
    "contact.title": "可以問誰",
    "contact.hint":
      "用你自己的話寫一行，例如名字和聯絡方式。它會出現在登入頁，以及 KT 說需要管理員的地方。打開頁面的人都看得到。",
    "contact.placeholder": "例如：Ann，ann@example.com",
    "contact.saved": "已儲存。",
  },
  "zh-CN": {
    "accountLogins.title": "你在哪些地方登录",
    "accountLogins.hint": "不认识的，或已经不在你手上的设备，在这里结束登录。",
    "accountLogins.here": "就是这里",
    "accountLogins.end": "结束",
    "accountLogins.endNamed": "结束：{name}",
    "accountLogins.ended": "这个登录已经结束。",
    "accountLogins.unknown": "未知设备",
    "accountLogins.program": "{name}（从别的地址或 app 使用 KT）",
    "accountLogins.used": "上次使用：{time}",
    "accountLogins.password":
      "换新密码会结束其他所有浏览器的登录。API 令牌和 app 会保留，直到你结束它们。",
    "accountLogins.passwordDone": ({ n }) =>
      n ? `已更改密码，并结束了另外 ${n} 个登录。` : "已更改密码。你没有在其他地方登录。",
    "accountLogins.passwordLeft": ({ n }) =>
      `还有 ${n} 个 app 或 API 令牌可以进来。不要的，请在下面结束。`,
    "accountLogins.drafts": "退出登录时，你输入但没有发送的内容会从这个浏览器移除。",
    "contact.title": "可以问谁",
    "contact.hint":
      "用你自己的话写一行，例如名字和联系方式。它会出现在登录页，以及 KT 说需要管理员的地方。打开页面的人都看得到。",
    "contact.placeholder": "例如：Ann，ann@example.com",
    "contact.saved": "已保存。",
  },
  ja: {
    "accountLogins.title": "ログインしている場所",
    "accountLogins.hint": "見覚えのないものや、もう手元にないデバイスはここで終了できます。",
    "accountLogins.here": "いまここ",
    "accountLogins.end": "終了",
    "accountLogins.endNamed": "終了：{name}",
    "accountLogins.ended": "このログインを終了しました。",
    "accountLogins.unknown": "不明なデバイス",
    "accountLogins.program": "{name}（別のアドレスの KT またはアプリ）",
    "accountLogins.used": "最終使用：{time}",
    "accountLogins.password":
      "パスワードを変えると、ほかのブラウザーのログインはすべて終了します。API トークンとアプリは、自分で終了するまで残ります。",
    "accountLogins.passwordDone": ({ n }) =>
      n
        ? `パスワードを変更し、ほかの ${n} 件のログインを終了しました。`
        : "パスワードを変更しました。ほかの場所ではログインしていませんでした。",
    "accountLogins.passwordLeft": ({ n }) =>
      `${n} 件のアプリや API トークンはまだ入れます。不要なものは下で終了してください。`,
    "accountLogins.drafts":
      "ログアウトすると、入力して送っていない内容はこのブラウザーから消えます。",
    "contact.title": "だれに聞けばよいか",
    "contact.hint":
      "名前や連絡先などを自分の言葉で 1 行書きます。ログイン画面と、管理者が必要だと KT が伝える場所に出ます。ページを開いた人はだれでも読めます。",
    "contact.placeholder": "例：Ann、ann@example.com",
    "contact.saved": "保存しました。",
  },
  ko: {
    "accountLogins.title": "로그인한 곳",
    "accountLogins.hint": "모르는 로그인이나 이제 갖고 있지 않은 기기는 여기에서 끝내세요.",
    "accountLogins.here": "지금 여기",
    "accountLogins.end": "끝내기",
    "accountLogins.endNamed": "끝내기: {name}",
    "accountLogins.ended": "이 로그인을 끝냈습니다.",
    "accountLogins.unknown": "알 수 없는 기기",
    "accountLogins.program": "{name} (다른 주소의 KT 또는 앱)",
    "accountLogins.used": "마지막 사용: {time}",
    "accountLogins.password":
      "비밀번호를 새로 바꾸면 다른 브라우저의 로그인이 모두 끝납니다. API 토큰과 앱은 직접 끝낼 때까지 남습니다.",
    "accountLogins.passwordDone": ({ n }) =>
      n
        ? `비밀번호를 변경하고 다른 로그인 ${n}개를 끝냈습니다.`
        : "비밀번호를 변경했습니다. 다른 곳에는 로그인되어 있지 않았습니다.",
    "accountLogins.passwordLeft": ({ n }) =>
      `앱이나 API 토큰 ${n}개는 아직 들어올 수 있습니다. 원하지 않는 것은 아래에서 끝내세요.`,
    "accountLogins.drafts": "로그아웃하면 입력하고 보내지 않은 내용이 이 브라우저에서 지워집니다.",
    "contact.title": "누구에게 물어볼지",
    "contact.hint":
      "이름과 연락 방법 등을 직접 한 줄로 적으세요. 로그인 화면과, 관리자가 필요하다고 KT가 알리는 곳에 나옵니다. 페이지를 여는 사람은 누구나 읽을 수 있습니다.",
    "contact.placeholder": "예: Ann, ann@example.com",
    "contact.saved": "저장했습니다.",
  },
  de: {
    "accountLogins.title": "Wo du angemeldet bist",
    "accountLogins.hint": "Beende, was du nicht kennst, oder ein Gerät, das du nicht mehr hast.",
    "accountLogins.here": "Hier",
    "accountLogins.end": "Beenden",
    "accountLogins.endNamed": "Beenden: {name}",
    "accountLogins.ended": "Diese Anmeldung ist beendet.",
    "accountLogins.unknown": "Unbekanntes Gerät",
    "accountLogins.program": "{name} (KT unter einer anderen Adresse oder eine App)",
    "accountLogins.used": "Zuletzt benutzt: {time}",
    "accountLogins.password":
      "Ein neues Passwort beendet alle anderen Anmeldungen mit einem Browser. API-Tokens und Apps bleiben, bis du sie beendest.",
    "accountLogins.passwordDone": ({ n }) =>
      n
        ? `Passwort geändert. ${n} ${n === 1 ? "andere Anmeldung ist" : "andere Anmeldungen sind"} beendet.`
        : "Passwort geändert. Du warst sonst nirgends angemeldet.",
    "accountLogins.passwordLeft": ({ n }) =>
      `${n} ${n === 1 ? "App oder API-Token kommt" : "Apps und API-Tokens kommen"} weiterhin hinein. Beende unten, was du nicht willst.`,
    "accountLogins.drafts":
      "Beim Abmelden wird aus diesem Browser entfernt, was du getippt und nicht gesendet hast.",
    "contact.title": "Wen man fragt",
    "contact.hint":
      "Eine Zeile in deinen Worten, etwa ein Name und wie man die Person erreicht. Sie steht auf der Anmeldeseite und überall, wo KT sagt, dass ein Administrator nötig ist. Alle, die die Seite öffnen, können sie lesen.",
    "contact.placeholder": "Zum Beispiel: Ann, ann@example.com",
    "contact.saved": "Gespeichert.",
  },
}
