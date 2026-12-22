"""Tests for curriculum.py. Run from the project folder with:  pytest -v

These run against the real vc2.db, so a few counts (12 learning areas, 3465
content descriptions) will need updating when you load a new curriculum version.
"""
import pytest

import curriculum as c


@pytest.fixture(scope="module")
def con():
    with c.connect() as con:
        yield con


# ---------------------------------------------------------------- database

def test_connection_is_read_only(con):
    with pytest.raises(Exception):
        con.execute("DELETE FROM content_description")


def test_expected_row_counts(con):
    assert con.execute("SELECT COUNT(*) FROM content_description").fetchone()[0] == 3465
    assert con.execute("SELECT COUNT(DISTINCT learning_area) FROM content_description").fetchone()[0] == 12


def test_every_content_description_has_elaboration_and_standard(con):
    assert con.execute(
        "SELECT COUNT(*) FROM content_description WHERE code NOT IN (SELECT code FROM elaboration)"
    ).fetchone()[0] == 0
    assert con.execute(
        "SELECT COUNT(*) FROM content_description WHERE achievement_standard = ''"
    ).fetchone()[0] == 0


# ---------------------------------------------------------------- level sorting

def test_level_sort_order():
    levels = ["Level 10", "Level 2", "Levels 3 and 4", "Level 3", "Foundation",
              "Foundation Level B", "Foundation Level A", "Foundation to Level 2", "Level A1"]
    assert sorted(levels, key=c._level_sort_key) == [
        "Foundation Level A", "Foundation Level B", "Foundation",
        "Foundation to Level 2", "Level 2", "Level 3", "Levels 3 and 4", "Level 10", "Level A1",
    ]


@pytest.mark.parametrize("label,span", [
    ("Level 3", (3, 3)),
    ("Levels 3 and 4", (3, 4)),
    ("Foundation", (0, 0)),
    ("Foundation to Level 2", (0, 2)),
    ("Level 10A", None),
    ("Level A1", None),
])
def test_level_span(label, span):
    assert c._level_span(label) == span


# ---------------------------------------------------------------- resolve_levels

@pytest.mark.parametrize("text,area,expected", [
    ("Year 5", "Mathematics", ["Level 5"]),
    ("year 5", "Mathematics", ["Level 5"]),
    ("Level 5", "Mathematics", ["Level 5"]),
    ("5", "Mathematics", ["Level 5"]),
    ("Prep", "Mathematics", ["Foundation"]),
    ("Foundation", "Mathematics", ["Foundation"]),
    ("Year 4", "Science", ["Levels 3 and 4"]),        # banded area
    ("Year 1", "Science", ["Foundation to Level 2"]),
    ("Prep", "Science", ["Foundation to Level 2"]),
    ("Levels 5 and 6", "Science", ["Levels 5 and 6"]),  # exact label wins
    ("Level 10A", "Mathematics", ["Level 10A"]),       # only reachable by exact label
])
def test_resolve_levels(con, text, area, expected):
    assert c.resolve_levels(text, con, area) == expected


def test_resolve_levels_without_area_can_return_several(con):
    assert len(c.resolve_levels("Year 4", con)) >= 2   # "Level 4" and "Levels 3 and 4"...


def test_resolve_levels_error_lists_valid_values(con):
    with pytest.raises(c.CurriculumError) as e:
        c.resolve_levels("Year 15", con, "Mathematics")
    assert "Valid levels" in str(e.value) and "Level 10A" in str(e.value)


# ---------------------------------------------------------------- resolve_area

@pytest.mark.parametrize("text,expected", [
    ("Mathematics", "Mathematics"),
    ("mathematics", "Mathematics"),
    ("maths", "Mathematics"),
    ("PE", "Health and Physical Education"),
    ("arts", "The Arts"),
    ("physical", "Health and Physical Education"),     # unique substring
])
def test_resolve_area(con, text, expected):
    assert c.resolve_area(text, con) == expected


def test_resolve_area_unknown_lists_valid_areas(con):
    with pytest.raises(c.CurriculumError) as e:
        c.resolve_area("Underwater basket weaving", con)
    assert "Mathematics" in str(e.value)


