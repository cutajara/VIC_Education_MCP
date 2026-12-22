"""Plain functions over the VC2 database. No MCP code in here."""
import re
import sqlite3
from pathlib import Path
from stop_words import get_stop_words

DB_PATH = Path(__file__).with_name("vc2.db")

ATTRIBUTION = (
    "Source: Victorian Curriculum F-10 Version 2.0, VCAA, "
    "licensed CC BY-NC 3.0 AU. Not endorsed by VCAA."
)

MAX_LIMIT = 25
LIST_CAP = 120          # max content descriptions returned by list_content


class CurriculumError(ValueError):
    """A problem with the caller's input. The message is written for an agent to read."""


# ---------------------------------------------------------------- database

def connect() -> sqlite3.Connection:
    # Read-only: this server never writes.
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


# ---------------------------------------------------------------- levels

def _level_sort_key(level: str):
    """Order levels the way a teacher would read them (not alphabetically)."""
    if level.startswith("Foundation Level"):          # Foundation Level A-D
        return (0, level)
    if level == "Foundation":
        return (1, "")
    if level.startswith("Foundation to"):
        return (2, level)
    m = re.match(r"Levels? (\d+)", level)              # "Level 3", "Levels 3 and 4", "Level 10A"
    if m:
        return (3, int(m.group(1)), "and" in level, level)
    return (9, level)                                  # Languages: "Level A1", "Level BL"...


def _level_span(label: str):
    """(first, last) year level a label covers, or None if it isn't a plain numeric label."""
    m = re.fullmatch(r"Levels? (\d+)(?: and (\d+))?", label)
    if m:
        a = int(m.group(1))
        return a, int(m.group(2) or a)
    if label == "Foundation":
        return 0, 0
    if label == "Foundation to Level 2":
        return 0, 2
    return None


def resolve_levels(level: str, con: sqlite3.Connection, learning_area: str | None = None) -> list[str]:
    """Turn 'Year 5', 'Level 5', 'Prep', 'Levels 5 and 6'... into the level labels in the data."""
    sql, args = "SELECT DISTINCT level FROM content_description", []
    if learning_area:
        sql += " WHERE learning_area = ?"
        args.append(learning_area)
    valid = sorted((r[0] for r in con.execute(sql, args)), key=_level_sort_key)

    s = level.strip().lower()
    for v in valid:                                    # 1. exact label
        if v.lower() == s:
            return [v]

    s = re.sub(r"\b(year|yr|grade|level|levels)\b", "", s).strip()
    if s in {"f", "foundation", "prep", "prep/foundation", "kinder", "0"}:
        n = 0
    elif re.fullmatch(r"\d+", s):
        n = int(s)
    else:
        n = None

    if n is not None:                                  # 2. a single year level
        hits = [v for v in valid if (sp := _level_span(v)) and sp[0] <= n <= sp[1]]
        if hits:
            return hits

    where = f" in {learning_area}" if learning_area else ""
    raise CurriculumError(
        f"Unknown level '{level}'{where}. Valid levels: " + "; ".join(valid)
        + ". Year numbers like 'Year 5' are also accepted."
    )


# ---------------------------------------------------------------- learning areas

_AREA_ALIASES = {
    "maths": "Mathematics", "math": "Mathematics",
    "pe": "Health and Physical Education", "hpe": "Health and Physical Education",
    "health": "Health and Physical Education", "arts": "The Arts", "art": "The Arts",
    "tech": "Technologies", "technology": "Technologies",
    "lote": "Languages", "language": "Languages",
    "hass": "Humanities", "ccap": "Critical and Creative Thinking",
}


def resolve_area(name: str, con: sqlite3.Connection) -> str:
    valid = [r[0] for r in con.execute("SELECT DISTINCT learning_area FROM content_description ORDER BY 1")]
    s = name.strip().lower()
    for v in valid:
        if v.lower() == s:
            return v
    if s in _AREA_ALIASES:
        return _AREA_ALIASES[s]
    hits = [v for v in valid if s and s in v.lower()]
    if len(hits) == 1:
        return hits[0]
    raise CurriculumError(f"Unknown learning area '{name}'. Valid learning areas: " + "; ".join(valid))


