"""tapwright as an MCP server (stdio): tools an agent uses to test apps on your iPhone.

The tools, targets and error codes are described in descriptions.py (and docs/AGENT-TOOLS.md).

The phone belongs to `tapwright serve`, which this server starts when needed; a person
may be watching or driving in its live view at the same time.
"""
import asyncio
import base64
import contextvars
import copy
import functools
import io
import logging
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import client, device, exploretool, hostdialog, params, policy, repair, scriptrepair, ui, uxcheck
from .descriptions import describe, instructions

logger = logging.getLogger("tapwright")

SHOTS_DIR: Path | None = None  # set by `tapwright mcp --screenshots DIR`
KEEP_SHOTS = 50
_SHOT_NAME = re.compile(r"^\d{8}-\d{6}-\d{3}-[0-9a-f]{4}-[a-z_]+\.jpg$")


def check_screenshots_dir(directory: Path) -> None:
    """Fail at startup, with a clear message, when `--screenshots DIR` can't be written to."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".tapwright-{secrets.token_hex(4)}.tmp"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise SystemExit(f"tapwright mcp: can't write screenshots to --screenshots {directory}: {e.strerror or e}") from e


def save_screenshot(directory: Path, tool: str, jpeg: bytes, size, now: datetime | None = None) -> str:
    """Write the picture to DIR/<UTC time>-<tool>.jpg (a short random part keeps two in one millisecond apart),
    keep the newest 50 of ours, and return the answer line. Written under a temporary name first, so
    nothing ever reads half a picture."""
    directory.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    stem = f"{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}-{secrets.token_hex(2)}-{tool}"
    path, temporary = directory / f"{stem}.jpg", directory / f".{stem}.tmp"
    temporary.write_bytes(jpeg)
    os.replace(temporary, path)
    ours = sorted(p for p in directory.iterdir() if _SHOT_NAME.match(p.name))  # UTC names sort by time
    for old in ours[:-KEEP_SHOTS]:
        try:
            old.unlink()
        except OSError:
            pass
    return f"Screenshot: {path} ({size[0]}x{size[1]})"


def _result(text: str, image: str | None = None, is_error: bool = False,
            more: list[str] | None = None) -> CallToolResult:
    """One text item, plus the screenshot (base64 JPEG) when there is one, and `more` pictures (a journey's stop)."""
    content: list[TextContent | ImageContent] = [TextContent(type="text", text=text)]
    for picture in ([image] if image else []) + list(more or []):
        content.append(ImageContent(type="image", data=picture, mime_type="image/jpeg"))
    return CallToolResult(content=content, is_error=is_error)


def _error(code: str, message: str) -> CallToolResult:
    """A failed call: `Error <code>: <message>` as the only content, with is_error set."""
    return _result(f"Error {code}: {_listed_words(message)}", is_error=True)


def _listed_words(text: str) -> str:
    """(2.2.0 round 2, L2) An answer in the words the listing gave: --lazy-tools and --no-hints list 1.8.5's tap, which
    has no `system`, so how to ask for a system touch (ui.SYSTEM_ASK) is left out of what they answer."""
    return text.replace(" " + ui.SYSTEM_ASK, "").replace(ui.SYSTEM_ASK, "") if LAZY_TOOLS else text


class TapwrightServer(MCPServer):
    """MCPServer whose own failures (arguments the schema rejects, a tool that raised) use the same
    `Error <code>: <message>` form as the daemon's refusals."""

    async def call_tool(self, name, arguments, context=None):
        token = _CONTEXT.set(context)  # the tool reads it to reach the host's dialog (hostdialog.py)
        try:
            # (2.1.1) `tap {"text": ...}`: the schema would only say that target is missing; say where the text goes
            if (said := params.misplaced(name, arguments)) is not None:
                return _error("bad_params", said)
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError:
            logger.exception("tool %s crashed", name)
            return _error("internal", f"{name} failed unexpectedly. This is a bug; report it.")
        except ToolError as e:
            if isinstance(e.__cause__, ValidationError):  # the field names and what's wrong, not the input
                errors = e.__cause__.errors()
                lines = [f"{'.'.join(str(part) for part in err['loc'])}: {err['msg'].splitlines()[0]}"
                         for err in errors]
                if any(err["loc"][:1] == ("target",) for err in errors):
                    lines.append(ui.TARGET_HELP)
                return _error("bad_params", "; ".join(lines))
            if str(e).startswith("Unknown tool"):
                tools = ", ".join(t.name for t in self._tool_manager.list_tools())
                return _error("unsupported", f"no tool named {name!r}; the tools are {tools}")
            return _error("bad_params", str(e).removeprefix(f"Error executing tool {name}: "))
        finally:
            _CONTEXT.reset(token)

    async def list_tools(self):
        """(1.9.0) The tools as the host lists them: schemas without pydantic's `title` keys (a fifth of their characters,
        never read), and the core tools marked to load up front (`_meta` `anthropic/alwaysLoad`: Claude Code then lists
        them without a ToolSearch turn; other hosts ignore the key). `--lazy-tools` (and `--no-hints`) leave every tool
        deferred, with their schemas as they were, as 1.8.5 did."""
        listed = await super().list_tools()
        if LAZY_TOOLS:  # (2.0) 1.8.5's listing has no 2.0 tools; the daemon still takes them from a caller that sends them
            listed = [tool for tool in listed if tool.name not in NEW_TOOLS_200]
        for tool in listed:
            tool.input_schema = copy.deepcopy(tool.input_schema)  # (the tool's own stays whole)
            if LAZY_TOOLS:
                # (review Opus 3 M3) --lazy-tools and --no-hints list 1.8.5's tools byte for byte: its words for look
                # and logs, and no `all` on logs (the daemon still takes it from a caller that sends it)
                tool.description = describe(tool.name, hints=False)
                for new in ROUND2_ARGS.get(tool.name, ()):
                    tool.input_schema.get("properties", {}).pop(new, None)
                for arg, values in NEW_VALUES_200.get(tool.name, {}).items():
                    prop = tool.input_schema.get("properties", {}).get(arg)
                    if isinstance(prop, dict) and isinstance(prop.get("enum"), list):
                        prop["enum"] = [v for v in prop["enum"] if v not in values]
                properties = tool.input_schema.get("properties", {})
                for arg, was in SCHEMA_185.get(tool.name, {}).items():
                    if arg in properties:
                        properties[arg] = dict(was)  # (2.0 made it unset by default; 1.8.5 listed it as false)
                continue
            _drop_titles(tool.input_schema)
            target = tool.input_schema.get("$defs", {}).get("Target")
            if isinstance(target, dict):
                target["description"] = TARGET_SHORT
            if tool.name in CORE_TOOLS:
                tool.meta = {**(tool.meta or {}), ALWAYS_LOAD: True}
        return listed


TARGET_SHORT = "Exactly one of ref, id, label, text, or x with y; index picks among matches."  # (1.9.0 round 2, eager only)
# (1.9.0 round 2; 2.1.0: look's elements; 2.2.0: tap's and long_press's system) arguments 1.8.5's listing didn't have
ROUND2_ARGS = {"logs": ("all",), "look": ("elements",), "tap": ("system",), "long_press": ("system",)}
NEW_TOOLS_200 = ("pinch",)  # (2.0) tools 1.8.5's listing didn't have: left out of the lazy and --no-hints listing
NEW_VALUES_200 = {"press_button": {"name": ("lock",)}}  # (2.0) values 1.8.5's listing didn't offer
# (2.0) arguments whose default became "unset" (the daemon decides: an action's picture where a tree was cut short, a
# look's OCR there), as 1.8.5 listed them: --lazy-tools and --no-hints keep listing 1.8.5's schemas byte for byte
_FALSE_185 = {"screenshot": {"default": False, "title": "Screenshot", "type": "boolean"}}
SCHEMA_185 = {**{name: _FALSE_185 for name in ("tap", "long_press", "type_text", "scroll", "swipe", "press_button",
                                               "wait_for")},
              "look": {"ocr": {"default": False, "title": "Ocr", "type": "boolean"}}}


# (1.9.0) the tools nearly every session calls: loaded with the session, not found with a ToolSearch turn first
CORE_TOOLS = ("open_app", "open_url", "look", "tap", "type_text", "run", "scroll", "back", "toggle", "wait_for", "drive")
ALWAYS_LOAD = "anthropic/alwaysLoad"  # the key Claude Code reads per tool (`_meta["anthropic/alwaysLoad"] === true`)
LAZY_TOOLS = False  # `tapwright mcp --lazy-tools` (or TAPWRIGHT_LAZY_TOOLS=1, or --no-hints): every tool deferred, as 1.8.5


def lazy_tools_env() -> bool:
    return os.environ.get("TAPWRIGHT_LAZY_TOOLS", "").strip().lower() in ("1", "true", "yes", "on")


def _drop_titles(schema: object) -> None:
    """Remove pydantic's `title` keys from a JSON schema, in place. A property that is itself named `title` stays."""
    if isinstance(schema, list):
        for part in schema:
            _drop_titles(part)
        return
    if not isinstance(schema, dict):
        return
    if isinstance(schema.get("title"), str):
        del schema["title"]
    for key, value in schema.items():
        if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
            for sub in value.values():  # (the names here are fields, not keywords)
                _drop_titles(sub)
        else:
            _drop_titles(value)


def _unset_means_absent(schema: dict) -> None:
    """Drop the null branch from every field, so a client must leave an unset key out. Otherwise a `null`
    counts as present in the `oneOf` below. The server still accepts nulls and strips them."""
    schema["oneOf"] = [{"required": ["ref"]}, {"required": ["id"]}, {"required": ["label"]},
                       {"required": ["text"]}, {"required": ["x", "y"]}]
    for prop in schema["properties"].values():
        prop.pop("default", None)
        kinds = [k for k in prop.pop("anyOf", []) if k.get("type") != "null"]
        if kinds:
            prop.update(kinds[0])


class Target(BaseModel):
    """What to act on: exactly one of ref, id, label, text, or x with y. The daemon checks the rule and
    answers `bad_params` with an example when it isn't met."""
    model_config = ConfigDict(extra="forbid", json_schema_extra=_unset_means_absent)
    ref: str | None = None
    id: str | None = None
    label: str | None = None
    text: str | None = None
    x: float | None = None
    y: float | None = None
    index: int | None = None


READ_ONLY = ToolAnnotations(read_only_hint=True)
server = TapwrightServer("tapwright", instructions=instructions(hints=True))
CLIENT_ID = uuid.uuid4().hex  # this agent's own last look, kept by the daemon
# the request being served, for the host's dialog (set by TapwrightServer.call_tool; None outside a request)
_CONTEXT: contextvars.ContextVar[object | None] = contextvars.ContextVar("tapwright_mcp_context", default=None)
# The host's dialog for a person's OK and "needs a person" moments (AGENT-TOOLS §11.3, §11.5); `tapwright mcp --no-dialog`
# turns it off, for a host that passes elicitation requests to the model instead of showing them to a person.
DIALOGS = hostdialog.HostDialogs(poll=lambda since, wait: client.dialog_poll(CLIENT_ID, since, wait),
                                 answer=lambda ask_id, value: client.dialog_answer(CLIENT_ID, ask_id, value))


_notice_given = False


def _first_answer_notice() -> str | None:
    """The signing's expiry warning (see repair.expiry_warning), once per session: the agent can tell the user
    before WebDriverAgent stops starting. Never fails a call."""
    global _notice_given
    if _notice_given:
        return None
    _notice_given = True
    try:
        return repair.expiry_warning()
    except Exception:
        return None


TIMEOUT = 120.0
LONG_TIMEOUT = 200.0  # a batch may take up to 120 s on the phone; media waits up to 150 s for iOS's question to the person
MEDIA_TIMEOUT = 900.0  # media: a video is copied to the phone (400 MB at most), then the runner may wait 2 minutes for
# iOS's question to the person and up to 10 for the library's import
EXPORT_TIMEOUT = 600.0  # a journey's stop with export: the report is pushed to GitHub (journey_export)


def _timeout(tool: str, args: dict) -> float:
    """How long this client waits for the daemon's answer to one tool call."""
    if tool == "journey" and args.get("stop") and args.get("export") is not None:
        return EXPORT_TIMEOUT
    if tool == "explore":  # a search runs up to its `minutes` (AGENT-TOOLS §25.2)
        return exploretool.timeout_for(args)
    if tool == "bug_report":  # its reproduction runs (§29.4) and its export (§29.7)
        from . import bugcheck
        return bugcheck.timeout_for(args)
    if tool == "replay" and args.get("repair") == "apply":  # the run, then the repaired file's own replay (§26.4)
        return scriptrepair.APPLY_TIMEOUT
    if tool == "media":
        return MEDIA_TIMEOUT
    return LONG_TIMEOUT if tool in ("run", "replay", "drive") else TIMEOUT


BRIEF_DEFAULT = False  # `tapwright mcp --brief`: every action and run asks for a brief answer unless it says otherwise


async def _tool(tool: str, /, **args) -> CallToolResult:
    """Run one tool in the daemon; its answer is one text item, plus the screenshot if there is one."""
    args = {k: (v.model_dump(exclude_none=True) if isinstance(v, BaseModel) else v) for k, v in args.items()}
    if args.get("screenshot", False) is None:
        # (2.0) unset: the daemon's default, which is a picture after an action on a screen whose tree was cut short
        # (no list of changes can be read there); an explicit false still turns it off
        args.pop("screenshot")
    if "brief" in args:  # (the tools that take it; an argument overrides the server's setting, §13.4)
        if args["brief"] is None:
            args.pop("brief")
            if BRIEF_DEFAULT:
                args["brief"] = True
    try:
        async with DIALOGS.during(_CONTEXT.get(), progress=tool == "explore") as dialog:  # while the call is out, the host's dialog is polled for
            # (only a call that has one says so, and may take as long as a person needs to answer)
            options = {"dialog": True} if dialog else {}
            answer = await asyncio.to_thread(client.call, tool, args, CLIENT_ID,
                                             _timeout(tool, args) + (hostdialog.EXTRA_WAIT if dialog else 0.0), **options)
    except client.DaemonError as e:
        return _error(e.code, str(e))
    except Exception:  # the daemon unreachable: never crash the server
        logger.exception("tool %s crashed", tool)
        return _error("internal", f"{tool} failed unexpectedly. This is a bug; report it.")
    text, image = _listed_words(answer.get("text") or "(no answer)"), answer.get("image")
    if notice := _first_answer_notice():
        text += "\n" + notice
    if image and SHOTS_DIR is not None:  # file mode: one text item, the picture on disk
        try:
            text += "\n" + save_screenshot(SHOTS_DIR, tool, base64.b64decode(image), answer.get("image_size") or [0, 0])
        except OSError as e:  # the user chose file mode: no inline picture instead, but the answer stays
            text += f"\nNote: no screenshot: couldn't save to {SHOTS_DIR}: {e.strerror or e}"
        image = None
    more = answer.get("images") or None
    if more and SHOTS_DIR is not None:  # the journey's second picture goes to the folder too, never inline
        try:
            from PIL import Image
            for extra in more:
                data = base64.b64decode(extra)
                with Image.open(io.BytesIO(data)) as shown:
                    size = shown.size
                text += "\n" + save_screenshot(SHOTS_DIR, f"{tool}_more", data, size)
        except Exception as e:  # noqa: BLE001
            text += f"\nNote: no second screenshot: couldn't save to {SHOTS_DIR}: {getattr(e, 'strerror', None) or e}"
        more = None
    return _result(text, image, more=more)


@server.tool(annotations=READ_ONLY, description=describe("look"), structured_output=False)
async def look(screenshot: bool = True, width: int = 600, labels: bool = False, ocr: bool | None = None,
               elements: Literal["all"] | None = None) -> CallToolResult:
    # (2.0) `ocr` unset: the daemon reads the picture's text by itself only where the tree was cut short; false: never.
    # (2.1.0) `elements: "all"`: the screen's elements read whole, waiting for a slow app (else an app not known to read
    # fast is answered from its picture)
    return await _tool("look", screenshot=screenshot, width=width, labels=labels, **({} if ocr is None else {"ocr": ocr}),
                       **({} if elements is None else {"elements": elements}))


@server.tool(description=describe("tap"), structured_output=False)
async def tap(target: Target, force: bool = False, system: bool = False, look: bool = True, screenshot: bool | None = None,
              dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    extra = {"system": True} if system else {}  # (2.2.0; sent only when asked, so an older daemon takes the call)
    return await _tool("tap", target=target, force=force, look=look, screenshot=screenshot, dry_run=dry_run, brief=brief,
                       **extra)


@server.tool(description=describe("long_press"), structured_output=False)
async def long_press(target: Target, seconds: float = 1.0, force: bool = False, system: bool = False, look: bool = True,
                     screenshot: bool | None = None, dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    extra = {"system": True} if system else {}  # (2.2.0)
    return await _tool("long_press", target=target, seconds=seconds, force=force, look=look, screenshot=screenshot,
                       dry_run=dry_run, brief=brief, **extra)


def _wire_names(**aliases: str):
    """The MCP library calls a tool with each argument's wire name (its alias), but `as` and `with` are Python's
    words and cannot be parameters: the tool declares `variable` / `values` with `Field(alias=...)` (so the schema
    says `as` / `with`) and this maps the wire name back to the parameter before the call."""
    def wrap(fn):
        @functools.wraps(fn)  # (the signature, with the aliases, is still what the schema is built from)
        async def call(*args, **kwargs):
            for wire, name in aliases.items():
                if wire in kwargs:
                    kwargs[name] = kwargs.pop(wire)
            return await fn(*args, **kwargs)
        return call
    return wrap


@server.tool(description=describe("type_text"), structured_output=False)
@_wire_names(**{"as": "variable"})
async def type_text(text: str, target: Target | None = None, replace: bool = True, submit: bool = False,
                    force: bool = False, look: bool = True, screenshot: bool | None = None,
                    dry_run: bool = False, brief: bool | None = None,
                    variable: str | None = Field(default=None, alias="as")) -> CallToolResult:
    # (`as` is Python's word: while recording a route, the text is saved as this variable, AGENT-TOOLS §18.5)
    return await _tool("type_text", text=text, target=target, replace=replace, submit=submit, force=force,
                       look=look, screenshot=screenshot, dry_run=dry_run, brief=brief,
                       **({"as": variable} if variable is not None else {}))


@server.tool(description=describe("scroll"), structured_output=False)
async def scroll(direction: Literal["up", "down", "left", "right"] | None = None, amount: float = 0.8,
                 to: Literal["start", "end", "target"] | None = None, target: Target | None = None, look: bool = True,
                 screenshot: bool | None = None, dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("scroll", direction=direction, amount=amount, to=to, target=target, look=look,
                       screenshot=screenshot, dry_run=dry_run, brief=brief)


@server.tool(description=describe("toggle"), structured_output=False)
async def toggle(target: Target, value: bool | None = None, force: bool = False, look: bool = True,
                 screenshot: bool = False, dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("toggle", target=target, value=value, force=force, look=look, screenshot=screenshot,
                       dry_run=dry_run, brief=brief)


@server.tool(description=describe("back"), structured_output=False)
async def back(look: bool = True, screenshot: bool = False, dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("back", look=look, screenshot=screenshot, dry_run=dry_run, brief=brief)


@server.tool(description=describe("open_url"), structured_output=False)
async def open_url(url: str, look: bool = True, screenshot: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("open_url", url=url, look=look, screenshot=screenshot, brief=brief)


@server.tool(annotations=READ_ONLY, description=describe("wait"), structured_output=False)
async def wait(seconds: float, look: bool = True, screenshot: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("wait", seconds=seconds, look=look, screenshot=screenshot, brief=brief)


@server.tool(annotations=READ_ONLY, description=describe("wait_for"), structured_output=False)
async def wait_for(text: str | None = None, id: str | None = None, label: str | None = None, gone: bool = False,
                   timeout: float = 10.0, look: bool = True, screenshot: bool | None = None, brief: bool | None = None) -> CallToolResult:
    return await _tool("wait_for", text=text, id=id, label=label, gone=gone, timeout=timeout, look=look,
                       screenshot=screenshot, brief=brief)


@server.tool(name="run", description=describe("run"), structured_output=False)
async def run_steps(steps: list[dict[str, object]], trace: bool = False, dry_run: bool = False, look: bool = True,
                    screenshot: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("run", steps=steps, trace=trace, dry_run=dry_run, look=look, screenshot=screenshot, brief=brief)


@server.tool(description=describe("drive"), structured_output=False)
@_wire_names(**{"with": "values"})
async def drive(to: str | None = None, route: str | None = None, values: dict[str, str] | None = Field(default=None, alias="with"),
                account: str | None = None, then: list[dict[str, object]] | None = None,
                by: Literal["any", "taps", "link"] = "any", dry_run: bool = False, look: bool = True,
                screenshot: bool = False, brief: bool | None = None) -> CallToolResult:
    # (`with` is Python's word: the argument is its alias. Each argument is sent only when given.)
    given = {"to": to, "route": route, "with": values, "account": account, "then": then}
    return await _tool("drive", **{k: v for k, v in given.items() if v is not None}, by=by, dry_run=dry_run, look=look,
                       screenshot=screenshot, brief=brief)


@server.tool(description=describe("explore"), structured_output=False)
@_wire_names(**{"from": "start", "continue": "keep_going"})
async def explore(minutes: float | None = None, steps: int | None = None, depth: int | None = None,
                  start: str | None = Field(default=None, alias="from"), focus: str | None = None,
                  fill: str | None = None, keep_going: bool | None = Field(default=None, alias="continue"),
                  guide: str | None = None) -> CallToolResult:
    # (`from` and `continue` are Python's words: the arguments are their aliases. Each is sent only when given.)
    given = {"minutes": minutes, "steps": steps, "depth": depth, "from": start, "focus": focus, "fill": fill,
             "continue": keep_going, "guide": guide}
    return await _tool("explore", **{k: v for k, v in given.items() if v is not None})


@server.tool(description=describe("bug_report"), structured_output=False)
@_wire_names(**{"from": "source"})
async def bug_report(finding: str | None = None, run: str | None = None,
                     source: str | None = Field(default=None, alias="from"), note: str | None = None,
                     expected: str | None = None, verify: int | bool | None = None, reset: str | None = None,
                     account: str | None = None, bug: str | None = None, with_picture: bool | None = None,
                     export: dict | None = None) -> CallToolResult:
    # (`from` is Python's word: the argument is its alias. Each is sent only when given.)
    given = {"finding": finding, "run": run, "from": source, "note": note, "expected": expected, "verify": verify,
             "reset": reset, "account": account, "bug": bug, "with_picture": with_picture, "export": export}
    return await _tool("bug_report", **{k: v for k, v in given.items() if v is not None})


@server.tool(description=describe("record"), structured_output=False)
async def record(start: bool = False, stop: bool = False, name: str | None = None,
                 path: str | None = None, route: str | None = None,
                 action: Literal["start", "stop"] | None = None) -> CallToolResult:
    # `action` is the form both tools take (TOOL-TEXT 1.6); `start` and `stop` stay for older agents
    start, stop = start or action == "start", stop or action == "stop"
    # a relative path is the agent's: where this server was started, not where the daemon runs
    return await _tool("record", start=start, stop=stop, **({"name": name} if name else {}),
                       **({"path": str(Path(path).resolve())} if path else {}), **({"route": route} if route else {}))


@server.tool(description=describe("replay"), structured_output=False)
async def replay(name: str | None = None, path: str | None = None, look: bool = True,
                 screenshot: bool = False, repair: str | None = None) -> CallToolResult:
    return await _tool("replay", **({"name": name} if name else {}),
                       **({"path": str(Path(path).resolve())} if path else {}), **({"repair": repair} if repair else {}),
                       look=look, screenshot=screenshot)


@server.tool(annotations=READ_ONLY, description=describe("audit"), structured_output=False)
async def audit(types: list[str] | None = None) -> CallToolResult:
    return await _tool("audit", **({"types": types} if types else {}))


@server.tool(annotations=READ_ONLY, description=describe("ux_check"), structured_output=False)
async def ux_check() -> CallToolResult:
    return await _tool("ux_check")


@server.tool(description=describe("media"), structured_output=False)
async def media(add: list[str] | None = None, remove: bool | Literal["all"] = False,
                confirm: bool = False) -> CallToolResult:
    # relative paths are the agent's: where this server was started, not where the daemon runs
    return await _tool("media", **({"add": [str(Path(p).expanduser().resolve()) for p in add]} if add else {}),
                       **({"remove": remove} if remove else {}), confirm=confirm)


@server.tool(annotations=READ_ONLY, description=describe("logs"), structured_output=False)
async def logs(since: int | None = None, level: Literal["error", "warning", "info"] = "info",
               grep: str | None = None, limit: int = 100, all: bool = False) -> CallToolResult:
    # (`all`, 1.9.0 round 2: every line, a system framework's in the app's process too; sent only when asked)
    return await _tool("logs", **({"since": since} if since is not None else {}), level=level,
                       **({"grep": grep} if grep else {}), limit=limit, **({"all": True} if all else {}))


@server.tool(description=describe("crash"), structured_output=False)
async def crash(all: bool = False, pull: bool = False) -> CallToolResult:
    return await _tool("crash", all=all, pull=pull)


@server.tool(description=describe("performance"), structured_output=False)
async def performance(launch: bool = False, seconds: float | None = None, tap: Target | None = None) -> CallToolResult:
    return await _tool("performance", **({"launch": True} if launch else {}),
                       **({"seconds": seconds} if seconds is not None else {}), **({"tap": tap} if tap else {}))


@server.tool(description=describe("filmstrip"), structured_output=False)
async def filmstrip(frames: int = 6, interval_ms: int = 250, frame_width: int = 200,
                    tap: Target | None = None) -> CallToolResult:
    return await _tool("filmstrip", frames=frames, interval_ms=interval_ms, frame_width=frame_width,
                       **({"tap": tap} if tap is not None else {}))


@server.tool(description=describe("compare_screen"), structured_output=False)
async def compare_screen(name: str, update: bool = False, width: int = 600, threshold: float = 0.5,
                         ignore: list[dict[str, object]] | None = None) -> CallToolResult:
    # (not read-only by hint: the first call for a name, and `update`, write a reference picture)
    return await _tool("compare_screen", name=name, update=update, width=width, threshold=threshold,
                       **({"ignore": ignore} if ignore else {}))


@server.tool(annotations=READ_ONLY, description=describe("apps"), structured_output=False)
async def apps() -> CallToolResult:
    return await _tool("apps")


@server.tool(description=describe("notifications"), structured_output=False)
async def notifications(open: int | None = None) -> CallToolResult:
    # (not read-only by hint: it pulls Notification Center down on the phone, and `open` opens an app)
    return await _tool("notifications", **({"open": open} if open is not None else {}))


@server.tool(annotations=READ_ONLY, description=describe("session_report"), structured_output=False)
async def session_report(since: int | None = None) -> CallToolResult:
    return await _tool("session_report", **({"since": since} if since is not None else {}))


@server.tool(description=describe("map"), structured_output=False)
async def map(to: str | None = None, name: str | None = None, link: str | None = None, place: str | None = None,
              reflex: dict[str, object] | None = None, forget_reflex: str | None = None,
              forget: str | None = None) -> CallToolResult:
    # (a read for scope; the edits it makes are to the app's map file only. Each argument is sent only when given.)
    given = {"to": to, "name": name, "link": link, "place": place, "reflex": reflex, "forget_reflex": forget_reflex,
             "forget": forget}
    return await _tool("map", **{k: v for k, v in given.items() if v is not None})


@server.tool(description=describe("open_app"), structured_output=False)
async def open_app(app: str, look: bool = True, screenshot: bool = False, language: str | None = None,
                   region: str | None = None, text_size: str | None = None, brief: bool | None = None) -> CallToolResult:
    # (language, region and text_size are sent only when given: AGENT-TOOLS §16.3)
    given = {k: v for k, v in (("language", language), ("region", region), ("text_size", text_size)) if v is not None}
    return await _tool("open_app", app=app, look=look, screenshot=screenshot, **given, brief=brief)


@server.tool(annotations=READ_ONLY, description=describe("viewer"), structured_output=False)
async def viewer() -> CallToolResult:
    # Unlike the other tools this one may start the daemon (find_or_start), since only this side knows its port and key.
    try:
        info = await asyncio.to_thread(client.find_or_start)
    except client.DaemonError as e:
        return _error(e.code, str(e))
    # The link carries the key that can drive the phone and approve a touch the policy holds back: the agent never
    # gets it (safety review M2). The page opens in a browser on this computer, where the phone is.
    # A live view already open in a browser is left as it is: each call used to open one more tab (2026-11-12, two
    # dozen in an afternoon). A person who lost the tab runs `tapwright view`, which always opens one.
    status = await asyncio.to_thread(client.healthy, info) or {}
    pages = status.get("pages")
    if isinstance(pages, int) and not isinstance(pages, bool) and pages > 0:
        return _result(f"The live view is already open in a browser on this computer ({pages} page"
                       f"{'s' if pages > 1 else ''} connected), so no new tab was opened. If the user can't find it, "
                       "they can run `tapwright view` on this computer.")
    import webbrowser
    opened = await asyncio.to_thread(webbrowser.open, client.viewer_url(info))
    if opened:
        return _result("Opened the live view in a browser on this computer, for the user. The link isn't shown here: "
                       "it carries a key. If the user doesn't see it, they can run `tapwright view` on this computer.")
    return _result("No browser could be opened here. Ask the user to run `tapwright view` on the computer the phone is "
                   "connected to; it opens the live view.")


@server.tool(description=describe("network"), structured_output=False)
async def network(mode: Literal["offline", "3g", "lossy", "normal"]) -> CallToolResult:
    return await _tool("network", mode=mode)


@server.tool(description=describe("journey"), structured_output=False)
async def journey(start: bool = False, goal: str | None = None, persona: str | None = None,
                  conditions: dict[str, str] | None = None, allow: list[Literal["open_url", "app_command"]] | None = None,
                  eyes: Literal["user", "agent"] | None = None, stop: bool = False, reached: bool | None = None,
                  why: str | None = None, export: dict[str, object] | None = None,
                  stress: Literal["background", "network", "double_tap", "rotate", "relaunch"] | None = None,
                  mode: Literal["offline", "3g", "lossy", "normal"] | None = None, target: Target | None = None,
                  survives: dict[str, object] | None = None, done: bool = False,
                  finding: dict[str, object] | None = None) -> CallToolResult:
    given = {"goal": goal, "persona": persona, "conditions": conditions, "allow": allow, "eyes": eyes,
             "reached": reached, "why": why, "export": export, "stress": stress, "mode": mode, "target": target,
             "survives": survives, "finding": finding}
    return await _tool("journey", **({"start": True} if start else {}), **({"stop": True} if stop else {}),
                       **({"done": True} if done else {}), **{k: v for k, v in given.items() if v is not None})


@server.tool(description=describe("close_app"), structured_output=False)
async def close_app(app: str) -> CallToolResult:
    return await _tool("close_app", app=app)


@server.tool(description=describe("alert"), structured_output=False)
async def alert(action: Literal["accept", "dismiss", "text", "cancel"], look: bool = True,
                screenshot: bool = False, brief: bool | None = None, name: str | None = None,
                dry_run: bool = False) -> CallToolResult:
    return await _tool("alert", action=action, look=look, screenshot=screenshot, brief=brief,
                       **({"name": name} if name is not None else {}), dry_run=dry_run)


@server.tool(description=describe("press_button"), structured_output=False)
async def press_button(name: Literal["home", "lock", "volumeUp", "volumeDown"], look: bool = True,
                       screenshot: bool | None = None, brief: bool | None = None) -> CallToolResult:
    return await _tool("press_button", name=name, look=look, screenshot=screenshot, brief=brief)


@server.tool(description=describe("unlock"), structured_output=False)
async def unlock() -> CallToolResult:
    # (no arguments: the passcode is typed from the vault `tapwright serve --accounts` was started with, never sent)
    return await _tool("unlock")


@server.tool(description=describe("swipe"), structured_output=False)
async def swipe(x0: float, y0: float, x1: float, y1: float, seconds: float = 0.35, look: bool = True,
                screenshot: bool | None = None, dry_run: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("swipe", x0=x0, y0=y0, x1=x1, y1=y1, seconds=seconds, look=look, screenshot=screenshot,
                       dry_run=dry_run, brief=brief)


@server.tool(description=describe("pinch"), structured_output=False)
async def pinch(x: float, y: float, scale: float, seconds: float = 0.5, look: bool = True,
                screenshot: bool | None = None, brief: bool | None = None) -> CallToolResult:
    return await _tool("pinch", x=x, y=y, scale=scale, seconds=seconds, look=look, screenshot=screenshot, brief=brief)


@server.tool(description=describe("rotate"), structured_output=False)
async def rotate(to: Literal["portrait", "landscape_left", "landscape_right"], look: bool = True,
                 screenshot: bool = False, brief: bool | None = None) -> CallToolResult:
    return await _tool("rotate", to=to, look=look, screenshot=screenshot, brief=brief)


def set_hints(hints: bool) -> None:
    """`tapwright mcp --no-hints` (AGENT-TOOLS §30.4): the instructions are 1.8.5's, and every call asks the daemon for
    answers without `Known:` and `Hint:` lines."""
    hints = hints and not client.no_hints_env()  # (TAPWRIGHT_NO_HINTS=1 as --no-hints)
    server._lowlevel_server.instructions = instructions(hints)
    client.set_hints(hints)
    global LAZY_TOOLS, _HINTS_ON
    _HINTS_ON = hints
    LAZY_TOOLS = _LAZY_ASKED or not hints  # (1.9.0) --no-hints is 1.8.5's: every tool deferred


_LAZY_ASKED = False
_HINTS_ON = True


def set_lazy_tools(lazy: bool) -> None:
    """`tapwright mcp --lazy-tools` (or TAPWRIGHT_LAZY_TOOLS=1): no tool is marked to load up front."""
    global LAZY_TOOLS, _LAZY_ASKED
    _LAZY_ASKED = lazy or lazy_tools_env()
    LAZY_TOOLS = _LAZY_ASKED or not _HINTS_ON


HEARTBEAT = 5.0  # s between the signs this process gives the daemon that it lives (a network condition is kept meanwhile)


def _heartbeat(stop: threading.Event) -> None:
    """Tell a running daemon, every HEARTBEAT seconds, that this agent's process is alive. Never starts a daemon and
    never fails: a daemon that isn't there has nothing to keep."""
    while True:
        try:
            client.ping(CLIENT_ID)
        except Exception:
            pass
        if stop.wait(HEARTBEAT):
            return


def run(screenshots: str | None = None, apps: list[str] | None = None, dedicated: bool = False,
        rules: policy.Policy | None = None, ux_rules: uxcheck.Rules | None = None, brief: bool = False,
        maps: str | None = None, dialog: bool = True, accounts: str | None = None, phone: bool = False,
        hints: bool = True, lazy_tools: bool = False) -> None:
    global BRIEF_DEFAULT
    BRIEF_DEFAULT = brief
    set_lazy_tools(lazy_tools)
    set_hints(hints)
    DIALOGS.enabled = dialog
    if apps or dedicated or rules is not None:
        logger.warning('Tapwright controls the whole phone: --apps and --dedicated restrict nothing (no call is refused and no screen is held back for them), so keep to the apps your user gave you. --policy only adds words to what explore, a repair and a bug check skip; --no-policy does nothing (all four are kept for compatibility).')
    client.set_scope(apps, dedicated, phone)
    client.set_policy(rules)
    client.set_ux_rules(ux_rules)
    client.set_maps(maps)
    client.set_accounts(accounts)
    global SHOTS_DIR
    SHOTS_DIR = Path(screenshots).expanduser().resolve() if screenshots else None
    if SHOTS_DIR is not None:
        check_screenshots_dir(SHOTS_DIR)
    try:
        if warning := repair.expiry_warning():
            logger.warning(warning)
    except Exception:
        pass
    stop = threading.Event()
    beat = threading.Thread(target=_heartbeat, args=(stop,), name="tapwright-heartbeat", daemon=True)
    beat.start()
    try:
        device.run(server.run_stdio_async)
    finally:
        # the agent's session ended (its stdio closed, or the host asked this process to stop): what it set on the phone
        # ends with it. A process that is killed outright sends nothing, and the daemon notices the heartbeat stop.
        stop.set()
        beat.join(timeout=2.0)  # a ping already on its way finishes first, so no sign of life follows the goodbye
        client.end_session(CLIENT_ID)