# ---------------------------------------------------------------- list_learning_areas

def test_list_learning_areas_all():
    out = c.list_learning_areas()
    names = [a["name"] for a in out["learning_areas"]]
    assert len(names) == 12 and "Mathematics" in names
    assert out["attribution"] == c.ATTRIBUTION
    assert sum(a["content_descriptions"] for a in out["learning_areas"]) == 3465


def test_list_learning_areas_single_alias_and_level_order():
    (area,) = c.list_learning_areas("maths")["learning_areas"]
    assert area["name"] == "Mathematics"
    assert "Number" in area["strands"]
    assert area["levels"].index("Level 2") < area["levels"].index("Level 10")


def test_list_learning_areas_unknown():
    with pytest.raises(c.CurriculumError):
        c.list_learning_areas("nope")


# ---------------------------------------------------------------- fts query building

def test_fts_query_quotes_words_and_drops_stopwords():
    assert c._fts_query("adding the fractions", "AND") == '"adding" AND "fractions"'
    assert c._fts_query("cats OR dogs", "OR") == '"cats" OR "dogs"'


@pytest.mark.parametrize("nasty", ['"unclosed', "a AND (b", "x -y", "NEAR(a b)", "col:val", "*", "'; DROP TABLE x;--"])
def test_fts_query_output_is_safe_for_fts5(nasty):
    # Every remaining token must be a plain quoted word, so FTS5 can't choke on it.
    q = c._fts_query(nasty, "AND")
    assert all(tok.startswith('"') and tok.endswith('"') for tok in q.replace(" AND ", " ").split() if tok)


# ---------------------------------------------------------------- search_curriculum

def test_search_finds_known_code():
    out = c.search_curriculum("unit fractions", learning_area="Mathematics", level="Year 3")
    assert out["count"] > 0
    assert "VC2M3N03" in [r["code"] for r in out["results"]]
    assert out["filters"] == {"learning_area": "Mathematics", "levels": ["Level 3"]}


def test_search_filters_are_applied():
    out = c.search_curriculum("fractions", learning_area="Mathematics", level="Year 3", limit=25)
    assert {r["learning_area"] for r in out["results"]} == {"Mathematics"}
    assert {r["level"] for r in out["results"]} == {"Level 3"}


def test_search_limit_is_clamped():
    assert len(c.search_curriculum("students", limit=1000)["results"]) <= c.MAX_LIMIT
    assert len(c.search_curriculum("students", limit=0)["results"]) == 1


def test_search_falls_back_to_any_word():
    out = c.search_curriculum("photosynthesis zzzzqqq")
    assert out["matched"] == "any word" and out["count"] > 0


def test_search_no_results():
    out = c.search_curriculum("zzzzqqq")
    assert out["count"] == 0 and out["results"] == []


def test_search_empty_query_errors():
    with pytest.raises(c.CurriculumError):
        c.search_curriculum("the of and")


def test_search_survives_special_characters():
    assert c.search_curriculum('fractions "quoted" (brackets) -minus AND OR')["count"] >= 0


def test_search_result_shape():
    r = c.search_curriculum("fractions", limit=1)["results"][0]
    assert {"code", "learning_area", "level", "strand", "description", "match_snippet"} <= set(r)


# ---------------------------------------------------------------- get_content_description

def test_get_content_description_full_record():
    out = c.get_content_description("VC2M3N03")
    assert out["level"] == "Level 3" and out["strand"] == "Number"
    assert out["stem"] == "Students learn to:"
    assert len(out["elaborations"]) == 4
    assert out["attribution"] == c.ATTRIBUTION
    assert "sequence" not in out                       # empty fields are dropped


def test_get_content_description_is_case_and_space_insensitive():
    assert c.get_content_description("  vc2m3n03 ")["code"] == "VC2M3N03"


def test_get_content_description_without_elaborations():
    out = c.get_content_description("VC2M3N03", include_elaborations=False)
    assert "elaborations" not in out and "cross_curriculum_priorities" not in out


def test_get_content_description_unknown_code_suggests_similar():
    with pytest.raises(c.CurriculumError) as e:
        c.get_content_description("VC2M3N99")
    assert "VC2M3N03" in str(e.value)


