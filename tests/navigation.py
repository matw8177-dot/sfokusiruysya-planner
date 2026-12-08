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
        assert abs(dock["y"] + dock["height"] - 800) <= 1, dock
        await page.evaluate("window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'})")
        body = await page.locator("[data-screen]:visible").bounding_box()
        assert body["y"] + body["height"] <= dock["y"] + 1, (dock, body)


async def scenario(context, url, width):
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(url)
    await expect(page.locator("#dailyPlanContent")).not_to_be_empty()
    await screen(page, "home")
    await page.evaluate("window.navigationMarker = 42")
    for route in ROUTES:
        await open_screen(page, route)
        await screen(page, route)
        await expect(page.locator(f'.nav-link[data-route="{route}"]')).to_have_attribute("aria-current", "page")
        await check_layout(page, width, route)
    await page.locator("#quickTask").click()
    await screen(page, "tasks")
    await expect(page.locator("#taskInput")).to_be_focused()
    await page.locator("#taskInput").fill("Черновик для проверки переходов")
    await page.locator("#taskDueDate").fill("2035-09-01")
    due = await page.locator("#taskDueDate").bounding_box()
    add = await page.locator("#taskForm .add-btn").bounding_box()
    assert add["x"] >= due["x"] + due["width"] + 9, (due, add)
    await open_screen(page, "assistant")
    await page.locator("#assistantAction").click()
    await screen(page, "tasks")
    await expect(page.locator("#taskInput")).to_have_value("Черновик для проверки переходов")
    await expect(page.locator("#taskDueDate")).to_have_value("2035-09-01")
    await page.locator("#taskForm .add-btn").click()
    await expect(page.locator("#taskList")).to_contain_text("Черновик для проверки переходов")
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
    await page.locator("#themeToggle").click()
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
                    context = await browser.new_context(viewport={"width": width, "height": 800})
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
