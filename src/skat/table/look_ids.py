"""The ids of the looks a table is drawn in."""

from typing import Final

from skat.table.records import TableStyle

# The look a table has when it is opened and the one a page draws for a style it does not know.
DEFAULT_TABLE_STYLE: Final = TableStyle.KLASSIK.value
