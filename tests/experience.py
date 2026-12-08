"""Check that decorative effects preserve navigation and reduced-motion behavior."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect
from acceptance import URL, KEY, open_screen
from appearance import root_attr


async def run(browser, url, width):
    context = await browser.new_context(viewport={"width":width,"height":800})
    try:
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(url)
        await expect(page.locator("#dailyPlanContent")).not_to_be_empty()
        before = await page.locator(".nav-dock").bounding_box()
        for route in ("tasks","focus","progress","assistant","home"):
            await open_screen(page, route)
            await expect(page.locator("[data-screen]:visible")).to_have_count(1)
            assert await page.locator(".nav-dock").bounding_box() == before
        await page.locator("#quickTask").click()
        await expect(page.locator("#taskCreateDialog")).to_be_visible()
        await page.locator("#taskInput").fill("Проверка уведомления")
        await page.locator("#taskForm .add-btn").click()
        await expect(page.locator("#taskCreateDialog")).to_be_hidden()
        await expect(page.locator("#appNotice")).to_be_visible()
        await expect(page.locator("#noticeStatus")).to_have_text("Задача добавлена")
        await page.locator("#taskList .check").check()
        await expect(page.locator("#noticeStatus")).to_have_text("Задача выполнена")
        await expect(page.locator("#taskList .task-finished")).to_have_count(1)
        await expect(page.locator(".task-progress-track")).to_have_attribute("aria-valuenow","100")
        await open_screen(page,"focus")
        await page.locator("#startPause").click()
        await expect(page.locator("#startPause")).to_have_text("Пауза")
        end = await page.evaluate("(key)=>JSON.parse(localStorage[key]).timerEndsAt",KEY)
        await open_screen(page,"home")
        await expect(page.locator("#miniTimer")).to_be_visible()
        assert await page.evaluate("(key)=>JSON.parse(localStorage[key]).timerEndsAt",KEY) == end

        await open_screen(page,"focus")
        await page.evaluate("end=>{Date.now=()=>end}",end)
        await expect(page.locator("#completionDialog")).to_be_visible(timeout=5000)
        await page.locator("#completionClose").click()
        await open_screen(page,"progress")
        await expect(page.locator("#aMinutes")).to_have_text("25 мин")
        await page.locator('[data-span="30"]').click()
        await expect(page.locator(".chart-bars button")).to_have_count(30)
        await page.locator(".chart-bars button").last.click()
        await expect(page.locator("#chartDetail")).to_contain_text("25 мин")

        await page.locator("#openSettings").click()
        await page.locator(".custom-group").first.locator("summary").click()
        await page.locator("#personalMotion").uncheck()
        await root_attr(page,"motion","off")
        await open_screen(page,"focus")
        assert await page.locator('[data-screen="focus"]').evaluate("el=>getComputedStyle(el).animationName") == "none"
        await page.locator("#openSettings").click()
        await page.locator("#personalMotion").check()
        await root_attr(page,"motion","on")
        await page.emulate_media(reduced_motion="reduce")
        await open_screen(page,"focus")
        duration = await page.locator('[data-screen="focus"]').evaluate("el=>getComputedStyle(el).animationDuration")
        assert float(duration.rstrip("s")) <= .001, duration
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
