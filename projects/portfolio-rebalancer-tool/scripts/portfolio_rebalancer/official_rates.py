"""The official exchange rates a plan uses, as core.fx_quote reads them: CAD per unit.

A rate between two currencies divides one fixing by another, so all of them come from one
answer of market_data/fx.py: a currency that is not loaded yet is asked for together with those
that are, and the answer replaces them. Two banks, or two days, are in use only when no bank had
every currency on one day; each label names its bank and day and the note says it. Same rules as
the web app's official-rates.js.
"""
from __future__ import annotations

import threading
from typing import Iterable

from market_data.errors import DataError
from market_data.service import MarketData


class OfficialRates:
    def __init__(self, market: MarketData) -> None:
        self.market = market
        self._loaded: dict[str, dict] = {"CAD": {"cadPer": 1.0, "label": ""}}  # replaced as a whole: the window reads it while a worker loads
        self._note = ""
        self._lock = threading.Lock()  # one request at a time
        self._answers = 0
        self._asked: set[str] = set()  # the currencies of the last request

    @property
    def rates(self) -> dict[str, dict]:
        """The rates that can be used. A window can stay open for days: a rate goes once its fixing is
        more than a week old, as one that a bank or a saved copy gives does."""
        return {c: r for c, r in self._loaded.items() if c == "CAD" or self.market.fx_in_date(r["date"])}

    @property
    def note(self) -> str:
        old = sorted(self._loaded.keys() - self.rates.keys())
        return " ".join(filter(None, (self._note, f"The rates of {', '.join(old)} loaded before are more than a week old and are not used any more; reload the official rates." if old else "")))

    def ensure(self, codes: Iterable[str | None], force: bool = False) -> bool:
        """Loads what is missing of `codes`: True when every one has a rate. With `force`, asks for
        every rate again: True when an answer arrived. Runs on worker threads."""
        wanted = {c for c in codes if c and c != "CAD"}
        before = self._answers
        with self._lock:
            if not force:
                # Nothing missing, or the request this one waited for has just asked for the same.
                if wanted <= self.rates.keys() or (self._answers != before and wanted <= self._asked):
                    return wanted <= self.rates.keys()
            everything = sorted((wanted | self._loaded.keys()) - {"CAD"})
            if not everything:
                return True
            arrived = self._load(everything)
            self._answers, self._asked = self._answers + 1, set(everything)
            return arrived if force else wanted <= self.rates.keys()

    def _load(self, codes: list[str]) -> bool:
        try:
            answer = self.market.latest_fx(codes)
        except DataError as error:
            kept = " The rates loaded before stay in use." if len(self.rates) > 1 else ""
            self._note = f"Official exchange rates are unavailable right now ({error.message}).{kept}"
            return False
        new = {c: {"cadPer": p["cadPer"], "label": f"{p['provider']}, {p['date']}", "provider": p["provider"], "date": p["date"]} for c, p in answer["cadPer"].items() if c != "CAD"}
        self._loaded = {**self._loaded, **new}
        in_use = self.rates
        banks, days = ({r[of] for c, r in in_use.items() if c != "CAD"} for of in ("provider", "date"))
        missing = [c for c in answer["missing"] if c not in in_use]
        self._note = " ".join(filter(None, (
            answer["attribution"],
            "Rates of both banks are in use, because neither gave every currency; each rate shows its own." if len(banks) > 1 else
            "The rates are of different days, because no recent day has them all; each rate shows its own." if len(days) > 1 else "",
            f"No official rate for {', '.join(missing)} ({'; '.join(answer['missing'][c] for c in missing)}); enter your own to value those holdings." if missing else "")))
        return True
