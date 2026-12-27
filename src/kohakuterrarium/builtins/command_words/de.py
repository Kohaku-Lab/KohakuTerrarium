"""The answers of the slash commands in German."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "Sitzung gespeichert. Zum Fortsetzen:",
    'Session "{title}" saved. To resume:': "Sitzung „{title}“ gespeichert. Zum Fortsetzen:",
    # Shared
    "{n} message": "{n} Nachricht",
    "{n} messages": "{n} Nachrichten",
    "Usage: {line}": "Aufruf: {line}",
    "Unknown command: /{name}": "Unbekannter Befehl: /{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "Dein Konto ist auf diesem Server eingeschränkt und kann /{name} nicht ausführen."
    ),
    "There is no creature here.": "Hier gibt es keine Kreatur, für die der Befehl gilt.",
    "no creature here": "hier gibt es keine Kreatur, für die der Befehl gilt",
    "no focused creature": "keine Kreatur ausgewählt",
    "No creature selected": "Keine Kreatur ausgewählt",
    "unknown creature: {name}": "unbekannte Kreatur: {name}",
    "There is no creature here, or no saved session.": (
        "Hier gibt es keine Kreatur oder keine gespeicherte Sitzung."
    ),
    "Failed to parse arguments: {error}": ("Die Argumente sind nicht lesbar: {error}"),
    "Working directory: {path}": "Arbeitsordner: {path}",
    "enabled": "eingeschaltet",
    "disabled": "ausgeschaltet",
    "running": "läuft",
    "stopped": "angehalten",
    "yes": "ja",
    "no": "nein",
    "status": "Status",
    # What each command does
    "List or switch the live branch of a turn (regen / edit alternatives)": (
        "Zweige einer Runde anzeigen oder wechseln (Alternativen aus regen / edit)"
    ),
    "List channels the focused creature participates in": (
        "Kanäle der ausgewählten Kreatur auflisten"
    ),
    "Clear conversation context (history preserved in session)": (
        "Gesprächskontext leeren (der Verlauf bleibt in der Sitzung)"
    ),
    "Compact conversation context now": "Gesprächskontext jetzt verdichten",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "Drives ansehen und verwalten (list/show/create/pause/…)"
    ),
    "Edit a past user message and re-run from it": (
        "Eine frühere Nachricht bearbeiten und ab dort neu ausführen"
    ),
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "Umgebungsvariablen des Prozesses auflisten (Zugangsdaten verdeckt). Filter: /env [<filter>]"
    ),
    "Exit the session": "Sitzung beenden",
    "Fork the current session into a new file": (
        "Aktuelle Sitzung in eine neue Datei abzweigen"
    ),
    "Show available commands": "Verfügbare Befehle anzeigen",
    "List running jobs for the focused creature": (
        "Laufende Aufgaben der ausgewählten Kreatur auflisten"
    ),
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "Gedächtnis anzeigen oder ändern: [Name] | set <Name> <Text> | share <Name> | keep <Name> | here <Name> | delete <Name> | before <Name> | back <Name> [Nummer] | clear | from <Projekt>"
    ),
    "<name>": "<Name>",
    "<text>": "<Text>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "Moduloptionen zur Laufzeit auflisten, ansehen, ein-/ausschalten oder bearbeiten (Plugins, Werkzeuge, Anbieter-Werkzeuge). /module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": (
        "Plugins auflisten oder ein-/ausschalten"
    ),
    "Regenerate the last assistant response with current settings": (
        "Letzte Antwort mit den aktuellen Einstellungen neu erzeugen"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "Fehlende Bilder im Verlauf prüfen und den Ersatz bestätigen"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "Interaktive Einstellungen öffnen (Schlüssel, Anbieter, Modelle, MCP)"
    ),
    "List / enable / disable / show procedural skills": (
        "Skills auflisten, ein-/ausschalten oder ansehen"
    ),
    "Spawn a new creature from a recipe (privileged focus only)": (
        "Neue Kreatur aus einem Rezept erzeugen (nur mit einer privilegierten Kreatur)"
    ),
    "Start a stopped creature": "Eine angehaltene Kreatur starten",
    "Show the status of the creature and its session": (
        "Status von Kreatur und Sitzung anzeigen"
    ),
    "Stop the focused (or named) creature": (
        "Die ausgewählte (oder genannte) Kreatur anhalten"
    ),
    "Show the creature's current effective system prompt (read-only).": (
        "Den geltenden System-Prompt der Kreatur anzeigen (nur lesen)."
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "Optionen der Anbieter-Werkzeuge für diese Sitzung ansehen oder überschreiben (z. B. /tool_options <tool> <option>=<value>)"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": "Zeigen, was die Kreatur weckt, oder ihr zu festen Zeiten etwas sagen: every 30m <Text> | hourly 15 <Text> | daily 09:00 <Text> | when charging: <Text> | remove <Nummer>",
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "Nicht gesendete Nachrichten: auflisten, mit send [NUMBER] senden oder mit drop [NUMBER] verwerfen"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "Arbeitsordner der Kreatur anzeigen oder wechseln: /workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "Drives mit einem Ziel verwalten (set/show/list/pause/…)",
    "Desktops of the creatures: list, reset, delete <id>": (
        "Desktops der Kreaturen: list, reset, delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "Dauermodus: arbeitet weiter, bis die Aufgabe erledigt ist (on/off/status)"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "Noch keine Zweige vorhanden.",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "Runde {turn}, Bearbeitung {n}/{count}: Zweige {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "Runde {turn}, neu erzeugt 1..{count}: Zweige {branches} (neuester: {latest})"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "Noch keine Runde mit mehreren Zweigen; jede Runde hat genau eine Antwort."
    ),
    "Turns with alternatives:": "Runden mit Alternativen:",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "Mit /branch <turn> <branch_id> wechselst du."
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "Alle Runden stehen wieder auf ihrem neuesten Zweig ({messages})."
    ),
    "turn_index and branch_id must be integers.": (
        "turn_index und branch_id müssen ganze Zahlen sein."
    ),
    "Turn {turn} has no recorded events.": (
        "Zu Runde {turn} ist nichts aufgezeichnet."
    ),
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "Runde {turn} hat keinen Zweig {branch}. Vorhanden: {branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "Runde {turn} gewechselt → Zweig {branch} (jetzt {messages})."
    ),
    "Regenerating last response...": "Die letzte Antwort wird neu erzeugt…",
    "Index {index} out of range (conversation has {messages})": (
        "Nummer {index} gibt es nicht (das Gespräch hat {messages})"
    ),
    "Edited message {index} and re-running...": (
        "Nachricht {index} bearbeitet, läuft neu…"
    ),
    "No events to fork from.": "Es gibt noch nichts, wovon man abzweigen kann.",
    "Fork failed: {error}": "Abzweigen fehlgeschlagen: {error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "Bei Ereignis {event} abgezweigt → {path}\nFortsetzen mit: kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": (
        "Nicht in der Abzweigung: {names}. Warum, steht in ihr."
    ),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": "Etwas neben dem Gespräch fragen; --continue FRAGE, --more, --open und --stop gehen mit dem neuesten weiter",
    '"{title}" is asked beside the conversation. /btw --open shows it.': "„{title}“ ist nebenbei gefragt. /btw --open zeigt es.",
    '"{title}" goes on beside the conversation.': "„{title}“ geht nebenbei weiter.",
    "Asked here, the newest first; every command also takes one of the IDs:": "Hier gefragt, das Neueste zuerst; jeder Befehl nimmt auch eine der IDs:",
    "Nothing was asked with /btw here yet": "Hier wurde noch nichts mit /btw gefragt",
    "{command} allows more and takes the question up again.": "{command} erlaubt mehr und nimmt die Frage wieder auf.",
    "Context forks and /btw are disabled (fork_enabled: false)": "Kontext-Abzweige und /btw sind ausgeschaltet (fork_enabled: false)",
    "The fork sub-agent is unavailable": "Der Sub-Agent fork ist nicht verfügbar",
    "Not a /btw conversation": "Das ist kein /btw-Gespräch",
    "Side conversation not found for this creature": "Diese Kreatur hat dieses Nebengespräch nicht",
    "Side conversation has no saved context": "Von diesem Nebengespräch ist nichts gespeichert",
    "Side conversation is still running; wait or stop it before following up": "Das Nebengespräch antwortet noch; warte oder halte es an, bevor du weiterfragst",
    "Side conversation stopped": "Nebengespräch angehalten",
    "Side conversation is not running": "Das Nebengespräch läuft nicht",
    "A follow-up question is required": "Es fehlt die Anschlussfrage",
    "{name}: no channels (single-creature setup?)": (
        "{name}: keine Kanäle (nur eine Kreatur?)"
    ),
    "Channels for {name}:": "Kanäle von {name}:",
    "listen: {channels}": "hört:   {channels}",
    "send:   {channels}": "sendet: {channels}",
    "No jobs (executor unavailable)": "Keine Aufgaben (Ausführung nicht verfügbar)",
    "could not read jobs: {error}": "Aufgaben nicht lesbar: {error}",
    "No running jobs": "Keine laufenden Aufgaben",
    "Running jobs:": "Laufende Aufgaben:",
    # /clear, /compact, /status
    "Clear {messages}?": "{messages} entfernen?",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "{messages} aus dem Gesprächskontext entfernen?\nDer Verlauf bleibt in der Sitzung erhalten."
    ),
    "Conversation cleared ({messages} removed from context).": (
        "Gespräch geleert ({messages} aus dem Kontext entfernt)."
    ),
    "Context cleared": "Kontext geleert",
    "Compaction not configured.": "Verdichten ist nicht eingerichtet.",
    "Compaction already in progress.": "Die Verdichtung läuft schon.",
    "Compaction already in progress": "Verdichtung läuft schon",
    "Cannot compact: this creature has no controller.": (
        "Verdichten nicht möglich: Diese Kreatur hat keinen Controller."
    ),
    "Compaction unavailable": "Verdichten nicht möglich",
    "Nothing to compact yet — the conversation is too short.": (
        "Noch nichts zu verdichten, das Gespräch ist zu kurz."
    ),
    "Nothing to compact": "Nichts zu verdichten",
    "Compaction ignored because another compact job is running.": (
        "Nicht begonnen, weil schon eine Verdichtung läuft."
    ),
    "Compaction already running": "Verdichtung läuft schon",
    "Compaction was not triggered.": "Die Verdichtung wurde nicht begonnen.",
    "Compaction not triggered": "Verdichtung nicht begonnen",
    "Compaction triggered.": "Die Verdichtung hat begonnen.",
    "Context compaction started": "Verdichtung des Kontexts begonnen",
    "Agent Status": "Status der Kreatur",
    "Agent": "Kreatur",
    "Model": "Modell",
    "Messages": "Nachrichten",
    "Tools": "Werkzeuge",
    "Running jobs": "Aufgaben aktiv",
    "Compacting": "Verdichtung läuft",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "Keine passenden Variablen.",
    "No environment variables visible.": "Keine Umgebungsvariablen sichtbar.",
    "Environment ({n} vars):": "Umgebung ({n} Variablen):",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "Hier gibt es kein Terminal zu verlassen. Die Sitzung läuft auf dem Server weiter, auch wenn du diese Seite schließt; anhalten kannst du sie in der Sitzungsliste."
    ),
    "Exiting session.": "Die Sitzung wird beendet.",
    "Are you sure you want to exit this session?": ("Diese Sitzung wirklich beenden?"),
    "The working folder of this creature cannot be switched.": (
        "Diese Kreatur kann ihren Arbeitsordner nicht wechseln."
    ),
    "Working directory → {path}": "Arbeitsordner → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "Diese Einstellungen brauchen ein Terminal. Öffne hier die Einstellungsseite der App."
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "Diese Einstellungen gibt es nur in der Rich CLI.\nDasselbe geht in der Shell mit `kt config`, oder\ndu bearbeitest {files} direkt."
    ),
    "Settings overlay unavailable in this frontend": (
        "Einstellungen gibt es in dieser Oberfläche nicht"
    ),
    "This creature does not expose get_system_prompt.": (
        "Diese Kreatur bietet get_system_prompt nicht an."
    ),
    "Failed to read system prompt: {error}": "System-Prompt nicht lesbar: {error}",
    "(system prompt is empty)": "(der System-Prompt ist leer)",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "Das Modell hat von diesen Teilen neben seinen Nachrichten erfahren. Mit der nächsten Verdichtung werden sie Teil des gesendeten Prompts: {parts}"
    ),
    # /help
    "Available commands:": "Verfügbare Befehle:",
    "Commands": "Befehle",
    "(aliases: {names})": "(auch: {names})",
    "Keyboard shortcuts:": "Tastenkürzel:",
    "Submit message": "Nachricht senden",
    "Insert newline": "Zeilenumbruch einfügen",
    "Go on in a new line": "In einer neuen Zeile weiterschreiben",
    "Move in the input (at its start or end: through the history)": (
        "Im Text bewegen (am Rand weiter in den Verlauf)"
    ),
    "Force prev / next in history": "Im Verlauf zurück / vor",
    "Reverse-incremental history search": "Verlauf rückwärts durchsuchen",
    "Start / end of line": "Zeilenanfang / Zeilenende",
    "Delete previous word": "Vorheriges Wort löschen",
    "Cut to end / start of line": "Bis Zeilenende / Zeilenanfang ausschneiden",
    "Paste what was cut last": "Ausgeschnittenes einfügen",
    "Interrupt the running creature": "Laufende Kreatur unterbrechen",
    "Clear input, or Ctrl+C again to interrupt": (
        "Eingabe leeren, nochmals Ctrl+C unterbricht"
    ),
    "Quit": "Beenden",
    "Clear the screen": "Bildschirm leeren",
    "Expand/collapse the most recent tool block": (
        "Letzten Werkzeugblock auf-/zuklappen"
    ),
    "Send the running tool to background": (
        "Laufendes Werkzeug in den Hintergrund schicken"
    ),
    "Cancel the most recent backgrounded tool": (
        "Zuletzt in den Hintergrund geschicktes Werkzeug abbrechen"
    ),
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "Hinweise zu Slash-Befehlen öffnen (z. B. /model, /help, /exit)"
    ),
    "(completer) insert a file reference": (
        "(Vervollständigung) Dateiverweis einfügen"
    ),
    "TUI shortcuts:": "Tasten der TUI:",
    "Open module manager": "Modulverwaltung öffnen",
    "Open model picker": "Modellauswahl öffnen",
    "Open Drive panel": "Drives öffnen",
    "Interrupt, or close a modal": "Unterbrechen oder Dialog schließen",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Modellauswahl der Rich CLI (öffnet mit `/model` ohne Argumente):"
    ),
    "Move through the models": "Durch die Modelle blättern",
    "Switch the variation of the selected row": (
        "Variante der markierten Zeile wechseln"
    ),
    "Go to another group of variations": "Andere Variantengruppe wählen",
    "Apply the selected model + variations": (
        "Gewähltes Modell mit Varianten übernehmen"
    ),
    "Cancel": "Abbrechen",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "Modellauswahl der TUI (öffnet mit `/model` ohne Argumente oder F3):"
    ),
    # /memory
    "The memory is empty": "Das Gedächtnis ist leer",
    "'{words}' still stands in '{name}'": "„{words}“ steht noch in „{name}“",
    "Deleted: {names}. /memory back <name> brings one back": "Gelöscht: {names}. /memory back <Name> holt eine zurück",
    "Nothing is known of what '{name}' said before": "Was in „{name}“ früher stand, ist nicht bekannt",
    "/memory back {name} [number] saves one of them again": "/memory back {name} [Nummer] speichert eine davon wieder",
    "There is no former project '{name}' here": "Es gibt hier kein früheres Projekt „{name}“",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name} hatte {n} dauerhafte Notizen, und sein Ordner ist weg. Falls es dieses Projekt unter seinem früheren Namen ist: /memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[{n} Zeichen insgesamt: /memory {name}]",
    "Not read, too large or no text: {files}": "Nicht gelesen, zu groß oder kein Text: {files}",
    "There is no note '{name}'": "Es gibt keine Notiz „{name}“",
    "What should '{name}' say?": "Was soll in „{name}“ stehen?",
    "Not done: '{name}' says something else already:\n{text}": (
        "Nicht gespeichert: In „{name}“ steht inzwischen etwas anderes:\n{text}"
    ),
    "Saved note '{name}'": "Notiz „{name}“ gespeichert",
    "Deleted note '{name}'": "Notiz „{name}“ gelöscht",
    "Saved team note '{name}'": "Teamnotiz „{name}“ gespeichert",
    "Deleted team note '{name}'": "Teamnotiz „{name}“ gelöscht",
    "Saved kept note '{name}'": "Dauerhafte Notiz „{name}“ gespeichert",
    "Deleted kept note '{name}'": "Dauerhafte Notiz „{name}“ gelöscht",
    "'{name}' is kept: later sessions have it too": (
        "„{name}“ bleibt dauerhaft: Auch spätere Sitzungen haben sie"
    ),
    "'{name}' is only in this session now": "„{name}“ gibt es jetzt nur noch in dieser Sitzung",
    "'{name}' is a team note: every creature of the graph has it": (
        "„{name}“ ist jetzt eine Teamnotiz: Jede Kreatur des Graphen hat sie"
    ),
    "Deleted {n} note": "{n} Notiz gelöscht",
    "Deleted {n} notes": "{n} Notizen gelöscht",
    "{n} team note stays": "{n} Teamnotiz bleibt",
    "{n} team notes stay": "{n} Teamnotizen bleiben",
    "{n} kept note stays": "{n} dauerhafte Notiz bleibt",
    "{n} kept notes stay": "{n} dauerhafte Notizen bleiben",
    "team": "Team",
    "kept": "dauerhaft",
    "you": "du",
    "sub-agent {name}": "Sub-Agent {name}",
    "someone who opened its file": "jemand, der ihre Datei geöffnet hat",
    "a program": "ein Programm",
    # /model
    "Current model: {name}": "Aktuelles Modell: {name}",
    "Available models:": "Verfügbare Modelle:",
    "{count} more. To list all: {command}": "Weitere: {count}. Alle zeigt: {command}",
    "No models with API keys configured.": (
        "Kein Modell mit eingerichtetem API-Schlüssel."
    ),
    "Run: {command}": "Ausführen: {command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "Wechseln: /model <provider>/<name>  (z. B. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)"
    ),
    "Switch Model": "Modell wechseln",
    "There is no creature here whose model could be switched.": (
        "Hier gibt es keine Kreatur, deren Modell man wechseln kann."
    ),
    "Switched to: {name}": "Gewechselt zu: {name}",
    "Model switched to {name}": "Modell ist jetzt {name}",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "Unbekannter Unterbefehl: {name!r}. Es gibt /module (list / show / enable / disable / toggle / set / edit / reset)."
    ),
    "Module not found: {name!r}": "Modul nicht gefunden: {name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r} gibt es mehrfach. Nimm eines davon: {types}"
    ),
    "No configurable modules.": "Keine einstellbaren Module.",
    "Plugins": "Plugins",
    "Enabled": "Eingeschaltet",
    "Disabled": "Ausgeschaltet",
    "Native tools": "Anbieter-Werkzeuge",
    "Edit: {commands}": "Bearbeiten: {commands}",
    "Turn a tool off / on: {commands}": "Werkzeug aus- / einschalten: {commands}",
    "{n} opt": "{n} Opt.",
    "(priority {n})": "(Priorität {n})",
    "part of {name}": "Teil von {name}",
    "from {origin}": "aus {origin}",
    "No options that can be changed while running.": "Keine zur Laufzeit änderbaren Optionen.",
    "{name} has no options that can be changed while running.": (
        "{name} hat keine zur Laufzeit änderbaren Optionen."
    ),
    "Options:": "Optionen:",
    "options:": "Optionen:",
    "unavailable: {value} — {reason}": "nicht verfügbar: {value} — {reason}",
    "Plugin not found: {name}": "Plugin nicht gefunden: {name}",
    "Plugin '{name}' enabled.": "Plugin „{name}“ eingeschaltet.",
    "Plugin '{name}' disabled.": "Plugin „{name}“ ausgeschaltet.",
    "Tool '{name}' turned on.": "Werkzeug „{name}“ eingeschaltet.",
    "Tool '{name}' turned off, for its sub-agents too.": "Werkzeug „{name}“ ausgeschaltet, auch für die Sub-Agenten.",
    "Sub-agents": "Sub-Agenten",
    "MCP servers": "MCP-Server",
    "MCP server '{name}' turned on for this creature.": "MCP-Server „{name}“ für diese Kreatur eingeschaltet.",
    "MCP server '{name}' turned off for this creature.": "MCP-Server „{name}“ für diese Kreatur ausgeschaltet.",
    "Sub-agent '{name}' turned on.": "Sub-Agent „{name}“ eingeschaltet.",
    "Sub-agent '{name}' turned off.": "Sub-Agent „{name}“ ausgeschaltet.",
    "{name} is not available here.": "{name} gibt es hier nicht.",
    "Reset all options on {name} to defaults.": (
        "Alle Optionen von {name} stehen wieder auf dem Standard."
    ),
    "Cleared overrides on {name}.": "Überschriebene Werte von {name} entfernt.",
    "Unknown option {key!r} for {name}.": "{name} hat keine Option {key!r}.",
    "(config baseline)": "(Wert der Konfiguration)",
    "(default)": "(Standard)",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "Weder $EDITOR noch $VISUAL ist gesetzt. Einzelne Werte änderst du mit /module set <name> <key> <value>."
    ),
    "Edit cancelled (file unchanged).": ("Bearbeiten abgebrochen (Datei unverändert)."),
    "Validation failed: {error}. (No changes applied.)": (
        "Prüfung fehlgeschlagen: {error}. (Nichts geändert.)"
    ),
    "Saved {name} options. ({n} key active.)": (
        "Optionen von {name} gespeichert. ({n} Wert aktiv.)"
    ),
    "Saved {name} options. ({n} keys active.)": (
        "Optionen von {name} gespeichert. ({n} Werte aktiv.)"
    ),
    "No plugins loaded.": "Keine Plugins geladen.",
    "No description": "Keine Beschreibung",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "Wähle ein Plugin zum Umschalten oder nimm /plugin enable|disable <name>"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "Tipp: /module zeigt Plugins und Anbieter-Werkzeuge an einer Stelle."
    ),
    "This creature does not expose native_tool_options.": (
        "Diese Kreatur bietet native_tool_options nicht an."
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r} ist kein Anbieter-Werkzeug dieser Kreatur."
    ),
    "Reset {name} options.": "Optionen von {name} zurückgesetzt.",
    "Cleared {name} options.": "Optionen von {name} entfernt.",
    "Set {name}: {options}": "{name} eingestellt: {options}",
    "Expected key=value, got {text!r}": ("Erwartet wird key=value, da steht {text!r}"),
    "Missing key in {text!r}": "In {text!r} fehlt der Name",
    "There is no list of tools here.": "Hier gibt es keine Werkzeugliste.",
    "(defaults)": "(Standard)",
    "No provider-native tools with editable options on this creature.": (
        "Diese Kreatur hat keine Anbieter-Werkzeuge mit änderbaren Optionen."
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "Ändern mit: /tool_options <tool> key=value …  (oder --reset)"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "Ändern: /tool_options {name} key=value …  (--reset entfernt alles)"
    ),
    "Tool: {name}": "Werkzeug: {name}",
    "(no editable options)": "(keine änderbaren Optionen)",
    # /skill
    "This creature cannot use skills.": ("Diese Kreatur kann keine Skills nutzen."),
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "Unbekannter Unterbefehl von /skill: {name!r}. Es gibt list / enable / disable / toggle / show."
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "Keine Skills gefunden.\nLege eine SKILL.md in .kt/skills/<name>/ oder ~/.kohakuterrarium/skills/<name>/ ab."
    ),
    "(hidden)": "(verborgen)",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "Umschalten mit /skill enable|disable|toggle <name>, Inhalt zeigen mit /skill show <name>."
    ),
    "Skills": "Skills",
    "Unknown skill: {name}": "Unbekannter Skill: {name}",
    "Skill '{name}' enabled.": "Skill „{name}“ eingeschaltet.",
    "Skill '{name}' disabled.": "Skill „{name}“ ausgeschaltet.",
    "Origin": "Herkunft",
    "Description": "Beschreibung",
    "Paths": "Pfade",
    "Allowed tools": "Erlaubte Werkzeuge",
    "(empty body)": "(kein Inhalt)",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": (
        "/spawn braucht eine privilegierte Kreatur als Auswahl"
    ),
    "spawn failed: {error}": "Erzeugen fehlgeschlagen: {error}",
    "Spawned {name}": "{name} erzeugt",
    "{name} is already running": "{name} läuft schon",
    "start failed: {error}": "Starten fehlgeschlagen: {error}",
    "Started {name}": "{name} gestartet",
    "{name} is already stopped": "{name} ist schon angehalten",
    "stop failed: {error}": "Anhalten fehlgeschlagen: {error}",
    "Stopped {name}": "{name} angehalten",
    "This creature cannot use triggers.": ("Diese Kreatur kann keine Trigger nutzen."),
    "No active triggers.": "Keine aktiven Trigger.",
    "Active triggers ({n}):": "Aktive Trigger ({n}):",
    "every day at {time}": "jeden Tag um {time}",
    "every hour at minute {n}": "jede Stunde zur Minute {n}",
    "every second": "jede Sekunde",
    "every {n:g} seconds": "alle {n:g} Sekunden",
    "every minute": "jede Minute",
    "every {n} minutes": "alle {n} Minuten",
    "every hour": "jede Stunde",
    "every {n} hours": "alle {n} Stunden",
    "{when}, only on {days}": "{when}, nur am {days}",
    "when a phone begins to charge": "wenn ein Handy zu laden beginnt",
    "when a phone is unplugged": "wenn ein Handy vom Strom genommen wird",
    "when the tag “{name}” is touched": "wenn der Tag „{name}“ berührt wird",
    "when any tag is touched": "wenn irgendein Tag berührt wird",
    "when a phone arrives at “{name}”": "wenn ein Handy bei „{name}“ ankommt",
    "when a phone arrives at a place": "wenn ein Handy an einem Ort ankommt",
    "when a phone leaves “{name}”": "wenn ein Handy „{name}“ verlässt",
    "when a phone leaves a place": "wenn ein Handy einen Ort verlässt",
    "when {what} happens": "wenn {what} geschieht",
    "{when}, between {start} and {end}": "{when}, zwischen {start} und {end}",
    "next {when}": "das nächste Mal {when}",
    "A time that comes while it works is left out.": "Eine Zeit, die kommt, während sie arbeitet, fällt aus.",
    "No timed check {which}; /triggers shows them": "Es gibt keine feste Zeit {which}; /triggers zeigt sie",
    "Removed: {what}": "Entfernt: {what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": "/triggers every 30m <Text> | hourly 15 <Text> | daily 09:00 on mon,thu <Text> | when charging: <Text> | remove <Nummer>",
    "timer": "Timer",
    "schedule": "Zeitplan",
    "happening": "Ereignis am Handy",
    "channel": "Kanal",
    "context change": "Kontextänderung",
    # /unsent
    "{n} message was not sent: {first}": "{n} Nachricht wurde nicht gesendet: {first}",
    "{n} messages were not sent: {first}, …": "{n} Nachrichten wurden nicht gesendet: {first}, …",
    "(/unsent send sends, /unsent drop discards)": "(/unsent send sendet, /unsent drop verwirft)",
    "Not sent:": "Nicht gesendet:",
    "Every message was sent": "Alle Nachrichten wurden gesendet",
    "No unsent message {number}": "Keine nicht gesendete Nachricht {number}",
    "Nothing left to do": "Nichts mehr zu tun",
    "Sent: {text}": "Gesendet: {text}",
    "Dropped: {text}": "Verworfen: {text}",
    "Sent {messages}": "{messages} gesendet",
    "Dropped {messages}": "{messages} verworfen",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "{n} fehlendes Bild im Verlauf durch einen Texthinweis ersetzt. Sende deine Nachricht noch einmal."
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "{n} fehlende Bilder im Verlauf durch Texthinweise ersetzt. Sende deine Nachricht noch einmal."
    ),
    "Replace {n} missing historical image with a text note?": (
        "{n} fehlendes Bild im Verlauf durch einen Texthinweis ersetzen?"
    ),
    "Replace {n} missing historical images with text notes?": (
        "{n} fehlende Bilder im Verlauf durch Texthinweise ersetzen?"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "Keine fehlenden Bilder, die sich ersetzen lassen. Laufende, unfertige und nicht zuzuordnende Runden bleiben unberührt."
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "Runde {turn}, Nachricht {message}, Teil {part}: {url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "Nur der Kontext dieses Zweigs ändert sich; die aufgezeichneten Ereignisse bleiben."
    ),
    "Confirm with {command}": "Bestätigen mit {command}",
    # /drives and /goal
    "Drive": "Drive",
    "Drives": "Drives",
    "Drive created": "Drive angelegt",
    "Drive woken": "Drive geweckt",
    "Drive paused": "Drive pausiert",
    "Drive resumed": "Drive fortgesetzt",
    "Drive cancelled": "Drive abgebrochen",
    "No drives in this graph.": "Keine Drives in diesem Graphen.",
    "no such drive: {name}": "kein solcher Drive: {name}",
    "recorded progress on {name}": "Fortschritt zu {name} festgehalten",
    "/drives needs a running terrarium; there is none here": (
        "/drives braucht ein laufendes Terrarium; hier gibt es keines"
    ),
    "/drives has no focused creature to act on": (
        "/drives fehlt eine ausgewählte Kreatur"
    ),
    "this change needs --revision N; run /drives show <id> to read it": (
        "dafür ist --revision N nötig; du siehst sie mit /drives show <id>"
    ),
    "--{name} must be an integer, got {value!r}": (
        "--{name} muss eine ganze Zahl sein, nicht {value!r}"
    ),
    "--{name} must be valid JSON: {error}": (
        "--{name} muss gültiges JSON sein: {error}"
    ),
    "--{name} must be a JSON object": "--{name} muss ein JSON-Objekt sein",
    "registration unavailable: {error}": (
        "diese Art von Drive ist nicht verfügbar: {error}"
    ),
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "Konflikt: {error}; die aktuelle Revision zeigt /drives show <id>"
    ),
    "permission denied: {error}": "keine Berechtigung: {error}",
    "drive error: {error}": "Fehler beim Drive: {error}",
    "title": "Titel",
    "last change": "letzte Änderung",
    "revision": "Revision",
    "kind": "Art",
    "owner": "Besitzer",
    "assignee": "gegeben an",
    "scope": "Bereich",
    "availability": "Verfügbarkeit",
    "priority": "Priorität",
    "objective": "Ziel",
    "autonomy": "Eigenständigkeit",
    "completion": "Abschluss",
    "Drive completed": "Drive abgeschlossen",
    "Drive assigned to {name}": "Drive an {name} gegeben",
    "No live drives with a goal in this graph.": "Keine offenen Drives mit einem Ziel in diesem Graphen.",
    "No live drive with a goal for this creature.": "Diese Kreatur hat keinen offenen Drive mit einem Ziel.",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": "list zeigt die offenen Drives mit einem Ziel im Graphen, show <id> auch beendete; ohne id gilt der Befehl einem passenden Drive der ausgewählten Kreatur; resume weckt einen manuellen Drive für die nächste Runde, resume <id> beginnt einen abgebrochenen neu",
    "/goal needs a running terrarium; there is none here": (
        "/goal braucht ein laufendes Terrarium; hier gibt es keines"
    ),
    "/goal has no focused creature to act on": ("/goal fehlt eine ausgewählte Kreatur"),
    "only the user can use /goal": "/goal kann nur ein Nutzer ausführen",
    "note: {text}": "Hinweis: {text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual: jetzt eine Runde; die nächste weckt /goal resume"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "macht von selbst weiter, bis es erreicht ist; /goal pause hält es an"
    ),
    "(+{n} more)": "(und {n} weitere)",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": "{n} weiterer offener Drive bleibt hier: {drives}; pausieren oder abbrechen mit /goal pause|cancel <id>",
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": "{n} weitere offene Drives bleiben hier: {drives}; pausieren oder abbrechen mit /goal pause|cancel <id>",
    "drive {name} has no goal (kind={kind!r}); use /drives for it": "Drive {name} hat kein Ziel (kind={kind!r}); nimm dafür /drives",
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": "{action} geht bei Drive {name} nicht: Status ist {status}; möglich bei: {allowed}",
    "no drive eligible to {action} (statuses: {allowed}; give an id)": "kein Drive für {action} (Status: {allowed}; gib eine id an)",
    "completion rejected: {error}": "Abschluss abgelehnt: {error}",
    "invalid goal: {error}": "ungültiges Ziel: {error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": "Drives mit einem Ziel sind in diesem Terrarium nicht eingeschaltet; das geht in den Drive-Einstellungen",
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": "mehr Drives gehen nicht: {error}; pausiere zuerst einen offenen oder brich ihn ab (/goal list, dann /goal pause|cancel <id>)",
    "conflict: {error}; refresh and retry": (
        "Konflikt: {error}; neu laden und noch einmal versuchen"
    ),
    "Started by {who}": "Gestartet von {who}",
    "Resumed by {who}": "Fortgesetzt von {who}",
    "Started again by {who}": "Neu begonnen von {who}",
    "Set to wait by {who}": "Auf Warten gestellt von {who}",
    "Blocked by {who}": "Als blockiert gemeldet von {who}",
    "Paused by {who}": "Pausiert von {who}",
    "Completed by {who}": "Abgeschlossen von {who}",
    "Marked as failed by {who}": "Als gescheitert gemeldet von {who}",
    "Cancelled by {who}": "Abgebrochen von {who}",
    "Retired by {who}": "Archiviert von {who}",
    "Paused: the user interrupted its turn": (
        "Pausiert: Der Nutzer hat die Runde unterbrochen"
    ),
    "the user": "dem Nutzer",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "Weitermachen über die Geldgrenze hinaus, die die Runde beendet hat",
    "The creature goes on.": "Die Kreatur macht weiter.",
    "The money limit of {name} is reached. Allow more there.": "Die Geldgrenze von {name} ist erreicht. Erlaube dort mehr.",
    "The money limit is not reached, so nothing was changed.": "Die Geldgrenze ist nicht erreicht, es wurde nichts geändert.",
    "More is allowed. Ask again.": "Mehr ist erlaubt. Frag noch einmal.",
    "{command} goes on.": "{command} macht weiter.",
    "Stopped": "Angehalten",
    # /persistent and /computer
    "Persistent mode is off.": "Der Dauermodus ist aus.",
    "Persistent mode is on (for {time}).": "Der Dauermodus ist an (seit {time}).",
    "Paused until your next message.": "Pausiert bis zu deiner nächsten Nachricht.",
    "{n} wake pending:": "{n} Weckzeit steht aus:",
    "{n} wakes pending:": "{n} Weckzeiten stehen aus:",
    "Next check in {time}.": "Nächste Prüfung in {time}.",
    "Next check now.": "Nächste Prüfung jetzt.",
    "About to ask the agent whether the task is finished.": (
        "Gleich wird die Kreatur gefragt, ob die Aufgabe erledigt ist."
    ),
    "Nothing is scheduled.": "Nichts geplant.",
    "in {time}": "in {time}",
    "{time} overdue": "seit {time} fällig",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list] zeigt die behaltenen Desktops, /computer reset beginnt den Desktop dieser Kreatur neu, /computer delete <id> entfernt einen"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): (
        "Dieser Desktop gehört dir und beginnt nicht von vorn; melde ihn in den Einstellungen unter „Computer und Browser“ ab."
    ),
    "The next use starts a new desktop.": (
        "Beim nächsten Mal beginnt ein neuer Desktop."
    ),
    "No desktop is kept.": "Kein Desktop wird aufbewahrt.",
    "There is no desktop {name!r}.": "Es gibt keinen Desktop {name!r}.",
    "{name} is deleted.": "{name} ist gelöscht.",
    "size unknown": "Größe unbekannt",
    "session {id}": "Sitzung {id}",
    "No model is connected": "Kein Modell ist verbunden",
    "Model profile not found: {name}. Did you mean {names}?": (
        "Kein Modell heißt „{name}“. Ist {names} gemeint?"
    ),
    "Model profile not found: {name}": "Kein Modell heißt „{name}“.",
    "The service of the model cannot be reached": "Der Dienst des Modells ist nicht erreichbar",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "Verbinde eins mit {command} und schick die Nachricht noch einmal. Das Gespräch bleibt erhalten."
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "Der Dienst von {service} hat die Anfrage und hat noch nicht zu antworten begonnen"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "Der Dienst von {service} arbeitet und hat noch nicht zu antworten begonnen"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "Das Modell von {service} denkt nach und hat noch nicht zu antworten begonnen"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "Der Dienst von {service} hat nicht geantwortet und wird noch einmal gefragt, Versuch {n} von {of}"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "Der Dienst von {service} antwortet nicht.",
    "The service of {service} does not answer {who}.": "Der Dienst von {service} antwortet {who} nicht.",
    "Trying again at {time} ({nth} of {of}).": "Nächster Versuch um {time} ({nth} von {of}).",
    "Trying again at {time} (try {nth}).": "Nächster Versuch um {time} (Versuch {nth}).",
    "The conversation could not be compacted; it is unchanged": "Das Gespräch ließ sich nicht verdichten; es ist unverändert",
    "The service answers again at {time}.": "Der Dienst antwortet wieder ab {time}.",
}
