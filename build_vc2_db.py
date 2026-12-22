import pandas as pd
import sqlite3
from pathlib import Path

out = Path("vc2.db")

df = pd.read_csv('VC2-full-curriculum-(CSV-only)/VC2 full curriculum (CSV only)/VC2_AS-CD-Elab-CCP_20-10-2026.csv', skiprows=2, skipfooter=1, dtype=str, keep_default_na=False)
ccp_ref = pd.read_csv('VC2-full-curriculum-(CSV-only)/VC2 full curriculum (CSV only)/VC2_CCP_20-10-2026.csv', skiprows=2, skipfooter=1, dtype=str, keep_default_na=False)


def join_unique(s): 
    return " | ".join(dict.fromkeys(x for x in s if x))

cd = (df.groupby('Content description code').agg(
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
)
cd = cd.reset_index().rename(columns={"Content description code": "code"})


headings = set(df.loc[df["Learning area/Capability"] == "The Arts", "Discipline/Language"]) - {""}
rows = []
for code, g in df.groupby("Content description code", sort=False):
    group = ""
    for e in g["Elaboration"]:
        if e in headings and g["Learning area/Capability"].iat[0] == "The Arts" \
           and g["Level/Band"].iat[0].startswith("Foundation Level"):
            group = e; continue
        rows.append((code, group, e))
el = pd.DataFrame(rows, columns=["code", "group_heading", "text"]).drop_duplicates()
el["id"] = range(1, len(el) + 1)


tags = df.loc[df["Organising idea code"] != "",
               ["Content description code", "Elaboration", "Organising idea code"]].drop_duplicates()
tags.columns = ["code", "text", "ccp_code"]
tags = tags.merge(el[["id", "code", "text"]], on=["code", "text"]).rename(columns={"id": "elaboration_id"})
tags = tags[["elaboration_id", "ccp_code"]].drop_duplicates()
ccp_ref = ccp_ref.rename(columns={"Cross-curriculum priority": "priority",
        "Organising idea set": "idea_set", "Organising idea code": "code",
        "Organising idea": "idea"})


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