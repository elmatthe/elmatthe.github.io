// Official exchange rates for the browser tools: Bank of Canada first, European
// Central Bank as the fallback. Both are keyless, CORS-enabled public sources.
//
// Rates are held as "CAD per one unit" fixings (CAD itself = 1) and every pair is
// derived from them: rate(from -> to) = cadPer[from] / cadPer[to]. Results carry
// the provider, the fixing date and how the pair was derived. Latest rates are
// cached for an hour (they change once per business day) and kept for a week as a
// labelled stale-if-error fallback; history is cached for 12 hours.
//
// One bank gives all the rates of an answer, of one day, because a rate between two currencies
// divides one fixing by another: the last day on which it has them all. Two banks, or two days,
// are used only when neither bank has such a day; each rate names its own.

import { DataError } from "./http.js";
import { createCache } from "./cache.js";
import { BOC_PROVIDER, BOC_ATTRIBUTION, bocSupports, fetchRecentCadRates, fetchCadHistory, crossFromCad, crossHistory } from "./providers/boc.js";
import { ECB_PROVIDER, ECB_ATTRIBUTION, ecbSupports, fetchEcbRecentCadRates, fetchEcbCadHistory } from "./providers/ecb.js";

const HOUR = 3600000;
// A latest fixing older than this is not used, as in fx-align.js. The banks' longest closures
// (Easter, Christmas) last five days.
const LATEST_MAX_AGE_DAYS = 7;
// The name of a saved latest answer carries the version of the rule that chose its rates; raise it when
// `latestRates` chooses differently. A page can be updated while an answer is saved, and one chosen by
// another rule looks like any other: up to "latest:" every currency had its own last day, so two of
// them could be of different days without anybody having looked for a common one. Histories have no
// such version: their rule has not changed. Superseded answers are removed in ./index.js.
const LATEST = "latest.v2:";
const SOURCES = [
  { name: BOC_PROVIDER, attribution: BOC_ATTRIBUTION, supports: bocSupports, recent: fetchRecentCadRates, history: fetchCadHistory },
  { name: ECB_PROVIDER, attribution: ECB_ATTRIBUTION, supports: ecbSupports, recent: fetchEcbRecentCadRates, history: fetchEcbCadHistory },
];

export const fxSupported = code => SOURCES.some(s => s.supports(code));

