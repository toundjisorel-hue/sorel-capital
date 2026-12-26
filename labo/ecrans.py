"""Photographie le dashboard sur iPhone (et PC avec l'option pc) et signale débordements et erreurs. Demande Playwright.

    python labo/ecrans.py <dossier du site> <dossier des images> vue,attaques,strategie/sorel [pc]"""
import asyncio
import functools
import http.server
import os
import sys
import threading

for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
    os.environ.pop(k, None)
from playwright.async_api import async_playwright  # noqa: E402

SITE, OUT = sys.argv[1], sys.argv[2]
ROUTES = sys.argv[3].split(",") if len(sys.argv) > 3 else ["vue", "classement", "strategie/sorel", "actifs", "simulateur", "ordres", "journal", "attaques", "methode", "sante"]
os.makedirs(OUT, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=SITE))
threading.Thread(target=server.serve_forever, daemon=True).start()
problems = 0


async def shoot(p, browser, options, tag):
    global problems
    b = await getattr(p, browser).launch()
    page, errors = await (await b.new_context(**options)).new_page(), []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    await page.goto(f"http://127.0.0.1:{server.server_address[1]}/", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    for r in ROUTES:
        await page.evaluate(f"location.hash = '#/{r}'")
        await page.wait_for_timeout(700)
        wide = await page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        problems += wide
        await page.screenshot(path=f"{OUT}/{tag}_{r.replace('/', '_')}.png", full_page=True)
        print(f"{tag} {r:22s} {'DÉBORDE' if wide else 'ok'}")
    problems += len(errors)
    print(tag, "erreurs :", errors or "aucune")
    await b.close()


async def main():
    async with async_playwright() as p:
        await shoot(p, "webkit", p.devices["iPhone 15 Pro"], "iphone")
        if "pc" in sys.argv[4:]:
            await shoot(p, "chromium", {"viewport": {"width": 1440, "height": 900}}, "pc")
asyncio.run(main())
sys.exit(1 if problems else 0)
