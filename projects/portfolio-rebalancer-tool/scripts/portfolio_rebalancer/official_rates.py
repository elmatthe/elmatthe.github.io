"""The official exchange rates a plan uses, as core.fx_quote reads them: CAD per unit.

A rate between two currencies divides one fixing by another, so all of them come from one
answer of market_data/fx.py: a currency that is not loaded yet is asked for together with those
that are, and the answer replaces them. Two banks are in use only when neither had every
currency; each label names its bank and the note says it. Same rules as the web app's
official-rates.js.
"""
from __future__ import annotations

import threading
from typing import Callable, Iterable

from market_data.errors import DataError


class OfficialRates:
    def __init__(self, latest: Callable[[list[str]], dict]) -> None:
        self.latest = latest  # MarketData.latest_fx
        self.rates: dict[str, dict] = {"CAD": {"cadPer": 1.0, "label": ""}}  # replaced as a whole: the window reads it while a worker loads
        self.note = ""
        self._lock = threading.Lock()  # one request at a time
        self._answers = 0
        self._asked: set[str] = set()  # the currencies of the last request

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
            everything = sorted((wanted | self.rates.keys()) - {"CAD"})
            if not everything:
                return True
            arrived = self._load(everything)
            self._answers, self._asked = self._answers + 1, set(everything)
            return arrived if force else wanted <= self.rates.keys()

    def _load(self, codes: list[str]) -> bool:
        try:
            answer = self.latest(codes)
        except DataError as error:
            kept = " The rates loaded before stay in use." if len(self.rates) > 1 else ""
            self.note = f"Official exchange rates are unavailable right now ({error.message}).{kept}"
            return False
        new = {c: {"cadPer": p["cadPer"], "label": f"{p['provider']}, {p['date']}", "provider": p["provider"]} for c, p in answer["cadPer"].items() if c != "CAD"}
        self.rates = {**self.rates, **new}
        banks = {r["provider"] for r in self.rates.values() if r.get("provider")}
        missing = [c for c in answer["missing"] if c not in self.rates]
        self.note = " ".join(filter(None, (
            answer["attribution"],
            "Rates of both banks are in use, because neither gave every currency; each rate shows its own." if len(banks) > 1 else "",
            f"No official rate for {', '.join(missing)} ({'; '.join(answer['missing'][c] for c in missing)}); enter your own to value those holdings." if missing else "")))
        return True
