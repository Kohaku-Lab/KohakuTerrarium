"""What ``kt model`` and ``kt config llm`` say."""

WORDS: dict[str, tuple[str, ...]] = {
    "A name is required.": (
        "要有名稱。",
        "要有名称。",
        "名前が必要です。",
        "이름이 필요합니다.",
        "Ein Name fehlt.",
    ),
    "A model is required.": (
        "要有模型。",
        "要有模型。",
        "モデルが必要です。",
        "모델이 필요합니다.",
        "Ein Modell fehlt.",
    ),
    "Usage: {usage}": (
        "用法：{usage}",
        "用法：{usage}",
        "使い方: {usage}",
        "사용법: {usage}",
        "Aufruf: {usage}",
    ),
    "Default model: {name}": (
        "預設模型：{name}",
        "默认模型：{name}",
        "既定のモデル: {name}",
        "기본 모델: {name}",
        "Standardmodell: {name}",
    ),
    "Saved model: {name}": (
        "已儲存模型：{name}",
        "已保存模型：{name}",
        "モデルを保存しました: {name}",
        "모델을 저장했습니다: {name}",
        "Modell gespeichert: {name}",
    ),
    "Make it the default model?": (
        "要設為預設模型嗎？",
        "要设为默认模型吗？",
        "既定のモデルにしますか？",
        "기본 모델로 할까요?",
        "Zum Standardmodell machen?",
    ),
    "Delete the model {name}?": (
        "要刪除模型 {name} 嗎？",
        "要删除模型 {name} 吗？",
        "モデル {name} を削除しますか？",
        "모델 {name}을(를) 삭제할까요?",
        "Modell {name} löschen?",
    ),
    "Deleted model: {name}": (
        "已刪除模型：{name}",
        "已删除模型：{name}",
        "モデルを削除しました: {name}",
        "모델을 삭제했습니다: {name}",
        "Modell gelöscht: {name}",
    ),
}
