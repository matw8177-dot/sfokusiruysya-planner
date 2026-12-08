"""Run focused, isolated BUG-001 acceptance checks against a release."""
import argparse
import asyncio
import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urljoin

from playwright.async_api import async_playwright, expect

KEY = "sfokusiruysya-planner-v1"
URL = "https://matw8177-dot.github.io/sfokusiruysya-planner/"
REPO = "https://github.com/matw8177-dot/sfokusiruysya-planner.git"
COMMIT = "7dbd31a5896dc59019fc849cc2c74f39d7c62ba3"
TASKS = [
    dict(id=f"seed-{i}", name=f"Задача {i}", subject="Математика",
         estimatedMinutes=25, priority="normal", done=False)
    for i in range(1, 6)
]


def expected_files(commit):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        subprocess.run(["git", "-C", tmp, "fetch", "-q", "--depth=1", REPO, commit],
                       check=True, timeout=30)
        return {name: subprocess.check_output(["git", "-C", tmp, "show", f"FETCH_HEAD:{name}"])
                for name in ("index.html", "service-worker.js")}


async def stored(page):
    return await page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", KEY)


async def names(page, expected):
    await page.wait_for_function(
        """({key,expected}) => JSON.stringify(JSON.parse(localStorage.getItem(key)).tasks
          .map(t=>t.name).sort()) === JSON.stringify(expected)""",
        arg=dict(key=KEY, expected=sorted(expected)))


async def ready(page):
    await expect(page.locator("#dailyPlanContent")).not_to_be_empty()


def row(page, name):
    return page.locator(".task-item").filter(
        has=page.locator(".task-name", has_text=re.compile(f"^{re.escape(name)}$")))


async def open_screen(page, route):
    link = page.locator(f'.nav-link[data-route="{route}"]')
    if await link.count() and await link.get_attribute("aria-current") != "page":
        await link.click()


async def open_task_form(page):
    dialog = page.locator("#taskCreateDialog")
    if await dialog.count() and not await dialog.is_visible():
        await page.locator("#quickTask").click()


async def close_task_form(page):
    dialog = page.locator("#taskCreateDialog")
    if await dialog.count() and await dialog.is_visible():
        await page.locator("#closeTaskCreate").click()


async def add(page, title):
    await open_screen(page, "tasks")
    await open_task_form(page)
    await page.locator("#taskInput").fill(title)
    await page.locator("#taskForm").evaluate("(form) => form.requestSubmit()")


async def edit(page, name, field, value):
    await open_screen(page, "tasks")
    await row(page, name).locator(".edit-task-btn").click()
    await page.locator(field).fill(value)


async def submit(page):
    await page.locator("#taskEditForm").evaluate("(form) => form.requestSubmit()")


async def concurrent(page, *actions):
    # Queue real writes from separate tabs while the shared lock is held.
    await page.evaluate("""async key => {
      let entered;
      const ready = new Promise(resolve => entered = resolve);
      window.testLock = navigator.locks.request(key, async () => {
        await new Promise(resolve => { window.releaseTestLock = resolve; entered(); });
      });
      await ready;
    }""", KEY)
    try:
        # Preserve invocation order for the scenarios which expect a specific winner.
        for action in actions:
            await action()
    finally:
        await page.evaluate("async () => { window.releaseTestLock(); await window.testLock; }")


async def two_add(a, b):
    await add(a, "A")
    await expect(row(a, "A")).to_have_count(1)
    await add(b, "B")
    await names(b, [t["name"] for t in TASKS] + ["A", "B"])
    await b.reload()
    await open_screen(b, "tasks")
    await expect(b.locator(".task-item")).to_have_count(7)


async def queued_add(a, b):
    await concurrent(a, lambda: add(a, "A"), lambda: add(b, "B"))
    await names(b, [t["name"] for t in TASKS] + ["A", "B"])
    await expect(row(a, "B")).to_have_count(1)


async def merge_fields(a, b):
    await edit(a, "Задача 1", "#editTaskName", "A")
    await edit(b, "Задача 1", "#editTaskEstimate", "40")
    await concurrent(a, lambda: submit(a), lambda: submit(b))
    await expect(b.locator("#taskEditDialog")).not_to_be_visible()
    task = (await stored(b))["tasks"][0]
    assert (task["name"], task["estimatedMinutes"]) == ("A", 40), task


