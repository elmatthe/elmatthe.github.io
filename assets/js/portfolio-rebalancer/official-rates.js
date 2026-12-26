// The official exchange rates a plan uses, as engine.fxQuote reads them: CAD per unit.
//
// A rate between two currencies divides one fixing by another, so all of them come from one
// answer of ../market-data/fx.js: a currency that is not loaded yet is asked for together with
// those that are, and the answer replaces them. Two banks, or two days, are in use only when no
// bank had every currency on one day; each label names its bank and day and the note says it.

export function createOfficialRates(fx) {
  const loaded = { CAD: { cadPer: 1, label: "" } };
  let note = "";
  let running = null; // { codes, done }: one request at a time
  // The rates that can be used. A page can stay open for days: a rate goes once its fixing is more
  // than a week old, as one that a bank or a saved copy gives does.
  const usable = () => Object.fromEntries(Object.entries(loaded).filter(([code, rate]) => code === "CAD" || fx.inDate(rate.date)));

  // True when an answer arrived, also one without some of the currencies.
  async function load(codes, useCache) {
    let answer;
    try { answer = await fx.latest(codes, { useCache }); }
    catch (error) {
      const kept = Object.keys(usable()).length > 1 ? " The rates loaded before stay in use." : "";
      note = `Official exchange rates are unavailable right now (${error.message}).${kept} Holdings in other currencies cannot be valued until rates load or you enter them.`;
      return false;
    }
    for (const code of codes) {
      const point = answer.cadPer[code];
      if (point) loaded[code] = { cadPer: point.cadPer, label: `${point.provider || answer.provider}, ${point.date}${answer.stale ? " (saved copy; refresh failed)" : ""}`, provider: point.provider || answer.provider, date: point.date };
    }
    const rates = usable();
    const [banks, days] = ["provider", "date"].map(of => new Set(Object.values(rates).map(r => r[of]).filter(Boolean)));
    const missing = Object.keys(answer.missing || {}).filter(code => !rates[code]);
    note = [
      answer.attribution,
      banks.size > 1 ? "Rates of both banks are in use, because neither gave every currency; each rate shows its own."
        : days.size > 1 ? "The rates are of different days, because no recent day has them all; each rate shows its own." : "",
      missing.length ? `No official rate for ${missing.join(", ")} (${missing.map(code => answer.missing[code]).join("; ")}); enter your own to value those holdings.` : "",
    ].filter(Boolean).join(" ");
    return true;
  }

  return {
    get rates() { return usable(); },
    note() {
      const rates = usable();
      const old = Object.keys(loaded).filter(code => !rates[code]).sort();
      return [note, old.length ? `The rates of ${old.join(", ")} loaded before are more than a week old and are not used any more; reload the official rates.` : ""].filter(Boolean).join(" ");
    },
    // Loads what is missing of `codes`: true when every one has a rate. With `force`, asks for every
    // rate again: true when an answer arrived.
    async ensure(codes, { force = false } = {}) {
      const wanted = [...new Set(codes)].filter(code => code && code !== "CAD");
      const lacking = () => { const rates = usable(); return wanted.some(code => !rates[code]); };
      for (;;) {
        if (!force && !lacking()) return true;
        if (!running) break;
        const answersThis = !force && wanted.every(code => running.codes.includes(code));
        await running.done;
        if (answersThis) return !lacking();
      }
      const all = [...new Set([...Object.keys(loaded), ...wanted])].filter(code => code !== "CAD").sort();
      if (!all.length) return true;
      running = { codes: all, done: load(all, !force) };
      try { const arrived = await running.done; return force ? arrived : !lacking(); } finally { running = null; }
    },
  };
}
