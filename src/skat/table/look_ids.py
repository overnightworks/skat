"""The ids of the looks a table is drawn in."""

from typing import Final

from skat.table.records import TableStyle

# The look a table has when it is opened and the one a page draws for a style it does not know.
DEFAULT_TABLE_STYLE: Final = TableStyle.KLASSIK.value

# What an id of a look or of an object a look draws may be: the length and the alphabet bound what an id can say where
# it is shown, sent to an agent and stored.
LOOK_ID_PATTERN: Final = r"^[a-z][a-z0-9-]{0,31}$"