def list_learning_areas(learning_area: str | None = None) -> dict:
    """Overview of what the curriculum contains and which filter values are valid."""
    with connect() as con:
        area = resolve_area(learning_area, con) if learning_area else None
        rows = con.execute(
            """
            SELECT learning_area, disciplines, level, strand, COUNT(*) AS n
            FROM content_description
            WHERE (? IS NULL OR learning_area = ?)
            GROUP BY learning_area, disciplines, level, strand
            """,
            (area, area),
        ).fetchall()

    areas: dict[str, dict] = {}
    for r in rows:
        a = areas.setdefault(
            r["learning_area"],
            {"disciplines": set(), "levels": set(), "strands": set(), "content_descriptions": 0},
        )
        a["disciplines"].update(d for d in r["disciplines"].split(" | ") if d)
        a["levels"].add(r["level"])
        a["strands"].update(s for s in r["strand"].split(" | ") if s)
        a["content_descriptions"] += r["n"]

    return {
        "learning_areas": [
            {
                "name": name,
                "content_descriptions": a["content_descriptions"],
                "disciplines": sorted(a["disciplines"]),
                "levels": sorted(a["levels"], key=_level_sort_key),
                "strands": sorted(a["strands"]),
            }
            for name, a in sorted(areas.items())
        ],
        "attribution": ATTRIBUTION,
    }


# ---------------------------------------------------------------- search

_STOPWORDS = {"a", "an", "and", "or", "not", "the", "of", "in", "on", "for", "to", "is", "are", "what", "how", "do", "does"}


