"""Build a SQLite database (with FTS5) from the VC2 F-10 curriculum CSVs.

Usage: python build_vc2_db.py "<folder with the CSVs>" vc2.db
Source: VCAA Victorian Curriculum F-10 v2.0 (CC BY-NC) - keep attribution.
"""
import sys, glob, sqlite3, pandas as pd
from pathlib import Path

folder, out = Path(sys.argv[1]), Path(sys.argv[2])
K = "Content description code"

def load(pattern):
    f = next(folder.glob(pattern))
    # line 1 = copyright URL, line 2 = blank, line 3 = header
    df = pd.read_csv(f, skiprows=2, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df = df.apply(lambda c: c.str.strip())
    return df[df[K] != ""]          # drops the trailing copyright footer

main = load("VC2_AS-CD-Elab_*.csv")
ccp  = load("VC2_AS-CD-Elab-CCP_*.csv")
ccp_ref = pd.read_csv(next(folder.glob("VC2_CCP_*.csv")), skiprows=2, dtype=str,
                      keep_default_na=False, encoding="utf-8-sig")
ccp_ref = ccp_ref[ccp_ref["Organising idea code"] != ""]

# ---- 1. content descriptions: one row per code ------------------------------
def join_unique(s): return " | ".join(dict.fromkeys(x for x in s if x))
cd = (main.groupby(K).agg(
        learning_area=("Learning area/Capability", "first"),
        disciplines=("Discipline/Language", join_unique),   # Arts F-D codes are shared
        level=("Level/Band", "first"),
        sequence=("Sequence", "first"),
        pathway=("Pathway", "first"),
        strand=("Strand", join_unique),
        sub_strand=("Sub-strand", join_unique),
        stem=("Content description stem", "first"),
        description=("Content description", "first"),
        achievement_standard=("Achievement standard", join_unique))
      .reset_index().rename(columns={K: "code"}))

# ---- 2. elaborations: handle the heading rows + Arts duplication ------------
# Arts Foundation A-D elaborations are grouped under headings ("Dance", "Drama"...)
# that appear as rows in the Elaboration column, repeated once per discipline.
headings = set(main.loc[main["Learning area/Capability"] == "The Arts", "Discipline/Language"]) - {""}
rows = []
for code, g in main.groupby(K, sort=False):
    group = ""
    for e in g["Elaboration"]:
        if e in headings and g["Learning area/Capability"].iat[0] == "The Arts" \
           and g["Level/Band"].iat[0].startswith("Foundation Level"):
            group = e; continue
        rows.append((code, group, e))
el = pd.DataFrame(rows, columns=["code", "group_heading", "text"]).drop_duplicates()
el["id"] = range(1, len(el) + 1)

# ---- 3. CCP tags (many-to-many) ---------------------------------------------
tags = ccp.loc[ccp["Organising idea code"] != "",
               [K, "Elaboration", "Organising idea code"]].drop_duplicates()
tags.columns = ["code", "text", "ccp_code"]
tags = tags.merge(el[["id", "code", "text"]], on=["code", "text"]).rename(columns={"id": "elaboration_id"})
tags = tags[["elaboration_id", "ccp_code"]].drop_duplicates()
ccp_ref = ccp_ref.rename(columns={"Cross-curriculum priority": "priority",
        "Organising idea set": "idea_set", "Organising idea code": "code",
        "Organising idea": "idea"})

# ---- 4. write SQLite --------------------------------------------------------
out.unlink(missing_ok=True)
con = sqlite3.connect(out)
cd.to_sql("content_description", con, index=False)
el.to_sql("elaboration", con, index=False)
tags.to_sql("elaboration_ccp", con, index=False)
ccp_ref.to_sql("ccp", con, index=False)
con.executescript("""
CREATE UNIQUE INDEX ux_cd ON content_description(code);
CREATE INDEX ix_cd_area_level ON content_description(learning_area, level);
CREATE INDEX ix_el_code ON elaboration(code);
CREATE VIRTUAL TABLE search USING fts5(code UNINDEXED, learning_area, level, body, tokenize='porter unicode61');
""")
con.execute("""
INSERT INTO search(code, learning_area, level, body)
SELECT c.code, c.learning_area, c.level,
       c.learning_area||' '||c.disciplines||' '||c.level||' '||c.strand||' '||c.sub_strand||' '||
       c.stem||' '||c.description||' '||COALESCE((SELECT group_concat(text,' ') FROM elaboration e WHERE e.code=c.code),'')
FROM content_description c""")
con.commit()

# ---- 5. sanity checks -------------------------------------------------------
q = lambda s: con.execute(s).fetchone()[0]
print("content descriptions:", q("select count(*) from content_description"))
print("elaborations:", q("select count(*) from elaboration"))
print("elaborations with CCP tags:", q("select count(distinct elaboration_id) from elaboration_ccp"))
print("codes with no elaboration:", q("select count(*) from content_description where code not in (select code from elaboration)"))
print("empty descriptions:", q("select count(*) from content_description where description=''"))
