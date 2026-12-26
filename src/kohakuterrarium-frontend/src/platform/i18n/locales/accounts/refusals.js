/** Why the server refuses something about accounts, by the code it answers with. */
export default {
  en: {
    "refusal.account_off": "Your account is switched off. An administrator can switch it on again.",
    "refusal.username_taken": "The name {username} is taken. Choose another one.",
    "refusal.username_invalid":
      "A user name has 2 to 64 characters: letters a to z, digits, - and _.",
    "refusal.folder_missing": "{folder} is not a folder on this server.",
    "refusal.folder_closed": "{folder} holds KohakuTerrarium's own data. Name another folder.",
    "refusal.last_admin":
      "This is the last administrator. Make another account an administrator first.",
    "refusal.user_not_found": "This account no longer exists.",
    "refusal.invitation_required": "A new account here needs an invitation.",
    "refusal.invitation_invalid": "This invitation is wrong, expired or already used.",
    "refusal.has_admin": "There is an administrator already. Log in instead.",
    "refusal.invitation_not_found_or_already_used": "This invitation is already used or revoked.",
    "refusal.registration_admin_only": "New accounts are made by the administrator here.",
    "refusal.multi_user_disabled": "This server has no accounts.",
    "refusal.accounts_given":
      "This KT was started with KT_AUTH_MULTI_USER, which decides whether there are accounts.",
    "refusal.accounts_already": "Somebody else has just changed this. Reload the page.",
    "refusal.wrong_password":
      "This password is wrong. For a new administrator choose a name that no account has.",
    "refusal.admin_only": "Only an administrator can do this.",
    "refusal.token_not_found": "This token no longer exists.",
    "refusal.config_toml_unsupported_shape":
      "KT cannot write this config.toml without losing a part of it. Put every setting under a [section] and try again.",
  },
  "zh-CN": {
    "refusal.account_off": "你的账号已停用。管理员可以重新启用。",
    "refusal.username_taken": "用户名 {username} 已经有人用了，请换一个。",
    "refusal.username_invalid": "用户名需要 2 到 64 个字符：字母 a 到 z、数字、- 和 _。",
    "refusal.folder_missing": "{folder} 不是这台服务器上的文件夹。",
    "refusal.folder_closed": "{folder} 里是 KohakuTerrarium 自己的数据，请指定别的文件夹。",
    "refusal.last_admin": "这是最后一位管理员。请先把另一个账号设为管理员。",
    "refusal.user_not_found": "这个账号已经不存在。",
    "refusal.invitation_required": "在这里新建账号需要邀请。",
    "refusal.invitation_invalid": "这个邀请不正确、已过期或已被使用。",
    "refusal.has_admin": "已经有管理员了，请直接登录。",
    "refusal.invitation_not_found_or_already_used": "这个邀请已经用过或被撤销。",
    "refusal.registration_admin_only": "这里的新账号由管理员创建。",
    "refusal.multi_user_disabled": "这台服务器没有使用账号。",
    "refusal.accounts_given": "这个 KT 启动时设置了 KT_AUTH_MULTI_USER，由它决定有没有账号。",
    "refusal.accounts_already": "刚刚有别人改了这个设置，请刷新页面。",
    "refusal.wrong_password": "密码不对。若要新建管理员，请用一个还没有账号使用的名称。",
    "refusal.admin_only": "只有管理员可以这样做。",
    "refusal.token_not_found": "这个 Token 已经不存在。",
    "refusal.config_toml_unsupported_shape":
      "KT 写入这个 config.toml 会丢失其中一部分。请把每个设置放到某个 [section] 下，再试一次。",
  },
  "zh-TW": {
    "refusal.account_off": "你的帳號已停用。管理員可以重新啟用。",
    "refusal.username_taken": "使用者名稱 {username} 已經有人用了，請換一個。",
    "refusal.username_invalid": "帳號名稱要 2 到 64 個字元，只能用英文字母 a 到 z、數字、- 和 _。",
    "refusal.folder_missing": "{folder} 不是這台伺服器上的資料夾。",
    "refusal.folder_closed": "{folder} 裡是 KohakuTerrarium 自己的資料，請指定別的資料夾。",
    "refusal.last_admin": "這是最後一位管理員。請先把另一個帳號設為管理員。",
    "refusal.user_not_found": "這個帳號已經不存在。",
    "refusal.invitation_required": "在這裡新增帳號需要邀請。",
    "refusal.invitation_invalid": "這個邀請不正確、已過期或已被使用。",
    "refusal.has_admin": "已經有管理員了，請直接登入。",
    "refusal.invitation_not_found_or_already_used": "這個邀請已被使用或撤銷。",
    "refusal.registration_admin_only": "這裡的新帳號由管理員建立。",
    "refusal.multi_user_disabled": "這台伺服器沒有使用帳號。",
    "refusal.accounts_given": "這個 KT 啟動時設定了 KT_AUTH_MULTI_USER，由它決定有沒有帳號。",
    "refusal.accounts_already": "剛剛有別人改了這個設定，請重新整理頁面。",
    "refusal.wrong_password": "密碼不對。若要新增管理員，請用一個還沒有帳號使用的名稱。",
    "refusal.admin_only": "只有管理員可以這麼做。",
    "refusal.token_not_found": "這個 token 已經不存在。",
    "refusal.config_toml_unsupported_shape":
      "KT 寫入這個 config.toml 會遺失其中一部分。請把每個設定放到某個 [section] 下，再試一次。",
  },
  ja: {
    "refusal.account_off": "このアカウントは停止中です。管理者が再開できます。",
    "refusal.username_taken":
      "ユーザー名 {username} はすでに使われています。別の名前を選んでください。",
    "refusal.username_invalid": "ユーザー名は 2～64 文字で、a～z の英字、数字、-、_ が使えます。",
    "refusal.folder_missing": "{folder} はこのサーバーのフォルダーではありません。",
    "refusal.folder_closed":
      "{folder} には KohakuTerrarium 自身のデータがあります。別のフォルダーを指定してください。",
    "refusal.last_admin": "最後の管理者です。先に別のアカウントを管理者にしてください。",
    "refusal.user_not_found": "このアカウントはもうありません。",
    "refusal.invitation_required": "ここで新しいアカウントを作るには招待が必要です。",
    "refusal.invitation_invalid": "この招待は正しくないか、期限切れか、使用済みです。",
    "refusal.has_admin": "管理者はすでにいます。ログインしてください。",
    "refusal.invitation_not_found_or_already_used": "この招待は使用済みか、無効になっています。",
    "refusal.registration_admin_only": "ここでは管理者が新しいアカウントを作ります。",
    "refusal.multi_user_disabled": "このサーバーはアカウントを使っていません。",
    "refusal.accounts_given":
      "この KT は KT_AUTH_MULTI_USER を設定して起動され、アカウントを使うかどうかはそれで決まります。",
    "refusal.accounts_already": "ほかの人がいま変更しました。ページを再読み込みしてください。",
    "refusal.wrong_password":
      "パスワードが違います。新しい管理者には、まだ使われていない名前を選んでください。",
    "refusal.admin_only": "管理者だけが行えます。",
    "refusal.token_not_found": "このトークンはもうありません。",
    "refusal.config_toml_unsupported_shape":
      "この config.toml を書き換えると一部が失われます。すべての設定を [section] の下に置いて、もう一度お試しください。",
  },
  ko: {
    "refusal.account_off": "계정이 꺼져 있습니다. 관리자가 다시 켤 수 있습니다.",
    "refusal.username_taken":
      "사용자 이름 {username}은(는) 이미 쓰이고 있습니다. 다른 이름을 고르세요.",
    "refusal.username_invalid": "사용자 이름은 2~64자이며 영문자 a~z, 숫자, -, _를 쓸 수 있습니다.",
    "refusal.folder_missing": "{folder}은(는) 이 서버의 폴더가 아닙니다.",
    "refusal.folder_closed":
      "{folder}에는 KohakuTerrarium 자체 데이터가 있습니다. 다른 폴더를 지정하세요.",
    "refusal.last_admin": "마지막 관리자입니다. 먼저 다른 계정을 관리자로 바꾸세요.",
    "refusal.user_not_found": "이 계정은 더 이상 없습니다.",
    "refusal.invitation_required": "여기서 새 계정을 만들려면 초대가 필요합니다.",
    "refusal.invitation_invalid": "이 초대는 잘못되었거나, 만료되었거나, 이미 사용되었습니다.",
    "refusal.has_admin": "이미 관리자가 있습니다. 로그인하세요.",
    "refusal.invitation_not_found_or_already_used": "이 초대는 이미 사용되었거나 무효화되었습니다.",
    "refusal.registration_admin_only": "여기서는 관리자가 새 계정을 만듭니다.",
    "refusal.multi_user_disabled": "이 서버는 계정을 쓰지 않습니다.",
    "refusal.accounts_given":
      "이 KT는 KT_AUTH_MULTI_USER와 함께 시작되었고, 계정을 쓸지는 그것이 정합니다.",
    "refusal.accounts_already": "방금 다른 사람이 바꿨습니다. 페이지를 새로고침하세요.",
    "refusal.wrong_password":
      "비밀번호가 맞지 않습니다. 새 관리자를 만들려면 아직 쓰지 않은 이름을 고르세요.",
    "refusal.admin_only": "관리자만 할 수 있습니다.",
    "refusal.token_not_found": "이 토큰은 더 이상 없습니다.",
    "refusal.config_toml_unsupported_shape":
      "KT가 이 config.toml에 저장하면 일부 내용이 사라집니다. 모든 설정을 [section] 아래에 두고 다시 시도하세요.",
  },
  de: {
    "refusal.account_off":
      "Dein Konto ist abgeschaltet. Ein Administrator kann es wieder einschalten.",
    "refusal.username_taken": "Der Name {username} ist vergeben. Wähle einen anderen.",
    "refusal.username_invalid":
      "Ein Name hat 2 bis 64 Zeichen: Buchstaben a bis z, Ziffern, - und _.",
    "refusal.folder_missing": "{folder} ist kein Ordner auf diesem Server.",
    "refusal.folder_closed":
      "In {folder} liegen Daten von KohakuTerrarium selbst. Nenne einen anderen Ordner.",
    "refusal.last_admin":
      "Das ist der letzte Administrator. Mache zuerst ein anderes Konto zum Administrator.",
    "refusal.user_not_found": "Dieses Konto gibt es nicht mehr.",
    "refusal.invitation_required": "Ein neues Konto braucht hier eine Einladung.",
    "refusal.invitation_invalid": "Diese Einladung ist falsch, abgelaufen oder schon benutzt.",
    "refusal.has_admin": "Es gibt schon einen Administrator. Melde dich an.",
    "refusal.invitation_not_found_or_already_used":
      "Diese Einladung ist schon benutzt oder widerrufen.",
    "refusal.registration_admin_only": "Neue Konten legt hier der Administrator an.",
    "refusal.multi_user_disabled": "Dieser Server hat keine Konten.",
    "refusal.accounts_given":
      "Dieses KT wurde mit KT_AUTH_MULTI_USER gestartet; das legt fest, ob es Konten gibt.",
    "refusal.accounts_already": "Das hat gerade jemand anders geändert. Lade die Seite neu.",
    "refusal.wrong_password":
      "Das Passwort stimmt nicht. Für einen neuen Administrator nimm einen Namen, den noch kein Konto hat.",
    "refusal.admin_only": "Das kann nur ein Administrator.",
    "refusal.token_not_found": "Dieses Token gibt es nicht mehr.",
    "refusal.config_toml_unsupported_shape":
      "KT kann diese config.toml nicht schreiben, ohne einen Teil zu verlieren. Setze jede Einstellung unter eine [section] und versuche es noch einmal.",
  },
}
