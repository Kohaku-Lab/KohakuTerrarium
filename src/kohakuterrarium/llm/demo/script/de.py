"""The script in German."""

from typing import Any

WORDS: dict[str, Any] = {
    "files": {
        "besprechung.txt": (
            "Teambesprechung, 12. März\n"
            "\n"
            "Die nächste Besprechung ist am Mittwoch. Jemand muss den Raum buchen.\n"
            "Robin wartet auf eine Antwort wegen der Messe.\n"
            "Im Angebot stehen noch die Preise vom letzten Jahr, es muss aktualisiert werden.\n"
            "Die Fotos von der Messe müssen gesichert und bis Freitag abgegeben werden.\n"
            "Den Liefertermin kennen wir nicht. Bitte nachfragen.\n"
            "\n"
            "Bis Donnerstag!\n"
        ),
        "aufgaben.txt": (
            "Alte Liste, nicht mehr gepflegt. Bitte in die Notizen zur Besprechung schauen.\n"
        ),
        "fotos.csv": (
            "datei,ort\n"
            "messe-01.jpg,Eingang\n"
            "messe-02.jpg,Stand\n"
            "messe-03.jpg,Vortrag\n"
        ),
    },
    "list_file": "liste.md",
    "send_look": "Was ist in diesem Ordner?",
    "look": "Hier liegen drei Dateien: `besprechung.txt`, `aufgaben.txt` und `fotos.csv`. In den Notizen zur Besprechung stehen mehrere offene Aufgaben. Soll ich daraus eine Liste machen?",
    "send_list": "Ja, schreib die offenen Aufgaben in liste.md",
    "list": (
        "- [ ] Besprechungsraum buchen\n"
        "- [ ] Robin antworten\n"
        "- [ ] Angebot aktualisieren\n"
        "- [ ] Fotos sichern\n"
        "- [ ] Liefertermin erfragen\n"
    ),
    "written": "Fertig. In `liste.md` stehen fünf Aufgaben.",
    "not_written": (
        "Gut, ich schreibe sie nicht. Hier ist die Liste stattdessen:\n"
        "\n"
        "- [ ] Besprechungsraum buchen\n"
        "- [ ] Robin antworten\n"
        "- [ ] Angebot aktualisieren\n"
        "- [ ] Fotos sichern\n"
        "- [ ] Liefertermin erfragen\n"
    ),
    "send_review": "Bitte reviewer im Kanal review, die Liste zu prüfen",
    "please": "Ich habe in besprechung.txt fünf offene Aufgaben gefunden: der Raum, Robin, das Angebot, die Fotos, der Liefertermin. Bitte prüf das.",
    "asked": "Ich habe reviewer in #review gefragt. Die Antwort kommt dort an.",
    "found": "Eine Aufgabe fehlt: die Fotos bis Freitag abgeben. Und die Notizen nennen zwei Tage für die nächste Besprechung, Mittwoch und Donnerstag.",
    "answered": "Ich habe die Liste geprüft und in #review geantwortet.",
    "heard": "reviewer hat eine Aufgabe gefunden, die ich übersehen habe, und bemerkt, dass die Notizen zwei verschiedene Tage für die Besprechung nennen. Ein zweites Paar Augen hilft.",
    "send_check": "Starte die lange Prüfung im Hintergrund",
    "checking": "Die Prüfung läuft im Hintergrund und dauert eine Minute. Du kannst einfach weiter mit mir reden.",
    "send_meanwhile": "Während sie läuft: Was soll ich heute zuerst tun?",
    "meanwhile": "Antworte zuerst Robin. Die anderen können erst planen, wenn das geklärt ist.",
    "checked": "Die Prüfung im Hintergrund ist fertig. Mit den Dateien ist alles in Ordnung.",
    "free": "Das hier ist die Demo: Meine Antworten wurden vorher geschrieben. Verbinde ein Modell, um eigene Fragen zu stellen.",
}
