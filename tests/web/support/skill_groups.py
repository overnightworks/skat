"""The tools the front's skills name, one place for what "a tool a skill names" means."""

from skat.web.mcp import table_skills


def tools_named_by_skills() -> set[str]:
    return {name for skill in table_skills().values() for name in skill.entry.tools}
