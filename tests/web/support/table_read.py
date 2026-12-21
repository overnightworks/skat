"""The table as an agent reads it at /mcp against the table as the page's route answers it."""


def is_empty(value):
    """Whether a member is null, false or empty, an object whose every member is so included; a number never is."""
    if isinstance(value, dict):
        return all(is_empty(member) for member in value.values())
    return value is None or value is False or value == "" or value == []


def holds_no_empty_member(read):
    """The objects of `read`, those inside lists included, hold no null, false or empty member."""
    if isinstance(read, list):
        return all(holds_no_empty_member(element) for element in read)
    if isinstance(read, dict):
        return all(not is_empty(member) and holds_no_empty_member(member) for member in read.values())
    return True


def equals_the_page_where_it_holds_a_value(read, page):
    """Every value `read` holds equals the page's at the same path, a list in all its positions, and every member the
    page has that `read` leaves out is null, false or empty there.
    """
    if isinstance(read, dict) and isinstance(page, dict):
        return set(read) <= set(page) and all(
            equals_the_page_where_it_holds_a_value(read[key], page[key]) if key in read else is_empty(page[key])
            for key in page
        )
    if isinstance(read, list) and isinstance(page, list):
        return len(read) == len(page) and all(
            equals_the_page_where_it_holds_a_value(each, same) for each, same in zip(read, page, strict=True)
        )
    return read == page
