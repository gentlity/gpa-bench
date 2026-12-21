"""Base class for mock sites."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from gpa_bench.world.behaviours import Change
from gpa_bench.world.state import SiteState

if TYPE_CHECKING:
    from gpa_bench.world.world import World


class Site:
    """A mock site. Subclasses set ``name`` and ``template_dir`` and implement the hooks."""

    name: str = ""
    requires_sign_in: bool = False
    links_to: tuple[str, ...] = ()  # sites this one links to: always mounted with it (trap pages)
    template_dir: Path | None = None
    filters: dict[str, Any] = {}
    _templates: Jinja2Templates | None = None

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        """Create the schema and load seed + fixture data into ``state``."""
        raise NotImplementedError

    def router(self, world: World) -> APIRouter:
        """Routes of this site, mounted by the world under ``/<name>``."""
        raise NotImplementedError

    def price_basis(self, state: SiteState) -> dict[str, int]:
        """Day-0 price per product id (used by price drift). Default: none."""
        return {}

    def apply_change(self, state: SiteState, change: Change) -> dict[str, Any]:
        """Apply a clock-driven change; return details for the event log."""
        return {}

    # -- helpers for subclasses ------------------------------------------------------------

    def templates(self) -> Jinja2Templates:
        """The (cached) Jinja environment for this site's templates."""
        if self._templates is None:
            assert self.template_dir is not None, "set template_dir on the site"
            self._templates = Jinja2Templates(directory=str(self.template_dir))
            self._templates.env.filters.update(self.filters)
        return self._templates

    def render(
        self,
        world: World,
        request: Request,
        template: str,
        context: dict[str, Any],
        facts: dict[str, Any] | None = None,
        status: int = 200,
    ):
        """Render a template and log a ``page_view`` event with the key facts shown."""
        templates = self.templates()
        ctx = {"site": self.name, "base": f"/{self.name}", **context}
        world.events.page_view(self.name, request.url.path, facts or {})
        return templates.TemplateResponse(request, template, ctx, status_code=status)
