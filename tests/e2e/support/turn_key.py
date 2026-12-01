import json
from typing import TYPE_CHECKING

from tests.e2e.support.tables import expect_the_table_shown

if TYPE_CHECKING:
    from playwright.sync_api import Page

SETTINGS_KEY = "skat.settings"


def let_it_move(person: Page, motion_set: str = "verspielt") -> Page:
    """The page moves in `motion_set` although its device asks for less, from the reload this makes on."""
    stored = {"replayMotion": True, "motionSet": motion_set}
    person.add_init_script(f"localStorage.setItem({SETTINGS_KEY!r}, {json.dumps(json.dumps(stored))})")
    person.reload()
    expect_the_table_shown(person)
    return person
