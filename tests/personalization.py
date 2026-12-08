"""Custom Design: contrast, home layout, persistence and motion."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect
from acceptance import KEY, URL, open_screen
from appearance import choose, root_attr, DESIGNS


async def run(browser, url, width):
    context = await browser.new_context(viewport={"width":width,"height":820})
    try:
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(url + "#settings")
        await page.wait_for_function("(key)=>localStorage.getItem(key)!==null", arg=KEY)
        await page.locator(".custom-group").first.locator("summary").click()
        await page.locator("#personalAccent").select_option("pink")
        await page.wait_for_function("(key)=>JSON.parse(localStorage[key]).personal?.accent==='pink'", arg=KEY)
        await page.locator("#personalAccent").select_option("custom")
        await expect(page.locator("#personalColor")).to_be_visible()
        for mode, color in (("dark", "#000000"), ("light", "#ffffff")):
            await choose(page, "theme", mode)
            await root_attr(page,"theme",mode)
            await page.locator("#personalColor").evaluate("""(el,value)=>{
                el.value=value; el.dispatchEvent(new Event('input',{bubbles:true}));
                el.dispatchEvent(new Event('change',{bubbles:true}));
            }""",color)
            await page.wait_for_function("({key,color})=>JSON.parse(localStorage[key]).personal.color===color",arg={"key":KEY,"color":color})
            for design in DESIGNS:
                await choose(page,"design",design)
                await root_attr(page,"design",design)
                await page.wait_for_function("""!document.querySelector('.preview-panel .btn').getAnimations().some(a=>a.playState==='running')""")
                ratio = await page.evaluate("""() => {
                    const el=document.querySelector('.preview-panel .btn');
                    const color=getComputedStyle(el);
                    const lum=s=>s.match(/\d+/g).slice(0,3).map(Number).map(v=>{
                      v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
                    }).reduce((n,v,i)=>n+v*[.2126,.7152,.0722][i],0);
                    const a=lum(color.color), b=lum(color.backgroundColor);
                    return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
                }""")
                assert ratio >= 4.5, (mode,design,ratio)
        await page.locator("#personalDensity").select_option("spacious")
        await root_attr(page,"density","spacious")
        await page.locator("#personalShape").select_option("soft")
        await root_attr(page,"card-shape","soft")
        await page.locator("#personalMotion").uncheck()
        await root_attr(page,"motion","off")
        assert await page.locator(".preview-panel").evaluate("el=>getComputedStyle(el).borderRadius") == "26px"
        await page.locator(".custom-group").last.locator("summary").click()
        await page.locator('[data-home-move="deadline"][data-step="-1"]').click()
        await expect(page.locator("#homeBlocks > *").first).to_have_attribute("data-home-block","deadline")
        for key in ("summary","deadline","recommend","plan"):
            await page.locator(f'[data-home-visible="{key}"]').uncheck()
            await expect(page.locator(f'[data-home-extra="{key}"] > [data-home-block]')).to_have_count(1)
        await open_screen(page,"home")
        await expect(page.locator("#homeEmpty")).to_be_visible()
        await open_screen(page,"tasks")
        await page.locator('[data-home-extra="deadline"] summary').click()
        await expect(page.locator("#eventDate")).to_be_visible()
        await page.locator("#eventDate").fill("2040-01-02")
        await page.wait_for_function("(key)=>JSON.parse(localStorage[key]).eventDate==='2040-01-02'",arg=KEY)
        await page.locator('[data-home-extra="plan"] summary').click()
        await page.locator("#rebuildDailyPlan").click()
        await expect(page.locator("#dailyPlanContent")).to_contain_text("Остаток")
        await page.locator("#openSettings").click()
        await page.reload()
        await root_attr(page,"design","cyber")
        await root_attr(page,"card-shape","soft")
        await root_attr(page,"density","spacious")
        await root_attr(page,"motion","off")
        other = await context.new_page()
        await other.goto(url+"#settings")
        await root_attr(other,"density","spacious")
        await page.locator("#resetPersonal").click()
        await root_attr(other,"density","normal")
        await root_attr(other,"design","cyber")
        await expect(other.locator("#homeBlocks > *").first).to_have_attribute("data-home-block","summary")
        await expect(other.locator("#homeBlocks #eventDate")).to_have_value("2040-01-02")
        await page.emulate_media(reduced_motion="reduce")
        await open_screen(page,"focus")
        duration = await page.locator("#focusSection").evaluate("el=>getComputedStyle(el).animationDuration")
        assert duration == "1e-05s" or float(duration.rstrip("s")) <= .001, duration
        assert not errors, errors
    finally:
        await context.close()


async def main(url):
    async with async_playwright() as pw:
        for engine in ("chromium","webkit"):
            async with await getattr(pw,engine).launch() as browser:
                for width in (320,390,1440):
                    await run(browser,url,width)
                    print(engine,width,"PASS",flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv)>1 else URL))
