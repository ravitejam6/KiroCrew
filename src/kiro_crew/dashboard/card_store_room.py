"""Room kept in the change card store for a card whose finished form is not saved yet.

A Bot's own goal change (:mod:`kiro_crew.dashboard.handlers.member_self_apply`) is written
before its finished card is, and that card holds its Undo. The store file has a size limit,
so the room the finished card needs is kept from before the goal changes until the card is
saved or refused.

* **A new proposal** that would take that room is refused before it changes anything
  (:meth:`StoreRoom.fits`).
* **What the owner does** to a card already there (Undo, Decline, Apply) is never refused
  here. ``OWNER_ROOM`` is kept free beside the finished card for it, every save is measured,
  and when the kept room is gone the goal change does not start (:attr:`StoreRoom.intact`).

Memory only, so a gateway that stops keeps nothing. With no room kept, no call here reads,
measures or refuses anything.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

#: Left free when room is kept, for what the owner does to other cards meanwhile: the
#: largest card (64 KiB) grows by at most three times its size when it is applied.
OWNER_ROOM = 256 * 1024
#: What the store file adds around one record: its MAC field and the separator.
_RECORD_EXTRA = 96


class StoreRoom:
    """The kept room of one :class:`~kiro_crew.dashboard.change_cards.CardStore`.

    Changed on the event loop only. :attr:`intact` is one flag, so the goal write's worker
    thread may read it.
    """

    def __init__(self) -> None:
        self._kept: dict[str, int] = {}
        self._cap = 0
        self._size = 0
        #: ``(change number, bytes)`` of each proposal the last measured size leaves out.
        self._added: list[tuple[int, int]] = []
        #: Whether all kept room is still there and the last save worked.
        self.intact = True

    def _taken(self) -> int:
        return self._size + sum(self._kept.values()) + sum(n for _seq, n in self._added)

    def keep(self, card_id: str, *, size: int, need: int, cap: int) -> bool:
        """Keep *need* bytes for *card_id* in a store of *size* bytes, or answer ``False``.

        *size* is every card in memory, serialized with no await before this call.
        """
        if size + sum(self._kept.values()) + need + OWNER_ROOM > cap:
            return False
        self._kept[card_id] = need
        self._cap, self._size, self._added = cap, size, []
        self.intact = True
        return True

    def release(self, card_id: str) -> None:
        """Give *card_id*'s room back. Nothing to do when it holds none."""
        self._kept.pop(card_id, None)

    def fits(self, rec: dict[str, Any], seq: int) -> bool:
        """Whether the new card *rec*, change number *seq*, leaves the kept room free."""
        if not self._kept:
            return True
        cost = len(json.dumps(rec, ensure_ascii=False).encode("utf-8")) + _RECORD_EXTRA
        if self._taken() + cost + OWNER_ROOM > self._cap:
            return False
        self._added.append((seq, cost))
        return True

    async def write(
        self, write: Callable[[Path, str], None], path: Path, payload: str, seq: int
    ) -> None:
        """Run the store's *write* on a worker thread and measure what it saved."""
        try:
            await asyncio.to_thread(write, path, payload)
            if self._kept:
                self._size = (await asyncio.to_thread(path.stat)).st_size
        except BaseException:
            # The finished card may not be saved either.
            self.intact = False
            raise
        self._added = [(at, n) for at, n in self._added if at > seq]
        self.intact = self._taken() <= self._cap
