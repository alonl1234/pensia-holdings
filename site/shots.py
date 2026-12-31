"""Photographs the tool's own screen for the site and the README, and makes the picture that chats show beside a link: python3 site/shots.py

Needs playwright and Pillow (pip install playwright pillow, then playwright install chromium).
Shows this month's official figures, nothing invented.
"""
import asyncio, io, json, os, sys, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings", "scripts"))
os.environ["PENSIA_HOLDINGS_DIR"] = tempfile.mkdtemp()
import holdings as h  # noqa: E402
import screen  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

CARD = """.nav nav,.gh,.scope,.top>div,.pick,#acc,main>section:not(.hero),footer{display:none!important}#flow .in{max-width:none;padding-inline:48px}
#flow .nav .in{min-height:0;padding-top:28px}#flow .mark svg{width:42px;height:62px}#flow .mark a{font-size:36px}#flow .top{display:block;padding-top:10px}#flow h1{font-size:100px;white-space:nowrap}
#flow .jars{margin-top:30px}#flow .pot{width:104px}#flow .tag{font-size:16px}#flow .foot{padding:14px 0 0}#flow .foot b{font-size:44px}#flow .foot i{font-size:19px;letter-spacing:-.02em}#flow .cap{min-height:190px}#flow .cap p{padding-top:20px;font-size:24px}"""
KIND, TYPE, FIRMS = "study", "mixliq", ["אנליסט", "מיטב", "מנורה מבטחים", "הראל"]


async def main(address):
    names = h.names()
    picks = [next(t for t, x in names.items() if x["k"] == KIND and x.get("t") == TYPE and x["f"] == f) for f in FIRMS]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for theme in ("light", "dark"):
            for name, width, height in (("screen-" + theme, 1180, 700), ("screen-m-" + theme, 360, 800)):
                c = await b.new_context(viewport={"width": width, "height": height}, device_scale_factor=2, color_scheme=theme, reduced_motion="reduce")
                g = await c.new_page()
                await g.goto(address + "#" + ",".join(picks))
                await g.wait_for_selector("#expo .bar")
                await g.select_option("#kind", KIND)
                await g.select_option("#type", TYPE)
                await g.evaluate("document.activeElement.blur()")
                await g.evaluate("document.fonts.ready")
                await g.wait_for_timeout(400)
                if width > 860:
                    shot = await g.screenshot()
                else:  # a phone gets the first two jars, without the long list
                    top, end = await g.evaluate("[document.querySelector('.stage').getBoundingClientRect().top + scrollY, document.querySelector('.jars li').getBoundingClientRect().bottom + scrollY]")
                    shot = await g.screenshot(full_page=True, clip={"x": 0, "y": top + 8, "width": width, "height": end - top - 8})
                i = Image.open(io.BytesIO(shot)).convert("RGB")
                i.save(os.path.join(HERE, name + ".webp"), quality=86, method=6)
                print(name, i.size, os.path.getsize(os.path.join(HERE, name + ".webp")) // 1024, "KB")
        # the picture beside a shared link: the opening of the page itself, on a 1200 x 630 card
        g = await b.new_page(viewport={"width": 1200, "height": 630}, color_scheme="light", reduced_motion="reduce")
        await g.goto("file://" + os.path.join(HERE, "dist", "index.html"))
        await g.add_style_tag(content=CARD)
        await g.evaluate("document.querySelector('h1').textContent = 'איזה מסלול? ומה יש בפנים?'")
        await g.evaluate("document.querySelector('.cap p').textContent = document.querySelector('#range').textContent + ' קרן השתלמות, ' + JSON.parse(document.querySelector('#data').textContent).label + ', רשות שוק ההון.'")
        await g.evaluate("document.fonts.ready")
        await g.wait_for_timeout(300)
        i = Image.open(io.BytesIO(await g.screenshot())).convert("RGB")
        i.quantize(200, dither=Image.Dither.NONE).save(os.path.join(HERE, "share.png"), optimize=True)
        await b.close()


if __name__ == "__main__":
    server, address = screen.serve()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    asyncio.run(main(address))
