"""The ids of the looks a table is drawn in."""

from typing import Final, NewType

# A look's style id: the store keeps it and the page draws the default look where no manifest names it.
StyleId = NewType("StyleId", str)

# The look a table has when it is opened and the one a page draws for a style it does not know.
DEFAULT_TABLE_STYLE: Final = StyleId("klassik")

# What an id of a look or of an object a look draws may be: the length and the alphabet bound what an id can say where
# it is shown, sent to an agent and stored.
LOOK_ID_PATTERN: Final = r"^[a-z][a-z0-9-]{0,31}$"
