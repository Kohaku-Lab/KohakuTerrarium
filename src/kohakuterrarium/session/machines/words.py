"""What is said about a saved session whose machine cannot be reached."""

WORDS: dict[str, tuple[str, ...]] = {
    '"{session}" is on {machine}, which is away since {left}; it can go on there once {machine} is back.': (
        "「{session}」在 {machine} 上，{machine} 從 {left} 起離線；等 {machine} 回來就能在那裡繼續。",
        "“{session}”在 {machine} 上，{machine} 从 {left} 起离线；等 {machine} 回来就能在那里继续。",
        "「{session}」は {machine} にあります。{machine} は {left} から未接続で、戻ればそこで続けられます。",
        "'{session}' 세션은 {machine}에 있고 {machine}은(는) {left}부터 연결이 끊겨 있습니다. 다시 연결되면 그곳에서 이어 갈 수 있습니다.",
        "„{session}“ liegt auf {machine}. Diese Maschine ist seit {left} nicht verbunden; sobald {machine} zurück ist, kann es dort weitergehen.",
    ),
    '"{session}" is on {machine}, which is not connected now; it can go on there once {machine} is back.': (
        "「{session}」在 {machine} 上，{machine} 目前沒有連線；等 {machine} 回來就能在那裡繼續。",
        "“{session}”在 {machine} 上，{machine} 目前没有连接；等 {machine} 回来就能在那里继续。",
        "「{session}」は {machine} にあります。{machine} は今つながっていません。戻ればそこで続けられます。",
        "'{session}' 세션은 {machine}에 있고 {machine}은(는) 지금 연결되어 있지 않습니다. 돌아오면 그곳에서 이어 갈 수 있습니다.",
        "„{session}“ liegt auf {machine}. Diese Maschine ist gerade nicht verbunden; sobald {machine} zurück ist, kann es dort weitergehen.",
    ),
}
