# Victorian Curriculum MCP

A [Model Context Protocol](https://modelcontextprotocol.io) server that makes the **Victorian Curriculum F–10 (Version 2.0)** searchable by AI agents. It is a hobby project built with [FastMCP](https://gofastmcp.com) over a read-only SQLite database.

Ask an agent things like:

- "What does the Victorian curriculum say about fractions in Year 3?"
- "How does algebra develop from Foundation to Year 10?"
- "What should a Year 8 student be able to do in History?"
- "List what Level 4 Science covers."

> **Not affiliated with or endorsed by the VCAA.** See [Licence and attribution](#licence-and-attribution).

## Connect your agent
Connect the MCP over https by adding this link to your coding agent: https://vic-edu.fastmcp.app/mcp
For example in Claude, go Plugins -> Add -> Add custom connector


## What's in the data

Built from the VCAA's official CSV downloads of Version 2.0:

| | Count |
|---|---|
| Learning areas and capabilities | 12 |
| Content descriptions | 3,465 |
| Elaborations | 19,758 |

An **elaboration** is an illustrative classroom example attached to a content description. It shows what the content could look like in practice and is not a mandatory requirement. The server returns elaborations only on request, so agents can separate "what must be taught" from "how it might be taught".

Not included: VCE study designs, the Victorian Pathways Certificate, the early years framework, and the achievement-standard extract files.

## Tools

| Tool | Use it for |
|---|---|
| `list_learning_areas` | Discovering valid learning areas, levels, strands and disciplines. Call this first. |
| `search_curriculum` | Topic search across descriptions and elaborations, with optional learning area and level filters. |
| `get_content_description` | The full record for one code (e.g. `VC2M3N03`): elaborations and cross-curriculum priorities. |
| `list_content` | Everything for a learning area at a level, grouped by strand. |
| `get_achievement_standard` | What students are expected to demonstrate by the end of a level. |
| `get_progression` | How a strand develops from Foundation to Level 10, with shortened descriptions. |

Levels are normalised, so `Year 5`, `Level 5`, `5` and `Prep` all work. Banded areas such as Science (`Levels 3 and 4`) are matched automatically. Unknown values return an error that lists the valid ones, so an agent can correct itself.

Every response includes an attribution line.

## Repository layout

| File | Purpose |
|---|---|
| `server.py` | FastMCP server: tool registration and docstrings (what agents read) |
| `curriculum.py` | All the logic: plain functions over the database, no MCP code |
| `vc2.db` | SQLite database with an FTS5 search index (opened read-only) |
| `build_vc2_db_Nouse.py` | Builds `vc2.db` from the VCAA CSVs |
| `test_curriculum.py` | Unit tests for the functions in `curriculum.py` |
| `test_server.py` | Calls each tool through the MCP layer with fastmcp's in-memory client |
| `requirements.txt` | Python dependencies |

## Running locally

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python test_server.py        # calls every tool and prints the results
pytest -v                    # unit tests
```

GitHub Actions uses `uv` to install dependencies and runs the pytest suite on pushes and pull requests. This includes an in-memory FastMCP client test that checks tool registration and a tool call.

`python server.py` starts the server over **stdio**, which is how desktop clients launch it. It doesn't open a port. To get a local HTTP endpoint instead, run:

```python
mcp.run(transport="http", host="127.0.0.1", port=8000)
```

The endpoint is then `http://127.0.0.1:8000/mcp`, which works with the [MCP Inspector](https://github.com/modelcontextprotocol/inspector) (`npx @modelcontextprotocol/inspector`) or fastmcp's own `Client`.

## Rebuilding the database

1. Download the CSV version of the full curriculum from the [VCAA downloads page](https://www.vic.gov.au/victorian-curriculum-f-10-downloads).
2. Run the build script, passing the folder of CSVs and an output path:

   ```bash
   python build_vc2_db.py "<folder with the CSVs>" vc2.db
   ```

The script uses three of the five CSVs:

| Table | Source file |
|---|---|
| `content_description`, `elaboration` | `VC2_AS-CD-Elab` |
| `elaboration_ccp` | `VC2_AS-CD-Elab-CCP` |
| `ccp` | `VC2_CCP` |

What it does to the raw files:

- Skips the copyright line and blank line before the header, and drops the footer row.
- Collapses the one-row-per-elaboration layout into one record per content code.
- Groups Arts Foundation Level A–D elaborations under their discipline headings and removes the duplicates that come from shared codes.
- Joins the cross-curriculum priority tags to elaborations.
- Builds one FTS5 document per content description (area, level, strand, description and all its elaborations).

Row counts are checked at the end. Some tests hard-code those counts, so expect to update them when loading a new curriculum version.

## Deployment

The server is deployed with [FastMCP Gateway](https://gofastmcp.com/docs/deployment/fastmcp-gateway) from this repo, with `server.py:mcp` as the entrypoint. It redeploys when `main` is pushed. The SQLite file is committed to the repo, since the host builds from Git.

## Known limitations

- **Search is keyword-based (FTS5).** It tries all words first, then falls back to any word, which can return weak matches for long queries. There are no embeddings yet.
- **Levels are the curriculum's own labels.** Single levels (Maths) and bands (Science, Humanities) coexist. `Year 10` resolves to `Level 10` but not `Level 10A`, and `Prep` resolves to `Foundation` but not Foundation Levels A–D. Those are reachable only by exact label.
- **Maths is stored as LaTeX in places** (for example `$\frac{1}{2}$`).
- **`get_progression` can be large** for long strands such as Maths Algebra.
- **Languages are the messiest area:** many languages, sequences and pathways, and long result lists.

## Licence and attribution

The curriculum content is © the Victorian Curriculum and Assessment Authority (VCAA), used under the **Creative Commons Attribution-NonCommercial 3.0 Australia** licence as stated on the Victorian Curriculum F–10 site. Check the copyright notice on the VCAA site for the current terms.

- This project is **non-commercial**.
- Every tool response carries this attribution: *Source: Victorian Curriculum F-10 Version 2.0, VCAA, licensed CC BY-NC 3.0 AU. Not endorsed by VCAA.*
- VCAA logos and third-party material marked in the curriculum are not covered by that licence and are not included here.

The VCE study designs and other VCAA publications are **not** under this licence, so they are deliberately out of scope.
