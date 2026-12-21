import asyncio, json
from fastmcp import Client
from server import mcp

async def call(c, name, **kw):
    try:
        r = await c.call_tool(name, kw)
        d = r.data if r.data is not None else r.structured_content
        s = json.dumps(d, ensure_ascii=False)
        print(f"\n## {name} {kw}\n{len(s)} chars\n{s[:380]}")
    except Exception as e:
        print(f"\n## {name} {kw}\nERROR: {str(e)[:300]}")

async def main():
    async with Client(mcp) as c:
        print([t.name for t in await c.list_tools()])
        await call(c,"list_learning_areas",learning_area="maths")
        await call(c,"search_curriculum",query="adding fractions",level="Year 3",learning_area="Maths",limit=3)
        await call(c,"search_curriculum",query="photosynthesis AND (plants) -x")
        await call(c,"get_content_description",code="vc2m3n03")
        await call(c,"get_content_description",code="VC2M3N99")
        await call(c,"list_content",learning_area="Science",level="Year 4",strand="Science Understanding")
        await call(c,"list_content",learning_area="English",level="Prep")
        await call(c,"get_achievement_standard",learning_area="Mathematics",level="Year 5")
        await call(c,"get_achievement_standard",learning_area="Humanities",level="Year 8",discipline="History")
        await call(c,"get_progression",learning_area="Mathematics",strand="Algebra")
        await call(c,"list_content",learning_area="Mathematics",level="Year 15")
asyncio.run(main())
