"""The script in English."""

from typing import Any

WORDS: dict[str, Any] = {
    "files": {
        "meeting-notes.txt": (
            "Team meeting, 12 March\n"
            "\n"
            "The next meeting is on Wednesday. Somebody has to book the room.\n"
            "Robin waits for a reply about the fair.\n"
            "The quote still has last year's prices and needs an update.\n"
            "The photos of the fair must be backed up and handed in by Friday.\n"
            "We don't know the delivery date. Ask for it.\n"
            "\n"
            "See you all on Thursday.\n"
        ),
        "todo.txt": ("Old list, not kept up. Look at the meeting notes instead.\n"),
        "photos.csv": (
            "file,place\n"
            "fair-01.jpg,entrance\n"
            "fair-02.jpg,stand\n"
            "fair-03.jpg,talk\n"
        ),
    },
    "list_file": "list.md",
    "send_look": ("What is in this folder?"),
    "look": (
        "There are three files: `meeting-notes.txt`, `todo.txt` and `photos.csv`. The notes hold several open tasks. Shall I turn them into a list?"
    ),
    "send_list": ("Yes, write the open tasks into list.md"),
    "list": (
        "- [ ] Book the meeting room\n"
        "- [ ] Reply to Robin\n"
        "- [ ] Update the quote\n"
        "- [ ] Back up the photos\n"
        "- [ ] Ask for the delivery date\n"
    ),
    "written": ("Done. Five tasks are in `list.md`."),
    "not_written": (
        "All right, I don't write it. Here is the list instead:\n"
        "\n"
        "- [ ] Book the meeting room\n"
        "- [ ] Reply to Robin\n"
        "- [ ] Update the quote\n"
        "- [ ] Back up the photos\n"
        "- [ ] Ask for the delivery date\n"
    ),
    "send_review": ("Ask reviewer in the review channel to check the list"),
    "please": (
        "I found five open tasks in meeting-notes.txt: the room, Robin, the quote, the photos, the delivery date. Please check that."
    ),
    "asked": ("I asked reviewer in #review. The answer arrives there."),
    "found": (
        "One task is missing: hand in the photos by Friday. And the notes name two days for the next meeting, Wednesday and Thursday."
    ),
    "answered": ("I checked the list and answered in #review."),
    "heard": (
        "reviewer found a task I missed, and noticed that the notes name two different days for the meeting. A second pair of eyes helps."
    ),
    "send_check": ("Run the long check in the background"),
    "checking": (
        "The check runs in the background and takes a minute. You can go on talking to me."
    ),
    "send_meanwhile": ("While it runs: what should I do first today?"),
    "meanwhile": (
        "Reply to Robin first. The others can only plan once that is settled."
    ),
    "checked": ("The check in the background is done. All files are fine."),
    "free": (
        "This is the demo: my answers were written beforehand. Connect a model to ask your own questions."
    ),
}
