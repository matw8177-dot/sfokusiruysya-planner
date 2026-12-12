"""Collection layout, interactions, and standalone offline assets."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect
from acceptance import KEY, URL, open_screen
from appearance import choose, root_attr

ART_COUNTS = {
    "soft": ("img.soft-art", {"home": 2, "tasks": 1, "focus": 2, "progress": 4, "assistant": 2}),
    "glass": (".glass-art", {"home": 1, "tasks": 0, "focus": 1, "progress": 4, "assistant": 2}),
    "black": (".lux-art", {"home": 1, "tasks": 1, "focus": 1, "progress": 4, "assistant": 1}),
    "neon-pro": ("img.pro-art", {"home": 1, "tasks": 2, "focus": 4, "progress": 0, "assistant": 2}),
}


async def check_layout(page, width, design):
    baseline = None
    art_selector, counts = ART_COUNTS[design]
    for route, count in counts.items():
        await open_screen(page, route)
        active = page.locator("[data-screen]:visible")
        assert await active.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), route
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
        art = active.locator(f"{art_selector}:visible")
        await expect(art).to_have_count(count)
        if design in ("neon-pro", "soft"):
            await art.evaluate_all("images => Promise.all(images.map(image => image.decode()))")
            assert await art.evaluate_all("""images => images.every(image =>
                image.naturalWidth > 0 && getComputedStyle(image).pointerEvents === 'none')"""), route
            if route == "tasks":
                assert await active.evaluate("""screen =>
                    Array.from(screen.querySelectorAll('.pro-projector,.soft-desk')).find(el => el.getClientRects().length).getBoundingClientRect().top >=
                    screen.querySelector('#taskList').getBoundingClientRect().bottom""")
        else:
            assert await art.evaluate_all("""items => items.every(svg =>
                getComputedStyle(svg).pointerEvents === 'none' &&
                getComputedStyle(svg.parentElement).overflow === 'hidden' &&
                svg.querySelector('use').getBBox().width > 0)"""), route
        nav_top = await page.locator(".app-nav").evaluate("el => el.getBoundingClientRect().top")
        if width <= 760:
            dock_bottom = await page.locator(".nav-dock").evaluate("el => el.getBoundingClientRect().bottom")
            assert abs(dock_bottom - page.viewport_size["height"]) <= 1, route
            if baseline is None:
                baseline = nav_top
            assert abs(nav_top - baseline) <= 1, route
            await active.evaluate("el => el.scrollTo(0,el.scrollHeight)")
            assert abs(await page.locator(".app-nav").evaluate("el => el.getBoundingClientRect().top") - baseline) <= 1, route
            await active.evaluate("el => el.scrollTo(0,0)")
        if route == "tasks":
            parent = ".glass-task-footer" if width <= 760 else "#taskHeadActions"
            await expect(page.locator(parent + " #addTaskHere")).to_be_visible()


async def scenario(browser, url, width, engine, design):
    context = await browser.new_context(
        viewport={"width": width, "height": 844},
        is_mobile=width <= 760, has_touch=width <= 760,
    )
    try:
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        if width <= 760:
            await context.add_init_script("Object.defineProperty(navigator,'standalone',{value:true})")
        await context.add_init_script("""(() => {
            const key = '""" + KEY + """';
            if (!localStorage.getItem(key)) localStorage.setItem(key,JSON.stringify({
              tasks:[{id:'one',name:'Повторить тему',subject:'Физика',estimatedMinutes:40},
                     {id:'two',name:'Решить пример',subject:'Математика',done:true,completedAt:Date.now()}],
              sessionHistory:[{at:Date.now()-1,minutes:25,mode:'study',subject:'Физика'}]
            }));
        })()""")
        await page.goto(url + "#settings")
        if width <= 760:
            assert await page.locator("html").evaluate("el => el.classList.contains('standalone')")
        await expect(page.locator(f'label[for="design-{design}"]')).to_contain_text("Сейчас бесплатно")
        await choose(page, "design", design)
        await root_attr(page, "design", design)
        await check_layout(page, width, design)
        await page.locator("#openSettings").click()
        await choose(page, "theme", "light")
        await root_attr(page, "theme", "light")
        await check_layout(page, width, design)

        await open_screen(page, "home")
        await expect(page.locator("#limeTasks")).to_have_text("1/2")
        assert await page.locator(".deadline").evaluate("el => el.nextElementSibling.matches('.lime-home-stats')")
        await open_screen(page, "tasks")
        await expect(page.locator("#glassActiveCount")).to_have_text("1 в работе")
        await page.locator("#addTaskHere").click()
        await expect(page.locator("#taskCreateDialog")).to_be_visible()
        await page.locator("#taskInput").fill("Задача для проверки")
        await page.locator("#taskDueDate").fill("2035-09-01")
        field = await page.locator("#taskDueDate").bounding_box()
        add = await page.locator("#taskForm .add-btn").bounding_box()
        assert add["x"] >= field["x"] + field["width"] + 9
        await page.locator("#taskForm .add-btn").click()
        await expect(page.locator("#taskList")).to_contain_text("Задача для проверки")
        created = page.locator(".task-item").filter(has_text="Задача для проверки")
        if design in ("black", "neon-pro", "soft"):
            await page.locator(".task-filter-toggle summary").click()
            await page.locator("#taskStatusFilter").select_option("done")
            await expect(created).to_have_count(0)
            await page.locator("#taskStatusFilter").select_option("all")
            await page.locator(".task-filter-toggle summary").click()
            await created.locator(".lux-task-actions summary").click()
        await created.locator(".edit-task-btn").click()
        await expect(page.locator("#taskEditDialog")).to_be_visible()
        await page.locator("#editTaskEstimate").fill("35")
        await page.locator("#taskEditForm button[type=submit]").click()
        await expect(created).to_contain_text("35 мин")
        if design in ("black", "neon-pro", "soft"):
            await created.locator(".lux-task-actions summary").click()
        await created.locator(".focus-task-btn").click()

        await open_screen(page, "focus")
        await expect(page.locator("#focusName")).to_have_text("Задача для проверки")
        await page.locator('.mode-btn[data-mode="break"]').click()
        await expect(page.locator("#timerDisplay")).to_have_text("05:00")
        await page.locator('.mode-btn[data-mode="study"]').click()
        if design in ("neon-pro", "soft"):
            initial_gradient = await page.locator("#reactorProgress").evaluate("el => getComputedStyle(el).backgroundImage")
        await page.locator("#startPause").click()
        await expect(page.locator("#startPause")).to_have_text("Пауза")
        await page.wait_for_function("parseFloat(document.querySelector('#clockRing').style.getPropertyValue('--progress')) < 100")
        if design in ("neon-pro", "soft"):
            await page.wait_for_function("""initial => {
                const track = getComputedStyle(document.querySelector('#reactorProgress'));
                return parseFloat(track.getPropertyValue('--progress')) < 100 &&
                    track.backgroundImage.includes('conic-gradient') &&
                    track.backgroundImage !== initial;
            }""", arg=initial_gradient)
        if design == "neon-pro":
            assert await page.locator(".pro-energy").evaluate("el => getComputedStyle(el).animationName") == "pro-energy"
            await page.emulate_media(reduced_motion="reduce")
            assert await page.locator(".pro-energy").evaluate("el => getComputedStyle(el).animationName") == "none"
            await page.emulate_media(reduced_motion="no-preference")
        await page.locator("#startPause").click()
        await expect(page.locator("#startPause")).to_have_text("Продолжить")
        await open_screen(page, "progress")
        await expect(page.locator("#miniTimer")).to_be_visible()
        await expect(page.locator("#aMinutes")).to_have_text("25 мин")
        await expect(page.locator(".glass-chart-days span")).to_have_count(7)
        await page.locator('.analytics-periods [data-span="30"]').click()
        await expect(page.locator(".glass-chart-days")).to_have_count(0)
        await page.locator("#historyButton").click()
        await expect(page.locator("#historyDialog")).to_be_visible()
        await page.locator("#closeHistoryDone").click()
        await open_screen(page, "assistant")
        questions = page.locator("#assistantQuestion")
        values = await questions.locator("option").evaluate_all("options => options.map(o => o.value).filter(Boolean)")
        assert len(values) == 11
        for value in values:
            await questions.select_option(value)
            await expect(page.locator("#assistantAnswer")).not_to_be_empty()
        await page.locator("#adaptivePlan summary").click()
        await expect(page.locator("#adaptiveMinutes")).to_be_visible()

        await page.locator("#openSettings").click()
        await page.emulate_media(color_scheme="dark")
        await choose(page, "theme", "system")
        await root_attr(page, "theme", "dark")
        await page.emulate_media(color_scheme="light")
        await root_attr(page, "theme", "light")
        await page.locator(".custom-group").first.locator("summary").click()
        await page.locator("#personalAccent").select_option("pink")
        await page.wait_for_function("(key) => JSON.parse(localStorage[key]).personal?.accent === 'pink'", arg=KEY)
        await page.reload()
        await root_attr(page, "design", design)
        await expect(page.locator("#personalAccent")).to_have_value("pink")

        if width == 390:
            await page.evaluate("navigator.serviceWorker.ready")
            await page.wait_for_function("!!navigator.serviceWorker.controller")
            if engine == "chromium":
                await context.set_offline(True)
                await page.reload()
                await root_attr(page, "design", design)
                await open_screen(page, "focus")
                if design == "neon-pro":
                    await page.locator(".pro-reactor").locator("img").evaluate_all(
                        "images => Promise.all(images.map(image => image.decode()))"
                    )
                    await open_screen(page, "assistant")
                    await page.locator(".pro-brain").evaluate("image => image.decode()")
                elif design == "soft":
                    await page.locator(".soft-clock").evaluate("image => image.decode()")
                    await open_screen(page, "assistant")
                    await page.locator(".soft-cat").evaluate("image => image.decode()")
                else:
                    wave = page.locator(".lux-wave" if design == "black" else ".glass-wave")
                    await expect(wave).to_be_visible()
                    assert await wave.locator("use").evaluate("el => el.getBBox().width > 0")
                await context.set_offline(False)

        await page.locator("#openSettings").click()
        await choose(page, "design", "lime")
        await root_attr(page, "design", "lime")
        await open_screen(page, "home")
        await expect(page.locator(":is(.glass-art,.lux-art,.pro-art,.soft-art):visible")).to_have_count(0)
        await expect(page.locator(".lime-home-stats")).to_be_visible()
        assert await page.locator(".lime-home-stats").evaluate("el => !!el.closest('.intro-copy')")
        await open_screen(page, "tasks")
        await expect(page.locator("#taskHeadActions #addTaskHere")).to_be_visible()
        await expect(page.locator("#taskList")).to_contain_text("Задача для проверки")
        assert not errors, errors
    finally:
        await context.close()


async def main(url, design="glass"):
    async with async_playwright() as pw:
        for engine in ("chromium", "webkit"):
            async with await getattr(pw, engine).launch() as browser:
                for width in (320, 375, 390, 430, 1440):
                    await scenario(browser, url, width, engine, design)
                    print(engine, width, "PASS", flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else URL))
