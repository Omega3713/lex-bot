import re

def parse_team_query(query: str | None) -> list[str]:
    """Splits 'Tomoka, Dokuro' or 'Magneto / Storm / Sentinel' into ['tomoka', 'dokuro']."""
    if not query:
        return []
    return [part.strip() for part in re.split(r"[,/]", query) if part.strip()]

def team_matches(required_parts: list[str], team_lower: list[str]) -> bool:
    """Returns True if every requested character/assist in required_parts matches a member on team_lower."""
    return all(any(req.lower() in member for member in team_lower) for req in required_parts)