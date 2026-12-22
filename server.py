from functools import wraps

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

import curriculum

mcp = FastMCP("Victorian Curriculum")


def friendly(fn):
    """Turn our input errors into tool errors the agent can read and act on."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except curriculum.CurriculumError as e:
            raise ToolError(str(e)) from None
    return wrapper


@mcp.tool()
@friendly
def list_learning_areas(learning_area: str | None = None) -> dict:
    """List the learning areas in the Victorian Curriculum F-10 (Version 2.0),
    with the valid levels, strands and disciplines for each.

    Call this first to discover valid values for the `learning_area`, `level`,
    `strand` and `discipline` filters used by the other tools. Pass `learning_area`
    to get just one area (the full list is long because of Languages).
    Does not return curriculum content itself; use search_curriculum for that.
    """
    return curriculum.list_learning_areas(learning_area)


@mcp.tool()
@friendly
def search_curriculum(query: str, learning_area: str | None = None,
                      level: str | None = None, limit: int = 10, remove_query_stopwords = True) -> dict:
    """Search Victorian Curriculum content descriptions by topic, using the
    curriculum's own wording and its classroom examples (elaborations).

    Use for questions like "what is taught about fractions in Level 3?" or
    "where does the curriculum cover photosynthesis?". Returns ranked matches
    with codes, levels and short snippets; call get_content_description with a
    code for the full record. `level` accepts "Year 5", "Level 5" or "Foundation".
    Optional filters: learning_area (e.g. "Mathematics"), level. Max 25 results, 
    remove_query_stopwords removed stop words from the query string by default    
    
    """
    return curriculum.search_curriculum(query, learning_area, level, limit, remove_query_stopwords)


@mcp.tool()
@friendly
def get_content_description(code: str, include_elaborations: bool = True) -> dict:
    """Get one content description by its code (e.g. "VC2M3N03"), including its
    elaborations (illustrative classroom examples, not mandatory requirements)
    and the cross-curriculum priorities it connects to.

    Use after search_curriculum or list_content when you need the full detail.
    Set include_elaborations=false for just the description.
    """
    return curriculum.get_content_description(code, include_elaborations)


@mcp.tool()
@friendly
def list_content(learning_area: str, level: str,
                 strand: str | None = None, discipline: str | None = None) -> dict:
    """List all content descriptions for a learning area at a level, grouped by strand.

    Use for "what does Level 4 Science cover?". Returns codes and descriptions
    without elaborations. `level` accepts "Year 4" or "Level 4"; banded areas
    (e.g. Science: "Levels 3 and 4") are matched automatically. Optionally filter
    by strand/sub-strand text or discipline (e.g. History, Music, French).
    Large results are capped; add a filter to narrow.
    """
    return curriculum.list_content(learning_area, level, strand, discipline)


@mcp.tool()
@friendly
def get_achievement_standard(learning_area: str, level: str, discipline: str | None = None) -> dict:
    """Get the achievement standard: the description of what students are expected
    to know and be able to do by the end of a level.

    Use for "what should a Year 5 student be able to do in Maths?". Optionally pass a
    discipline (e.g. "Geography", "Drama", "Italian") for areas that have several.
    """
    return curriculum.get_achievement_standard(learning_area, level, discipline)


@mcp.tool()
@friendly
def get_progression(learning_area: str, strand: str, sub_strand: str | None = None,
                    discipline: str | None = None) -> dict:
    """Show how a strand develops across levels, in order from Foundation to Level 10.

    Use for "how does fractions/algebra/writing develop through school?". `strand`
    is matched as text (e.g. "Number", "Algebra", "Literacy"); narrow with
    `sub_strand` or `discipline` for long strands. Descriptions are shortened;
    call get_content_description for the full text of any code.
    """
    return curriculum.get_progression(learning_area, strand, sub_strand, discipline)


if __name__ == "__main__":
    mcp.run()
