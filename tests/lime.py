"""Lime Future geometry and data checks on the five application screens."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect
from acceptance import KEY, URL, open_screen
from appearance import choose, root_attr

RIBBONS_PER_SCREEN = {"home": 1, "tasks": 0, "focus": 1, "progress": 4, "assistant": 1}


async def scenario(browser, url, width):
    context = await browser.new_context(viewport={"width":width,"height":820})
    try:
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await context.add_init_script("""(() => {
            const key = '""" + KEY + """';
            if (!localStorage.getItem(key)) localStorage.setItem(key,JSON.stringify({
              tasks:[{id:'one',name:'Повторить тему',subject:'Физика',estimatedMinutes:40},
                     {id:'two',name:'Решить пример',subject:'Математика',done:true,completedAt:Date.now()}],
              sessionHistory:[{at:Date.now()-1,minutes:25,mode:'study',subject:'Физика'}]
            }));
        })()""")
        await page.goto(url + "#settings")
        await expect(page.locator("label[for='design-lime']")).to_contain_text("Сейчас бесплатно")
        await choose(page,"design","lime")
        await root_attr(page,"design","lime")
        for mode in ("dark","light"):
            await page.locator("#openSettings").click()
            await choose(page,"theme",mode)
            await root_attr(page,"theme",mode)
            for route, ribbon_count in RIBBONS_PER_SCREEN.items():
                await open_screen(page,route)
                active = page.locator('[data-screen]:visible')
                await expect(active).to_have_count(1)
                assert await active.evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
                ribbons = active.locator(".lime-ribbon:visible")
                await expect(ribbons).to_have_count(ribbon_count)
                assert await ribbons.evaluate_all("""ribbons => ribbons.every(ribbon => {
                    const box = ribbon.getBoundingClientRect();
                    const parent = ribbon.parentElement.getBoundingClientRect();
                    return ribbon.getAttribute('aria-hidden') === 'true'
                        && getComputedStyle(ribbon).pointerEvents === 'none'
                        && getComputedStyle(ribbon.parentElement).overflow === 'hidden'
                        && box.width > 0 && box.height > 0
                        && box.left >= parent.left && box.top >= parent.top
                        && box.right <= parent.right + 1 && box.bottom <= parent.bottom + 1;
                })""")
                if width <= 760:
                    dock = await page.locator(".nav-dock").bounding_box()
                    assert abs(dock["y"] + dock["height"] - 820) <= 1, (route,dock)
                    assert await page.locator(".app-nav").evaluate("el=>getComputedStyle(el).borderRadius") == "999px"
            await open_screen(page,"home")
            await expect(page.locator("#limeTasks")).to_have_text("1/2")
            await expect(page.locator("#limeMinutes")).to_have_text("25 мин")
            await expect(page.locator("#limeStreak")).to_have_text("1")
            await open_screen(page,"tasks")
            await expect(page.locator(".task-item .lime-only")).to_have_text("40 мин")
            await open_screen(page,"focus")
            assert "conic-gradient" in await page.locator("#clockRing").evaluate("el=>getComputedStyle(el).backgroundImage")
            await open_screen(page,"progress")
            assert "linear-gradient" in await page.locator(".chart-bars i").last.evaluate("el=>getComputedStyle(el).backgroundImage")
        await page.reload()
        await root_attr(page,"design","lime")
        await page.evaluate("""key=>{
            const saved=JSON.parse(localStorage.getItem(key));
            saved.sessionHistory=[];
            localStorage.setItem(key,JSON.stringify(saved));
        }""",KEY)
        await page.reload()
        await open_screen(page,"progress")
        await expect(page.locator("#activityChart.analysis-note")).to_be_visible()
        await expect(page.locator(".chart-bars")).to_have_count(0)
        await expect(page.locator("#subjectStats")).to_be_hidden()
        assert (await page.locator("#activityChart").bounding_box())["height"] < 100
        await page.locator("#openSettings").click()
        await page.locator(".custom-group").first.locator("summary").click()
        await page.locator("#personalAccent").select_option("pink")
        await page.wait_for_function("(key)=>JSON.parse(localStorage[key]).personal?.accent==='pink'",arg=KEY)
        await root_attr(page,"design","lime")
        await open_screen(page,"focus")
        await page.locator("#startPause").click()
        await expect(page.locator("#startPause")).to_have_text("Пауза")
        await open_screen(page,"assistant")
        await expect(page.locator("#miniTimer")).to_be_visible()
        await page.locator("#openSettings").click()
        await choose(page,"design","premium")
        await root_attr(page,"design","premium")
        for route in RIBBONS_PER_SCREEN:
            await open_screen(page,route)
            await expect(page.locator(".lime-ribbon:visible")).to_have_count(0)
        assert not errors, errors
    finally:
        await context.close()


async def main(url):
    async with async_playwright() as pw:
        for engine in ("chromium","webkit"):
            async with await getattr(pw,engine).launch() as browser:
                for width in (320,390,430,1440):
                    await scenario(browser,url,width)
                    print(engine,width,"PASS",flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv)>1 else URL))
