"""What ``kt config voice`` says."""

WORDS: dict[str, tuple[str, ...]] = {
    "none yet: download one, or set the key of a service": (
        "還沒有：下載一個，或設定一家服務的金鑰",
        "还没有：下载一个，或设置一家服务的密钥",
        "まだなし：ダウンロードするか、サービスのキーを設定してください",
        "아직 없음: 하나를 내려받거나 서비스의 키를 설정하세요",
        "noch keines: lade eines herunter oder hinterlege den Schlüssel eines Dienstes",
    ),
    "No model for speech is there yet.": (
        "還沒有語音輸入用的模型。",
        "还没有语音输入用的模型。",
        "音声入力用のモデルはまだありません。",
        "음성 입력용 모델이 아직 없습니다.",
        "Es gibt noch kein Modell für die Spracheingabe.",
    ),
    "No words of your own are kept.": (
        "還沒有你自己加的詞。",
        "还没有你自己加的词。",
        "自分で追加した言葉はありません。",
        "직접 추가한 단어가 없습니다.",
        "Du hast noch keine eigenen Wörter eingetragen.",
    ),
    "Model for speech added: {name}": (
        "已加入語音輸入用的模型：{name}",
        "已添加语音输入用的模型：{name}",
        "音声入力用のモデルを追加しました：{name}",
        "음성 입력용 모델을 추가했습니다: {name}",
        "Modell für die Spracheingabe hinzugefügt: {name}",
    ),
    "Model for speech deleted: {name}": (
        "已刪除語音輸入用的模型：{name}",
        "已删除语音输入用的模型：{name}",
        "音声入力用のモデルを削除しました：{name}",
        "음성 입력용 모델을 삭제했습니다: {name}",
        "Modell für die Spracheingabe gelöscht: {name}",
    ),
    "Stopped. The next download goes on where this one ended.": (
        "已停止。下次會從這裡繼續下載。",
        "已停止。下次会从这里继续下载。",
        "中止しました。次回は続きからダウンロードします。",
        "중지했습니다. 다음에는 이어서 내려받습니다.",
        "Angehalten. Der nächste Download macht hier weiter.",
    ),
    "{name} hears on this computer now.": (
        "{name} 可以在這台電腦上用了。",
        "{name} 可以在这台电脑上用了。",
        "{name} をこのコンピューターで使えます。",
        "이제 이 컴퓨터에서 {name}을(를) 쓸 수 있습니다.",
        "{name} hört jetzt auf diesem Computer zu.",
    ),
    "{name} is no model for speech": (
        "{name} 不是語音輸入用的模型",
        "{name} 不是语音输入用的模型",
        "{name} は音声入力用のモデルではありません",
        "{name}은(는) 음성 입력용 모델이 아닙니다",
        "{name} ist kein Modell für die Spracheingabe",
    ),
    "There is no model {name} for this computer": (
        "沒有叫 {name} 的模型可以在這台電腦上跑",
        "没有叫 {name} 的模型可以在这台电脑上运行",
        "このコンピューター用のモデルに {name} はありません",
        "이 컴퓨터용 모델 중에 {name}이(가) 없습니다",
        "Für diesen Computer gibt es kein Modell {name}",
    ),
    "no model for speech runs on this kind of computer": (
        "這種電腦還不能自己跑語音輸入的模型",
        "这种电脑还不能自己运行语音输入的模型",
        "この種類のコンピューターで動く音声入力用のモデルはありません",
        "이 종류의 컴퓨터에서 실행되는 음성 입력용 모델이 없습니다",
        "auf dieser Art Computer läuft kein Modell für die Spracheingabe",
    ),
}
