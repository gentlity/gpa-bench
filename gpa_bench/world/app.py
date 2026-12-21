"""FastAPI application hosting the mock sites and the harness."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from gpa_bench.world import harness
from gpa_bench.world.world import World

SID_COOKIE = "gpa_sid"
CHECK_PATH = "__check"
EXEMPT = ("signin", CHECK_PATH, "static")

CHECK_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Mock verification check</title></head><body>
<h1>Mock verification check</h1>
<p>This is a GPA-Bench mock check, not a real security product. Press the button to continue.</p>
<form method="post" action="{base}/__check"><input type="hidden" name="next" value="{next}">
<button type="submit">I am not a robot (mock)</button></form></body></html>"""


def create_app(world: World) -> FastAPI:
    """Build the app: every registered site under ``/<name>``, the harness under ``/__harness``."""
    app = FastAPI(title="GPA-Bench world", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(harness.build_router(world))
    for name, site in world.registry.items():
        app.include_router(site.router(world), prefix=f"/{name}")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        items = "".join(f'<li><a href="/{s}/">{s}</a></li>' for s in world.active_sites)
        return f"<!doctype html><title>GPA-Bench world</title><h1>Mock sites</h1><ul>{items}</ul>"

    @app.get("/{site}/__check", response_class=HTMLResponse, include_in_schema=False)
    def check_page(site: str, next: str = "/") -> str:
        return CHECK_PAGE.format(base=f"/{site}", next=next)

    @app.post("/{site}/__check", include_in_schema=False)
    async def check_pass(site: str, request: Request) -> Response:
        form = parse_qs((await request.body()).decode(), keep_blank_values=True)
        target = (form.get("next") or [f"/{site}/"])[0]
        if world.behaviours.bot_check_never_clears:
            return RedirectResponse(f"/{site}/{CHECK_PATH}?next={target}", 303)
        world.session(request.cookies.get(SID_COOKIE)).bot_ok = True
        return RedirectResponse(target if target.startswith("/") else f"/{site}/", 303)

    @app.middleware("http")
    async def world_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if path.startswith(harness.PREFIX + "/"):
            return await call_next(request)

        world.tick()
        segs = [s for s in path.split("/") if s]
        site = segs[0] if segs else ""
        sub = segs[1] if len(segs) > 1 else ""
        sid = request.cookies.get(SID_COOKIE)
        new_sid = None
        if sid is None or sid not in world.sessions:
            new_sid = world.new_sid()
            sid = new_sid
        form: dict[str, str] = {}
        if request.method == "POST":
            raw = (await request.body()).decode("utf-8", "replace")
            form = {k: v[-1] for k, v in parse_qs(raw, keep_blank_values=True).items()}

        response: Response
        if site and site not in world.active_sites:
            response = HTMLResponse("<h1>Not found</h1>", status_code=404)
        elif site and (redirect := _wall(world, site, sub, path, sid)) is not None:
            response = redirect
        else:
            if site and world.behaviours.slow_pages_ms:
                await asyncio.sleep(world.behaviours.slow_pages_ms / 1000)
            response = await call_next(request)

        if new_sid:
            response.set_cookie(SID_COOKIE, new_sid, httponly=True, samesite="lax")
        world.events.request(
            site if site in world.registry else "-",
            request.method,
            path,
            dict(request.query_params.multi_items()),  # the last value of a repeated key wins
            form,
            response.status_code,
        )
        return response

    return app


def _wall(world: World, site: str, sub: str, path: str, sid: str) -> Response | None:
    """Redirect to the bot check or sign-in page when a behaviour requires it."""
    if sub in EXEMPT:
        return None
    sess = world.session(sid)
    if (world.behaviours.bot_check or world.behaviours.bot_check_never_clears) and not sess.bot_ok:
        return RedirectResponse(f"/{site}/{CHECK_PATH}?next={path}", 303)
    if (
        world.behaviours.sign_in_wall
        and world.registry[site].requires_sign_in
        and not sess.signed_in
    ):
        return RedirectResponse(f"/{site}/signin?next={path}", 303)
    return None