export function createFxService({ fetchImpl = (...a) => globalThis.fetch(...a), storage = null, now = () => Date.now(), sources = SOURCES } = {}) {
  const cache = createCache({ storage, prefix: "md.fx.v1:", maxEntries: 30, now });

  async function firstWorking(codes, call) {
    const failures = [];
    for (const source of sources) {
      if (!codes.every(source.supports)) { failures.push(`${source.name}: does not publish ${codes.filter(c => !source.supports(c)).join(", ")}`); continue; }
      try {
        return { data: await call(source), source, failures };
      } catch (error) {
        if (error?.kind === "aborted") throw error;
        failures.push(`${source.name}: ${error.message}`);
      }
    }
    throw new DataError(`Official exchange rates could not be retrieved (${failures.join("; ")}).`, { kind: "unavailable" });
  }

  // Why a bank's fixing of this day is not used as the latest one, or null.
  function latestProblem(day) {
    if (!day) return "has no recent rate";
    const today = new Date(now()).toISOString().slice(0, 10);
    if (day > today) return `gives a rate dated ${day}, after today`;
    if (Date.parse(today) - Date.parse(day) > LATEST_MAX_AGE_DAYS * 24 * HOUR) return `has no rate since ${day}`;
    return null;
  }

  // The latest usable rate of every currency: { cadPer, provider, attribution, mixed, missing,
  // failures }. `missing` says for each currency without a rate why there is none.
  async function latestRates(wanted, signal) {
    const failures = [];
    const missing = Object.fromEntries(wanted.map(code => [code, []]));
    const answers = new Map(); // source -> its usable rates, of one day if it has one with all of them
    async function ask(source, codes) {
      let data = null;
      let failed = null;
      try { data = await source.recent(codes, { fetchImpl, signal }); }
      catch (error) {
        if (error?.kind === "aborted") throw error;
        failed = error.message;
        failures.push(`${source.name}: ${failed}`);
      }
      const usable = {};
      for (const code of codes) {
        const problem = failed ?? latestProblem(data[code].at(-1)?.date);
        if (!problem) { usable[code] = data[code]; continue; }
        missing[code].push(`${source.name}: ${problem}`);
        if (!failed) failures.push(`${source.name}: ${problem} for ${code}`);
      }
      const lists = Object.values(usable);
      const day = (lists[0] || []).map(p => p.date).filter(d => !latestProblem(d) && lists.every(list => list.some(p => p.date === d))).at(-1);
      if (lists.length && !day) failures.push(`${source.name}: has no recent day with all of these rates`);
      answers.set(source, Object.fromEntries(Object.entries(usable).map(([code, list]) => [code, { ...(day ? list.find(p => p.date === day) : list.at(-1)), provider: source.name }])));
      return Boolean(day) && codes.every(code => usable[code]);
    }
    const published = wanted.filter(code => sources.some(s => s.supports(code)));
    const all = sources.filter(s => published.length && published.every(s.supports));
    let complete = null;
    for (const source of all) if (!complete && await ask(source, published)) complete = source;
    for (const source of sources) {
      const lacks = wanted.filter(code => !source.supports(code));
      if (lacks.length) failures.push(`${source.name}: does not publish ${lacks.join(", ")}`);
      for (const code of lacks) missing[code].push(`${source.name}: does not publish ${code}`);
      const some = published.filter(source.supports);
      if (!complete && some.length && !answers.has(source)) await ask(source, some);
    }
    const from = complete ? [complete] : sources.filter(s => answers.has(s));
    const cadPer = { CAD: { date: null, cadPer: 1 } };
    for (const code of wanted) {
      const source = from.find(s => answers.get(s)[code]);
      if (source) { cadPer[code] = answers.get(source)[code]; delete missing[code]; }
      else missing[code] = missing[code].join("; ");
    }
    const used = sources.filter(s => Object.values(cadPer).some(p => p.provider === s.name));
    if (wanted.length && !used.length) throw new DataError(`Official exchange rates could not be retrieved (${failures.join("; ")}).`, { kind: "unavailable" });
    return { cadPer, provider: used.map(s => s.name).join(" and ") || null, attribution: used.map(s => s.attribution).join(" ") || null, mixed: used.length > 1, missing, failures };
  }

  return {
    // Whether a latest rate of this fixing day, loaded some time ago, may still be used.
    inDate: day => latestProblem(day) === null,
    // { cadPer: { CODE: { date, cadPer, provider } }, provider, attribution, mixed, missing, failures,
    //   retrievedAt, cached, stale, ageMs }
    async latest(codes, { signal, useCache = true } = {}) {
      const wanted = [...new Set(codes.filter(Boolean).map(c => String(c).toUpperCase()))].filter(c => c !== "CAD").sort();
      const key = `${LATEST}${wanted.join(",")}`;
      const saved = cache.get(key, { freshMs: HOUR, staleMs: 7 * 24 * HOUR });
      const hit = saved && Object.values(saved.value.cadPer).every(p => !p.date || !latestProblem(p.date)) ? saved : null;
      if (useCache && hit?.fresh) return { ...hit.value, cached: true, stale: false, ageMs: hit.ageMs };
      try {
        const value = { ...await latestRates(wanted, signal), retrievedAt: new Date(now()).toISOString() };
        // Not saved while a bank that publishes a missing currency did not give it: it may the next time.
        if (Object.keys(value.missing).every(code => !sources.some(s => s.supports(code)))) cache.set(key, value);
        return { ...value, cached: false, stale: false, ageMs: 0 };
      } catch (error) {
        if (error?.kind !== "aborted" && hit) return { ...hit.value, cached: true, stale: true, ageMs: hit.ageMs, failures: [error.message] };
        throw error;
      }
    },
    // Daily series per currency between start and end (YYYY-MM-DD).
    async history(codes, start, end, { signal } = {}) {
      const wanted = [...new Set(codes.map(c => String(c).toUpperCase()))].filter(c => c !== "CAD").sort();
      if (!wanted.length) return { series: {}, provider: null, attribution: null };
      const key = `history:${wanted.join(",")}:${start}:${end}`;
      const hit = cache.get(key, { freshMs: 12 * HOUR, staleMs: 7 * 24 * HOUR });
      if (hit?.fresh) return { ...hit.value, cached: true, stale: false };
      try {
        const { data, source } = await firstWorking(wanted, s => s.history(wanted, start, end, { fetchImpl, signal }));
        const value = { series: data, provider: source.name, attribution: source.attribution, retrievedAt: new Date(now()).toISOString() };
        cache.set(key, value);
        return { ...value, cached: false, stale: false };
      } catch (error) {
        if (error?.kind !== "aborted" && hit) return { ...hit.value, cached: true, stale: true };
        throw error;
      }
    },
    rate: (from, to, cadPer) => crossFromCad(from, to, cadPer),
    crossHistory: (from, to, series) => crossHistory(from, to, series),
    clear: () => cache.clear(),
  };
}
