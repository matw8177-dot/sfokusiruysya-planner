"""Appearance, migration and cross-tab synchronization checks."""
import asyncio
import sys

from playwright.async_api import async_playwright, expect
from acceptance import KEY, URL

DESIGNS = ("premium", "minimal", "ocean", "lavender", "sunset", "lime", "glass", "black", "neon-pro", "soft", "cyber")


async def choose(page, kind, value):
    await page.locator(f'label[for="{kind}-{value}"]').click()
    await expect(page.locator(f'#{kind}-{value}')).to_be_checked()


async def root_attr(page, name, value):
    await expect(page.locator("html")).to_have_attribute(f"data-{name}", value)


async def scenario(context, url):
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(url)
    await page.evaluate("""key => localStorage.setItem(key,JSON.stringify({
         theme:'light', tasks:[{id:'existing',name:'Старая задача',subject:'Физика'}],
         timerDurations:{study:54,break:6}
       }))""", KEY)
    await page.goto(url + "#settings")
    await page.reload()
    await root_attr(page, "design", "premium")
    await root_attr(page, "theme", "light")
    await expect(page.locator("#theme-light")).to_be_checked()
    await expect(page.locator(".design-preview")).to_have_count(len(DESIGNS))
    await expect(page.locator(".collection-option label")).to_have_count(4)
    for choice in await page.locator(".collection-option label").all():
        await expect(choice).to_contain_text("Сейчас бесплатно")
    await page.evaluate("window.appearanceProbe = true")

    for mode in ("light", "dark"):
        await choose(page, "theme", mode)
        await root_attr(page, "theme", mode)
        combinations = set()
        for design in DESIGNS:
            await choose(page, "design", design)
            await root_attr(page, "design", design)
            colors = await page.evaluate("""d => {
                const root = getComputedStyle(document.documentElement);
                const preview = getComputedStyle(document.querySelector('.design-preview[data-design="'+d+'"]'));
                const tokens = ['--bg','--accent','--radius-lg','--design-shadow'];
                const pick = style => tokens.map(t => style.getPropertyValue(t).trim());
                return [pick(root),pick(preview)];
            }""", design)
            assert colors[0] == colors[1], colors
            combinations.add(tuple(colors[0]))
            assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert len(combinations) == len(DESIGNS)
    assert await page.evaluate("window.appearanceProbe === true")

    await page.emulate_media(color_scheme="dark")
    await choose(page, "theme", "system")
    await root_attr(page, "theme", "dark")
    await page.emulate_media(color_scheme="light")
    await root_attr(page, "theme", "light")

    other = await context.new_page()
    await other.goto(url + "#settings")
    await root_attr(other, "design", "cyber")
    await expect(other.locator("#theme-system")).to_be_checked()
    await choose(page, "design", "ocean")
    await root_attr(other, "design", "ocean")
    await other.reload()
    await root_attr(other, "design", "ocean")
    await expect(other.locator("#theme-system")).to_be_checked()
    await other.locator("#resetAppearance").click()
    await root_attr(page, "design", "premium")
    assert await page.evaluate("""key => {
      const s=JSON.parse(localStorage.getItem(key));
      return s.theme==='system' && s.tasks[0].id==='existing' && s.timerDurations.study===54;
    }""", KEY)

    for route in ("home", "tasks", "focus", "progress", "assistant"):
        await page.locator(f'.nav-link[data-route="{route}"]').click()
        await root_attr(page, "design", "premium")
        if page.viewport_size["width"] <= 760:
            dock = await page.locator(".nav-dock").bounding_box()
            assert abs(dock["y"] + dock["height"] - page.viewport_size["height"]) <= 1
    assert not errors, errors


async def main(url):
    totals = [0, 0, 0]
    async with async_playwright() as pw:
        for engine in ("chromium", "webkit"):
            try:
                browser = await getattr(pw, engine).launch()
            except Exception as error:
                totals[2] += 3
                print(f"{engine} BLOCKED: {error}", flush=True)
                continue
            async with browser:
                for width in (320, 390, 1440):
                    context = await browser.new_context(viewport={"width": width, "height": 800})
                    try:
                        await asyncio.wait_for(scenario(context, url), 40)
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
