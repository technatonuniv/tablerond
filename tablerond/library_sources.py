"""What a source adapter reports to the library (docs/CHAT_EXCHANGE.md §3, §4).

Adapters only read authorized inputs. They never write to a vendor store, open a live session or decide
placement: they describe what exists, with evidence, and the sync service decides what enters the catalogue.
A capability is either available or unavailable with a reason; unknown means unavailable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import threading
from typing import Iterator, Protocol

CAPABILITIES = ("list", "read_text", "hierarchy", "attachments", "refresh", "open_existing", "fork",
                "continue_new")


class Cancelled(Exception):
    """The owner cancelled; committed units stay, the rest is left for the next run."""


def check(cancel: threading.Event | None) -> None:
    """The checkpoint every reader passes per item: stop when asked, and count the item for progress when the
    event can (a library job's `JobStop`)."""
    if cancel is not None:
        if cancel.is_set():
            raise Cancelled()
        tick = getattr(cancel, "tick", None)
        if tick is not None:
            tick()


def capabilities(**available) -> dict:
    """Map each capability to {"available": bool, "reason": str}. Pass True or a reason string per name."""
    unknown = set(available) - set(CAPABILITIES)
    if unknown:
        raise ValueError(f"unknown capabilities {sorted(unknown)}")
    out = {}
    for name in CAPABILITIES:
        value = available.get(name, "not supported by this connector")
        out[name] = {"available": True, "reason": ""} if value is True else {"available": False, "reason": str(value)}
    return out


def fingerprint(*parts) -> str:
    digest = hashlib.sha256()
    for part in parts:
        data = part if isinstance(part, bytes) else str(part).encode("utf-8", "surrogatepass")
        digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


@dataclass(frozen=True)
class SourceRoot:
    display_path: str
    canonical: str | None = None
    volume: str | None = None
    file_id: str | None = None


@dataclass(frozen=True)
class SourceProject:
    native_id: str
    name: str
    roots: tuple[SourceRoot, ...] = ()


@dataclass(frozen=True)
class SourceAttachment:
    name: str
    status: str                      # embedded, local, missing, remote, excluded
    media: str | None = None
    size: int | None = None
    digest: str | None = None
    source: str | None = None        # where the bytes are, relative to an authorized location


@dataclass(frozen=True)
class SourceMessage:
    native_id: str
    seq: int
    text: str
    author: str | None = None
    role: str | None = None          # user, assistant, system, tool; None when unknown
    kind: str = "message"
    t: float | None = None
    t_precision: str | None = None
    state: str = "final"
    parent: str | None = None
    superseded: bool = False
    attachments: tuple[SourceAttachment, ...] = ()
    usage: dict | None = None


@dataclass(frozen=True)
class SourceChat:
    native_id: str
    project: str | None              # native project ID, None for unassigned activity
    title: str
    kind: str = "conversation"       # conversation, agent, fork
    scope: str = ""                  # parent scope when the native ID is only unique inside it
    created: float | None = None
    last_activity: float | None = None
    availability: str = "readable"   # readable, partial, metadata, unavailable
    archived: bool = False
    pinned: bool = False
    section: tuple[str, ...] = ()    # original folders or sections below the project, outermost first
    position: int = 0
    revision: str = ""               # changes whenever the readable content changes
    location: str = ""               # adapter-private locator, never an identity
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SourceRelation:
    kind: str                        # fork_of, agent_of, continued_from, derived_from, related_to
    chat: str                        # native ID of the child
    target: str                      # native ID of the parent or related chat
    chat_scope: str = ""
    target_scope: str = ""
    anchor: str | None = None        # native message ID of the branch point, when recorded
    evidence: dict = field(default_factory=dict)


@dataclass
class Discovery:
    projects: list[SourceProject] = field(default_factory=list)
    chats: list[SourceChat] = field(default_factory=list)
    relations: list[SourceRelation] = field(default_factory=list)
    problems: list[dict] = field(default_factory=list)  # {"location", "reason"}: unreadable or unsupported
    complete: bool = True            # False: deletions must not be inferred from what is absent


class Adapter(Protocol):
    connector: str
    profile_ns: str                  # persistent profile namespace; part of every source key

    def probe(self) -> dict:
        """{"version": str | None, "formats": [...], "capabilities": capabilities(...)}"""

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        ...

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        """Stream the visible history of one chat in source order."""

    # Optional: `open_attachment(chat, source) -> Path` resolves an attachment's `source` to a regular file
    # inside an authorized location, or raises LookupError. Without it, files stay descriptors.
