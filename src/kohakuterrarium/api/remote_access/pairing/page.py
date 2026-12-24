"""The page an unpaired device gets."""

from pathlib import Path

from kohakuterrarium.api.remote_access.static_page import read_page

PAGE, PAGE_HEADERS = read_page(Path(__file__).with_name("page.html"))

__all__ = ["PAGE", "PAGE_HEADERS"]
