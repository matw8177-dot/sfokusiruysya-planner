"""Navigation smoke tests for the five app screens and Settings."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect

from acceptance import URL, KEY, open_screen

WIDTHS = (320, 375, 390, 430, 1440)
ROUTES = ("home", "tasks", "focus", "progress", "assistant")


async def screen(page, route):
    await expect(page.locator("[data-screen]:visible")).to_have_count(1)
    await expect(page.locator(f'[data-screen="{route}"]')).to_be_visible()


async def check_layout(page, width, route):
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
    dock = await page.locator(".nav-dock").bounding_box()
    if width == 1440:
        body = await page.locator("[data-screen]:visible").bounding_box()
        assert dock["x"] + dock["width"] <= body["x"], (dock, body)
    else:
        height = page.viewport_size["height"]
        assert abs(dock["y"] + dock["height"] - height) <= 1, (route, dock, height)
        active = page.locator("[data-screen]:visible")
        area = await active.bounding_box()
        assert abs(area["y"] + area["height"] - dock["y"]) <= 1, (route, dock, area)
        assert await active.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), route
        if route in ("focus", "assistant") and height >= 800:
            card = await active.locator(".card").first.bounding_box()
            assert card["height"] < area["height"] - 16, (route, card, area)
        # Long content scrolls inside the screen and leaves the shared dock in place.
        await active.evaluate("el => el.scrollTo({top:el.scrollHeight,behavior:'instant'})")
        bottom = await page.locator(".nav-dock").bounding_box()
        assert abs(bottom["y"] - dock["y"]) <= 1, (route, dock, bottom)
        await active.evaluate("el => el.scrollTo({top:0,behavior:'instant'})")


async def scenario(context, url, width):
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(url)
    await expect(page.locator("#dailyPlanContent")).not_to_be_empty()
    await screen(page, "home")
    await page.locator('#eventDate').fill("2000-01-01")
    await expect(page.locator('#deadlinePast')).to_be_visible()
    await expect(page.locator('#deadlineCountdown')).to_be_hidden()
    await page.evaluate("window.navigationMarker = 42")
    for route in ROUTES:
        await open_screen(page, route)
        await screen(page, route)
        await expect(page.locator(f'.nav-link[data-route="{route}"]')).to_have_attribute("aria-current", "page")
        await check_layout(page, width, route)
    if width in (320, 390, 430):
        # A short viewport forces overflow even on the timer. Measure again
        # without any dependence on the height of the current content.
        await page.set_viewport_size({"width":width, "height":380})
        for route in ROUTES:
            await open_screen(page, route)
            await check_layout(page, width, route)
        await page.set_viewport_size({"width":width, "height":800})
    await page.locator("#quickTask").click()
    await screen(page, "tasks")
    await expect(page.locator("#taskCreateDialog")).to_be_visible()
    await expect(page.locator("#taskInput")).to_be_focused()
    await page.wait_for_function('document.querySelector("#taskCreateDialog").getAnimations().every(a => a.playState !== "running")')
    modal = await page.locator("#taskCreateDialog").bounding_box()
    if width < 761:
        assert abs(modal["y"] + modal["height"] - 800) <= 1, modal
    else:
        assert modal["x"] > 0 and modal["y"] > 0, modal
    await page.locator("#taskInput").fill("Черновик для проверки переходов")
    await page.locator("#taskDueDate").fill("2035-09-01")
    due = await page.locator("#taskDueDate").bounding_box()
    add = await page.locator("#taskForm .add-btn").bounding_box()
    assert add["x"] >= due["x"] + due["width"] + 9, (due, add)
    await page.locator("#closeTaskCreate").click()
    await open_screen(page, "assistant")
    await page.locator('[data-question="deadline"]').click()
    await expect(page.locator("#assistantAnswer")).to_contain_text("Дата уже прошла")
    await page.locator("#adaptivePlan summary").click()
    await expect(page.locator("#adaptiveMinutes")).to_be_visible()
    await page.locator("#assistantAction").click()
    await screen(page, "tasks")
    await expect(page.locator("#taskInput")).to_have_value("Черновик для проверки переходов")
    await expect(page.locator("#taskDueDate")).to_have_value("2035-09-01")
    await page.locator("#taskForm .add-btn").click()
    await expect(page.locator("#taskCreateDialog")).to_be_hidden()
    await expect(page.locator("#taskList")).to_contain_text("Черновик для проверки переходов")
    await expect(page.locator("#taskStatusFilter")).to_be_hidden()
    await page.locator(".task-filter-toggle summary").click()
    await page.locator("#taskStatusFilter").select_option("done")
    await expect(page.locator("#taskList")).to_contain_text("По этим фильтрам")
    await page.locator("#taskStatusFilter").select_option("all")
    await open_screen(page, "focus")
    await page.locator("#startPause").click()
    await expect(page.locator("#startPause")).to_have_text("Пауза")
    await expect(page.locator("#miniTimer")).to_be_hidden()
    await open_screen(page, "home")
    await expect(page.locator("#miniMode")).to_have_text("Учёба")
    await check_layout(page, width, "home + timer")
    await page.locator("#miniTimer").click()
    await screen(page, "focus")
    await page.wait_for_function("document.querySelector('#timerDisplay').textContent !== '25:00'")
    await page.locator("#startPause").click()
    await expect(page.locator("#startPause")).to_have_text("Продолжить")
    await open_screen(page, "progress")
    await expect(page.locator("#miniMode")).to_have_text("Пауза")
    await page.locator("#historyButton").click()
    await expect(page.locator("#historyDialog")).to_be_visible()
    await page.locator("#closeHistoryDone").click()
    await page.locator("#openSettings").click()
    await screen(page, "settings")
    await expect(page.locator("#exportTasks")).to_be_visible()
    theme_before = await page.locator("html").get_attribute("data-theme")
    await page.locator('label[for="theme-' + ("light" if theme_before == "dark" else "dark") + '"]').click()
    await expect(page.locator("html")).not_to_have_attribute("data-theme", theme_before)
    assert await page.evaluate("window.navigationMarker === 42"), "full page navigation"
    await page.go_back()
    await screen(page, "progress")
    await page.reload()
    await screen(page, "progress")
    await expect(page.locator("#miniMode")).to_have_text("Пауза")
    await page.locator("#miniTimer").click()
    await page.locator("#resetTimer").click()
    await expect(page.locator("#startPause")).to_have_text("Старт")
    await open_screen(page, "tasks")
    await expect(page.locator("#miniTimer")).to_be_hidden()
    assert await page.evaluate("(key) => JSON.parse(localStorage[key]).tasks.length", KEY) == 1
    assert not errors, errors


async def main(url):
    totals = [0, 0, 0]
    async with async_playwright() as pw:
        for engine in ("chromium", "webkit"):
            try:
                browser = await getattr(pw, engine).launch()
            except Exception as error:
                totals[2] += len(WIDTHS)
                print(f"{engine} BLOCKED: {error}", flush=True)
                continue
            async with browser:
                for width in WIDTHS:
                    context = await browser.new_context(viewport={"width": width, "height": 800}, reduced_motion="reduce")
                    try:
                        await asyncio.wait_for(scenario(context, url, width), 35)
                        totals[0] += 1
                        print(f"{engine} {width}px PASS", flush=True)
                    except Exception as error:
                        totals[1] += 1
                        print(f"{engine} {width}px FAIL: {error!r}", flush=True)
                    finally:
                        await context.close()
    print("{} PASS / {} FAIL / {} BLOCKED".format(*totals))
    return int(any(totals[1:]))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else URL)))