async def expect_storage_error(page, text):
    notice = page.locator("#noticeError")
    if await notice.count():
        await expect(notice).to_be_visible()
        await expect(notice).to_contain_text(text)
    else:
        await page.wait_for_function("text => window.auditDialogs.some(s => s.includes(text))", arg=text)


async def same_field(a, b):
    await edit(a, "Задача 1", "#editTaskName", "Победитель")
    await edit(b, "Задача 1", "#editTaskName", "Черновик")
    await concurrent(a, lambda: submit(a), lambda: submit(b))
    await expect_storage_error(b, "те же поля")
    await expect(b.locator("#editTaskName")).to_have_value("Черновик")
    await expect(b.locator("#taskEditDialog")).to_be_visible()
    assert (await stored(a))["tasks"][0]["name"] == "Победитель"


async def deleted_task(a, b):
    await edit(b, "Задача 1", "#editTaskName", "Черновик удалённой")
    await open_screen(a, "tasks")
    await row(a, "Задача 1").locator(".delete-btn").click()
    await expect(row(a, "Задача 1")).to_have_count(0)
    await submit(b)
    await expect_storage_error(b, "удалена")
    await expect(b.locator("#editTaskName")).to_have_value("Черновик удалённой")
    await b.reload()
    await open_screen(b, "tasks")
    await expect(b.locator(".task-item")).to_have_count(4)
    assert all(t["id"] != "seed-1" for t in (await stored(b))["tasks"])


async def finish_study(a, b):
    await asyncio.gather(open_screen(a, "focus"), open_screen(b, "focus"))
    await a.locator("#startPause").click()
    await expect(b.locator("#startPause")).to_have_text("Пауза")
    end = (await stored(a))["timerEndsAt"]
    await concurrent(a, lambda: a.evaluate("t => {Date.now = () => t}", end),
                     lambda: b.evaluate("t => {Date.now = () => t}", end),
                     lambda: a.locator("#startPause").evaluate("el => el.click()"),
                     lambda: b.locator("#startPause").evaluate("el => el.click()"))
    await a.wait_for_function("""key => {const s=JSON.parse(localStorage.getItem(key));
       return !s.timerRunning && s.sessionHistory.length === 1;}""", arg=KEY)


async def single_session(a, b):
    await finish_study(a, b)
    await asyncio.gather(a.reload(), b.reload())
    await asyncio.gather(ready(a), ready(b))
    hist = (await stored(b))["sessionHistory"]
    assert len(hist) == 1 and hist[0]["minutes"] == 1, hist


async def shared_settings(a, b):
    await open_screen(b, "tasks")
    await open_task_form(b)
    await b.locator("#taskInput").fill("Несохранённый ввод")
    await close_task_form(b)
    await a.locator("#dailyTimePreset").select_option("30")
    await open_screen(b, "home")
    await expect(b.locator("#dailyTimePreset")).to_have_value("30")
    await asyncio.gather(open_screen(a, "tasks"), open_screen(b, "tasks"))
    await row(a, "Задача 1").locator(".check").check()
    await expect(row(b, "Задача 1").locator(".check")).to_be_checked()
    await open_task_form(b)
    await expect(b.locator("#taskInput")).to_have_value("Несохранённый ввод")
    await close_task_form(b)
    await open_screen(b, "home")
    await b.locator("#rebuildDailyPlan").click()
    await expect(a.locator("#dailyPlanContent")).to_contain_text("30 мин")


async def actual_minutes(a, b):
    await finish_study(a, b)
    await open_screen(b, "home")
    await b.locator("#rebuildDailyPlan").click()
    await expect(b.locator("#dailyPlanContent")).to_contain_text("Остаток — 16 мин")
    await b.wait_for_function("""key => JSON.parse(localStorage.getItem(key)).dailyPlan.items
        .reduce((n,i)=>n+i.minutes,0) === 16""", arg=KEY)