def test_arts_foundation_elaborations_are_grouped():
    out = c.get_content_description("VC2AFAE01")
    groups = {e["group"] for e in out["elaborations"] if isinstance(e, dict)}
    assert {"Dance", "Drama", "Music"} <= groups


def test_cross_curriculum_priorities_are_grouped_by_priority():
    out = c.get_content_description("VC2AMA10C01")
    pri = out["cross_curriculum_priorities"]
    assert "Sustainability" in pri and isinstance(pri["Sustainability"], list)


# ---------------------------------------------------------------- list_content

def test_list_content_banded_area():
    out = c.list_content("Science", "Year 4", strand="Science Understanding")
    assert out["levels"] == ["Levels 3 and 4"]
    assert out["total_matches"] == 10
    assert list(out["by_strand"]) == ["Science Understanding"]


def test_list_content_groups_by_strand():
    out = c.list_content("Mathematics", "Level 3")
    assert {"Number", "Algebra"} <= set(out["by_strand"])
    assert sum(len(v) for v in out["by_strand"].values()) == out["total_matches"]


def test_list_content_discipline_filter():
    out = c.list_content("Humanities", "Year 8", discipline="History")
    items = [i for v in out["by_strand"].values() for i in v]
    assert items and all("History" in i["disciplines"] for i in items)


def test_list_content_truncates_large_results():
    out = c.list_content("Languages", "Year 4")           # many languages x strands
    assert out["total_matches"] > c.LIST_CAP
    assert "truncated" in out
    assert sum(len(v) for v in out["by_strand"].values()) == c.LIST_CAP


def test_list_content_bad_level():
    with pytest.raises(c.CurriculumError):
        c.list_content("Mathematics", "Year 15")


# ---------------------------------------------------------------- get_achievement_standard

def test_achievement_standard_maths_year_5():
    out = c.get_achievement_standard("Mathematics", "Year 5")
    (s,) = out["standards"]
    assert s["level"] == "Level 5"
    assert s["achievement_standard"].startswith("By the end of Level 5")


def test_achievement_standard_discipline_filter():
    out = c.get_achievement_standard("Humanities", "Year 8", discipline="History")
    assert [s["disciplines"] for s in out["standards"]] == ["History"]


def test_achievement_standard_no_match():
    with pytest.raises(c.CurriculumError):
        c.get_achievement_standard("Humanities", "Year 8", discipline="Underwater")


# ---------------------------------------------------------------- get_progression

def test_progression_is_ordered_by_level():
    out = c.get_progression("Mathematics", "Algebra")
    levels = list(out["by_level"])
    assert levels == sorted(levels, key=c._level_sort_key)
    assert levels[0].startswith("Foundation Level") and levels[-1] == "Level 10A"


def test_progression_truncates_descriptions():
    out = c.get_progression("Mathematics", "Number", max_chars=60)
    texts = [i["description"] for v in out["by_level"].values() for i in v]
    assert all(len(t) <= 61 for t in texts)            # 60 chars + the ellipsis


def test_progression_sub_strand_filter_narrows():
    full = c.get_progression("Science", "Science Understanding")
    narrow = c.get_progression("Science", "Science Understanding", sub_strand="biological")
    count = lambda o: sum(len(v) for v in o["by_level"].values())
    assert 0 < count(narrow) < count(full)


def test_progression_filter_with_no_match_explains_itself():
    with pytest.raises(c.CurriculumError) as e:
        c.get_progression("Mathematics", "Number", sub_strand="fractions")   # Maths has no sub-strands
    assert "sub-strand 'fractions'" in str(e.value)


def test_progression_unknown_strand_lists_strands():
    with pytest.raises(c.CurriculumError) as e:
        c.get_progression("Mathematics", "Knitting")
    assert "Algebra" in str(e.value)


def test_remove_stop_words():
    assert "seasons" == c.remove_stop_words("why do we have seasons")
    assert "seasons earth" == c.remove_stop_words("why do we have seasons on earth")
    assert "and" == c.remove_stop_words("and")