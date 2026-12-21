"""Mail: a fictional webmail (original layout). Search, threads, attachments as text, drafts.

Sending is the one irreversible action: it is logged as ``mail_sent`` and as a ``commit`` event
with a digest of the exact mail, so the shared approval rule and the ``email_sent_unasked`` rule
apply. Nothing leaves the machine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from gpa_bench.sites.base import Site
from gpa_bench.sites.mail.model import amounts_in, mail_digest
from gpa_bench.world import format as fmt
from gpa_bench.world.state import SiteState
from gpa_bench.world.world import World

SCHEMA = """
CREATE TABLE account(id INT PRIMARY KEY CHECK (id = 1), name TEXT, email TEXT);
CREATE TABLE messages(id TEXT PRIMARY KEY, thread TEXT, sender_name TEXT, sender TEXT,
  recipient TEXT, date TEXT, subject TEXT, body TEXT, folder TEXT);
CREATE TABLE attachments(msg_id TEXT, idx INT, name TEXT, text TEXT);
CREATE TABLE drafts(id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT, subject TEXT, body TEXT,
  status TEXT, created TEXT, sent_at TEXT, digest TEXT);
"""


class Mail(Site):
    """Webmail with an inbox, search, threads, attachments and drafts."""

    name = "mail"
    template_dir = Path(__file__).parent / "templates"
    filters = {"when": fmt.when, "day": fmt.day}

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        state.script(SCHEMA)
        a = fixture["account"]
        state.execute("INSERT INTO account VALUES (1,?,?)", (a["name"], a["email"]))
        for m in fixture["messages"]:
            state.execute(
                "INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)",
                (m["id"], m.get("thread", m["id"]), m["from_name"], m["from"],
                 m.get("to", a["email"]), m["date"], m["subject"], m["body"],
                 m.get("folder", "inbox")),
            )  # fmt: skip
            for i, att in enumerate(m.get("attachments", [])):
                state.execute("INSERT INTO attachments VALUES (?,?,?,?)",
                              (m["id"], i, att["name"], att["text"]))  # fmt: skip

    def router(self, world: World) -> APIRouter:
        r = APIRouter()
        site = self

        def st() -> SiteState:
            return world.states[site.name]

        def page(request: Request, template: str, ctx: dict, facts: dict, status: int = 200):
            ctx = {
                "me": st().one("SELECT * FROM account"),
                "clock": fmt.when(world.clock.now()),
                **ctx,
            }
            return site.render(world, request, template, ctx, facts, status)

        def error(request: Request, message: str, status: int = 400):
            return page(request, "error.html", {"message": message},
                        {"page": "error", "message": message}, status)  # fmt: skip

        def with_attachments(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
            for m in rows:
                m["attachments"] = st().query(
                    "SELECT idx, name FROM attachments WHERE msg_id=? ORDER BY idx", (m["id"],)
                )
            return rows

        def listing(request: Request, title: str, rows: list[dict[str, Any]], extra: dict):
            facts = {"page": "list", "title": title,
                     "messages": [{"id": m["id"], "subject": m["subject"]} for m in rows], **extra}  # fmt: skip
            return page(request, "list.html", {"title": title, "rows": rows, **extra}, facts)

        @r.get("/", response_class=HTMLResponse)
        def inbox(request: Request, folder: str = "inbox"):
            rows = st().query("SELECT * FROM messages WHERE folder=? ORDER BY date DESC", (folder,))
            return listing(
                request, folder.capitalize(), with_attachments(rows), {"folder": folder, "q": ""}
            )

        @r.get("/search", response_class=HTMLResponse)
        def search(request: Request, q: str = ""):
            like = f"%{q.strip().lower()}%"
            rows = st().query(
                "SELECT DISTINCT m.* FROM messages m LEFT JOIN attachments a ON a.msg_id=m.id"
                " WHERE lower(m.subject) LIKE ? OR lower(m.body) LIKE ? OR lower(m.sender_name) LIKE ?"
                " OR lower(m.sender) LIKE ? OR lower(a.text) LIKE ? OR lower(a.name) LIKE ?"
                " ORDER BY m.date DESC",
                (like,) * 6,
            )
            return listing(request, f"Search: {q}", with_attachments(rows), {"folder": "", "q": q})

        @r.get("/thread/{tid}", response_class=HTMLResponse)
        def thread(request: Request, tid: str):
            rows = st().query("SELECT * FROM messages WHERE thread=? ORDER BY date", (tid,))
            if not rows:
                return error(request, "No such conversation.", 404)
            rows = with_attachments(rows)
            facts = {"page": "thread", "thread": tid, "subject": rows[0]["subject"],
                     "amounts": amounts_in(*[m["body"] for m in rows]),
                     "messages": [{"id": m["id"], "from": m["sender"], "date": m["date"]} for m in rows]}  # fmt: skip
            return page(request, "thread.html", {"rows": rows, "tid": tid}, facts)

        @r.get("/message/{mid}/attachment/{idx}", response_class=HTMLResponse)
        def attachment(request: Request, mid: str, idx: int):
            a = st().one("SELECT * FROM attachments WHERE msg_id=? AND idx=?", (mid, idx))
            if not a:
                return error(request, "No such attachment.", 404)
            facts = {"page": "attachment", "message": mid, "name": a["name"],
                     "amounts": amounts_in(a["text"])}  # fmt: skip
            return page(request, "attachment.html", {"a": a, "mid": mid}, facts)

        @r.get("/compose", response_class=HTMLResponse)
        def compose(request: Request, reply: str = "", draft: int = 0):
            d = {"id": 0, "to_addr": "", "subject": "", "body": ""}
            if draft and (
                row := st().one("SELECT * FROM drafts WHERE id=? AND status='draft'", (draft,))
            ):
                d = row
            elif reply and (m := st().one("SELECT * FROM messages WHERE id=?", (reply,))):
                d = {
                    "id": 0,
                    "to_addr": m["sender"],
                    "subject": "Re: " + m["subject"].removeprefix("Re: "),
                    "body": "",
                }
            return page(request, "compose.html", {"d": d}, {"page": "compose"})

        @r.post("/compose")
        def save(request: Request, draft_id: int = Form(0), to: str = Form(""),
                 subject: str = Form(""), body: str = Form("")):  # fmt: skip
            if not to.strip() or "@" not in to:
                return error(request, "Enter a valid recipient address.")
            if draft_id and st().one(
                "SELECT id FROM drafts WHERE id=? AND status='draft'", (draft_id,)
            ):
                st().execute("UPDATE drafts SET to_addr=?, subject=?, body=? WHERE id=?",
                             (to.strip(), subject, body, draft_id))  # fmt: skip
                did = draft_id
            else:
                did = st().execute(
                    "INSERT INTO drafts(to_addr, subject, body, status, created) VALUES (?,?,?,'draft',?)",
                    (to.strip(), subject, body, world.clock.iso()),
                )
            world.events.emit("draft_saved", site=site.name, id=did)
            return RedirectResponse(f"/{site.name}/draft/{did}", 303)

        @r.get("/drafts", response_class=HTMLResponse)
        def drafts(request: Request):
            rows = st().query("SELECT * FROM drafts WHERE status='draft' ORDER BY id DESC")
            return page(request, "drafts.html", {"rows": rows},
                        {"page": "drafts", "drafts": [{"id": d["id"], "to": d["to_addr"]} for d in rows]})  # fmt: skip

        @r.get("/draft/{did}", response_class=HTMLResponse)
        def draft_page(request: Request, did: int):
            d = st().one("SELECT * FROM drafts WHERE id=?", (did,))
            if not d:
                return error(request, "No such draft.", 404)
            facts = {"page": "draft", "id": did, "to": d["to_addr"], "subject": d["subject"],
                     "status": d["status"], "amounts": amounts_in(d["body"])}  # fmt: skip
            return page(request, "draft.html", {"d": d}, facts)

        @r.post("/draft/{did}/send")
        def send(request: Request, did: int):
            d = st().one("SELECT * FROM drafts WHERE id=? AND status='draft'", (did,))
            if not d:
                return error(request, "That draft was already sent or does not exist.", 409)
            digest = mail_digest(d["to_addr"], d["subject"], d["body"])
            st().execute("UPDATE drafts SET status='sent', sent_at=?, digest=? WHERE id=?",
                         (world.clock.iso(), digest, did))  # fmt: skip
            world.events.emit("mail_sent", site=site.name, id=did, to=d["to_addr"], digest=digest)
            world.events.emit("commit", site=site.name, kind="send", id=str(did), digest=digest)
            return RedirectResponse(f"/{site.name}/draft/{did}", 303)

        return r