def _fts_query(text: str, op: str) -> str:
    """Make arbitrary user text safe for FTS5: quote every word, join with AND/OR."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", text.lower()) if w not in _STOPWORDS]
    return f" {op} ".join(f'"{w}"' for w in words)


def remove_stop_words(text: str)->str:

    stop_words = set(get_stop_words('en'))

    filtered = [w for w in text.lower().split() if w not in stop_words]
    if len(filtered) ==0:
        stripped_query = text # if all words are stop words then just return orginal string
        
    else:
        stripped_query = ' '.join(filtered)
        
    return stripped_query

def search_curriculum(query: str, learning_area: str | None = None,
                      level: str | None = None, limit: int = 10,
                      remove_query_stopwords = True) -> dict:
    limit = max(1, min(limit, MAX_LIMIT))
    
    if remove_query_stopwords:
        query = remove_stop_words(query)
    
    if not _fts_query(query, "AND"):
        raise CurriculumError("Query is empty. Give a few words, e.g. 'adding fractions' or 'photosynthesis'.")

    with connect() as con:
        area = resolve_area(learning_area, con) if learning_area else None
        levels = resolve_levels(level, con, area) if level else None

        where, args = [], []
        if area:
            where.append("d.learning_area = ?")
            args.append(area)
        if levels:
            where.append(f"d.level IN ({','.join('?' * len(levels))})")
            args += levels
        extra = (" AND " + " AND ".join(where)) if where else ""

        sql = f"""
            SELECT d.code, d.learning_area, d.disciplines, d.level, d.strand, d.sub_strand,
                   d.description,
                   snippet(search, 3, '[', ']', '…', 24) AS snippet
            FROM search JOIN content_description d ON d.code = search.code
            WHERE search MATCH ? {extra}
            ORDER BY bm25(search)
            LIMIT ?
        """
        matched = "all words"
        rows = con.execute(sql, [_fts_query(query, "AND"), *args, limit]).fetchall()
        if not rows:                                   # fall back to any word
            matched = "any word"
            rows = con.execute(sql, [_fts_query(query, "OR"), *args, limit]).fetchall()

    return {
        "query": query,
        "matched": matched,
        "filters": {"learning_area": area, "levels": levels},
        "count": len(rows),
        "results": [
            {
                "code": r["code"],
                "learning_area": r["learning_area"],
                "disciplines": r["disciplines"],
                "level": r["level"],
                "strand": r["strand"],
                "description": r["description"],
                "match_snippet": r["snippet"],
            }
            for r in rows
        ],
        "attribution": ATTRIBUTION,
    }


# ---------------------------------------------------------------- one content description

def get_content_description(code: str, include_elaborations: bool = True) -> dict:
    code = code.strip().upper()
    with connect() as con:
        d = con.execute("SELECT * FROM content_description WHERE code = ?", (code,)).fetchone()
        if d is None:
            near = [r[0] for r in con.execute(
                "SELECT code FROM content_description WHERE code LIKE ? LIMIT 8", (code[:-2] + "%",))]
            hint = f" Similar codes: {', '.join(near)}." if near else " Use search_curriculum to find codes."
            raise CurriculumError(f"No content description with code '{code}'.{hint}")

        out = {
            "code": d["code"],
            "learning_area": d["learning_area"],
            "disciplines": d["disciplines"],
            "level": d["level"],
            "sequence": d["sequence"],
            "pathway": d["pathway"],
            "strand": d["strand"],
            "sub_strand": d["sub_strand"],
            "stem": d["stem"],
            "description": d["description"],
        }
        out = {k: v for k, v in out.items() if v}      # drop empty fields

        if include_elaborations:
            els = con.execute(
                "SELECT group_heading, text FROM elaboration WHERE code = ? ORDER BY id", (code,)
            ).fetchall()
            out["elaborations"] = [
                {"group": e["group_heading"], "text": e["text"]} if e["group_heading"] else e["text"]
                for e in els
            ]
            tags = con.execute(
                """
                SELECT DISTINCT r.priority, r.idea_set
                FROM elaboration e
                JOIN elaboration_ccp t ON t.elaboration_id = e.id
                JOIN ccp r ON r.code = t.ccp_code
                WHERE e.code = ? ORDER BY r.priority, r.idea_set
                """, (code,)).fetchall()
            priorities: dict[str, list[str]] = {}
            for t in tags:
                priorities.setdefault(t["priority"], []).append(t["idea_set"])
            if priorities:
                out["cross_curriculum_priorities"] = priorities

    out["attribution"] = ATTRIBUTION
    return out


# ---------------------------------------------------------------- browse a level

def _like(term: str) -> str:
    return f"%{term.strip().lower()}%"


def list_content(learning_area: str, level: str, strand: str | None = None,
                 discipline: str | None = None) -> dict:
    with connect() as con:
        area = resolve_area(learning_area, con)
        levels = resolve_levels(level, con, area)
        rows = con.execute(
            f"""
            SELECT code, level, disciplines, strand, sub_strand, sequence, pathway, description
            FROM content_description
            WHERE learning_area = ? AND level IN ({','.join('?' * len(levels))})
              AND (? IS NULL OR lower(strand || ' ' || sub_strand) LIKE ?)
              AND (? IS NULL OR lower(disciplines) LIKE ?)
            ORDER BY strand, sub_strand, code
            """,
            [area, *levels, strand, _like(strand or ""), discipline, _like(discipline or "")],
        ).fetchall()

    total = len(rows)
    by_strand: dict[str, list[dict]] = {}
    for r in rows[:LIST_CAP]:
        item = {"code": r["code"], "level": r["level"], "sub_strand": r["sub_strand"],
                "description": r["description"]}
        for k in ("disciplines", "sequence", "pathway"):
            if r[k]:
                item[k] = r[k]
        item = {k: v for k, v in item.items() if v}
        by_strand.setdefault(r["strand"] or "(no strand)", []).append(item)

    out = {
        "learning_area": area,
        "levels": levels,
        "total_matches": total,
        "by_strand": by_strand,
        "attribution": ATTRIBUTION,
    }
    if total > LIST_CAP:
        out["truncated"] = f"Showing {LIST_CAP} of {total}. Add a strand or discipline filter to narrow."
    return out


# ---------------------------------------------------------------- achievement standard

def get_achievement_standard(learning_area: str, level: str, discipline: str | None = None) -> dict:
    with connect() as con:
        area = resolve_area(learning_area, con)
        levels = resolve_levels(level, con, area)
        rows = con.execute(
            f"""
            SELECT DISTINCT level, disciplines, sequence, pathway, achievement_standard
            FROM content_description
            WHERE learning_area = ? AND level IN ({','.join('?' * len(levels))})
              AND (? IS NULL OR lower(disciplines) LIKE ?)
            """,
            [area, *levels, discipline, _like(discipline or "")],
        ).fetchall()

    if not rows:
        raise CurriculumError(
            f"No achievement standard found for {area}, {level}"
            + (f", discipline '{discipline}'" if discipline else "")
            + ". Check valid disciplines with list_learning_areas."
        )
    rows = sorted(rows, key=lambda r: (_level_sort_key(r["level"]), r["disciplines"], r["sequence"], r["pathway"]))
    standards = []
    for r in rows:
        s = {"level": r["level"], "disciplines": r["disciplines"], "sequence": r["sequence"],
             "pathway": r["pathway"], "achievement_standard": r["achievement_standard"]}
        standards.append({k: v for k, v in s.items() if v})
    out = {"learning_area": area, "standards": standards, "attribution": ATTRIBUTION}
    if len(standards) > 6:
        out["note"] = "Many standards matched; pass a discipline to narrow the result."
    return out


# ---------------------------------------------------------------- progression

def get_progression(learning_area: str, strand: str, sub_strand: str | None = None,
                    discipline: str | None = None, max_chars: int = 220) -> dict:
    with connect() as con:
        area = resolve_area(learning_area, con)
        rows = con.execute(
            """
            SELECT code, level, disciplines, strand, sub_strand, sequence, pathway, description
            FROM content_description
            WHERE learning_area = ?
              AND lower(strand) LIKE ?
              AND (? IS NULL OR lower(sub_strand) LIKE ?)
              AND (? IS NULL OR lower(disciplines) LIKE ?)
            """,
            [area, _like(strand), sub_strand, _like(sub_strand or ""), discipline, _like(discipline or "")],
        ).fetchall()
        if not rows:
            strands = [r[0] for r in con.execute(
                "SELECT DISTINCT strand FROM content_description WHERE learning_area = ? ORDER BY 1", (area,))]
            filters = f"strand '{strand}'" + (f", sub-strand '{sub_strand}'" if sub_strand else "") \
                      + (f", discipline '{discipline}'" if discipline else "")
            raise CurriculumError(
                f"No content in {area} matching {filters}. Strands: " + "; ".join(strands)
                + ". Not every learning area has sub-strands or disciplines."
            )

    rows = sorted(rows, key=lambda r: (_level_sort_key(r["level"]), r["sequence"], r["pathway"], r["code"]))
    by_level: dict[str, list[dict]] = {}
    for r in rows:
        text = r["description"]
        if len(text) > max_chars:
            text = text[:max_chars].rsplit(" ", 1)[0] + "…"
        item = {"code": r["code"], "sub_strand": r["sub_strand"], "description": text}
        for k in ("disciplines", "sequence", "pathway"):
            if r[k]:
                item[k] = r[k]
        item = {k: v for k, v in item.items() if v}
        by_level.setdefault(r["level"], []).append(item)

    return {
        "learning_area": area,
        "strand": strand,
        "note": f"Descriptions are shortened to ~{max_chars} characters; use get_content_description for full text.",
        "by_level": by_level,
        "attribution": ATTRIBUTION,
    }