async def rest_restore(a, b):
    await finish_study(a, b)
    owner = a if await a.locator("#completionDialog").is_visible() else b
    await owner.locator("#completionNext").click()
    await expect(b.locator(".mode-btn.active")).to_have_attribute("data-mode", "break")
    await b.reload()
    await expect(b.locator("#timerCaption")).to_have_text("Время выдохнуть")
    await expect(b.locator("#startPause")).to_have_text("Пауза")
    end = (await stored(b))["timerEndsAt"]
    await b.evaluate("t => {Date.now=()=>t}", end)
    await b.locator("#startPause").evaluate("el => el.click()")
    await expect(b.locator("#startPause")).to_have_text("Старт")
    assert len((await stored(b))["sessionHistory"]) == 1


async def no_locks(a, b):
    before = await stored(a)
    await add(a, "Не потерять")
    await expect_storage_error(a, "Сохранение недоступно")
    await expect(a.locator("#taskInput")).to_have_value("Не потерять")
    await b.reload()
    assert (await stored(b)) == before


CASES = [two_add, queued_add, merge_fields, same_field, deleted_task, single_session,
         shared_settings, actual_minutes, rest_restore, no_locks]


async def run_case(browser, target, case):
    # Each case receives throwaway origin storage and two independent browser tabs.
    context = await browser.new_context()
    errors = []
    seed = json.dumps(dict(tasks=TASKS, timerDurations=dict(study=1, **{"break": 5}),
                           timerRemaining=60, dailyAvailableMinutes=17), ensure_ascii=False)
    await context.add_init_script(f"""
      if (location.origin === {json.dumps(target.split('/', 3)[0] + '//' + target.split('/')[2])} &&
          !localStorage.getItem({json.dumps(KEY)})) localStorage.setItem({json.dumps(KEY)}, {json.dumps(seed)});
      if ({str(case is no_locks).lower()}) Object.defineProperty(navigator, 'locks', {{value: undefined}});
      window.auditDialogs = [];
      window.alert = text => window.auditDialogs.push(text);
      const auditNow = Date.now.bind(Date);
      Date.now = () => auditNow() - 90_000;
    """)
    try:
        a, b = await asyncio.gather(context.new_page(), context.new_page())
        for page in (a, b):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(4500)
        # Seed storage in the first tab before the second starts.
        for page in (a, b):
            response = await page.goto(target, timeout=12000)
            assert response and response.ok, f"Navigation failed: {target}"
            if case is not no_locks:
                await ready(page)
        await asyncio.wait_for(case(a, b), timeout=15)
        assert not errors, errors
    finally:
        await context.close()


async def main(args):
    async with async_playwright() as pw:
        expected = expected_files(args.commit)
        api = await pw.request.new_context()
        try:
            for path, want in expected.items():
                response = await api.get(urljoin(args.url, path if path != "index.html" else "./"),
                                         timeout=12000, headers={"Cache-Control": "no-cache"})
                assert response.ok and await response.body() == want, f"Release mismatch: {path}"
            assert f"sfokusiruysya-pwa-v{args.cache}".encode() in expected["service-worker.js"], "Cache mismatch"
        except Exception as error:
            print(f"NO-GO | release verification failed | {error}")
            return 1
        finally:
            await api.dispose()
        print(f"Release verified: {args.commit} / cache v{args.cache}", flush=True)
        failure = False
        for engine in args.engines:
            passed = failed = blocked = 0
            try:
                browser = await getattr(pw, engine).launch()
            except Exception as error:
                print(f"{engine}: 0 PASS / 0 FAIL / {len(CASES)} BLOCKED | {error}")
                failure = True
                continue
            async with browser:
                for case in CASES:
                    try:
                        await run_case(browser, args.url, case)
                        print(f"{engine} PASS {case.__name__}", flush=True)
                        passed += 1
                    except Exception as error:
                        print(f"{engine} FAIL {case.__name__}: {error!s}", flush=True)
                        failed += 1
            print(f"{engine}: {passed} PASS / {failed} FAIL / {blocked} BLOCKED", flush=True)
            failure |= bool(failed)
        print("NO-GO" if failure else "GO")
        return int(failure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=URL, help="Base URL with trailing slash")
    parser.add_argument("--commit", default=COMMIT)
    parser.add_argument("--cache", default="20")
    parser.add_argument("--engines", nargs="+", choices=("chromium", "webkit"),
                        default=("chromium", "webkit"))
    raise SystemExit(asyncio.run(main(parser.parse_args())))
