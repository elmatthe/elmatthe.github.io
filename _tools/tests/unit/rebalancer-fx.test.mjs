// Exchange rates in the Rebalancer. A rate the user types belongs to one pair of currencies
// and to plans in that reporting currency; official rates are never rewritten (RB-02), and a
// holding in the reporting currency needs no rate (RB-07). Expected values worked out by hand.
import test from "node:test";
import assert from "node:assert/strict";
import * as E from "../../../assets/js/portfolio-rebalancer/engine.js";

const BOC = "Bank of Canada, 2026-11-23";
const official = () => ({ CAD: { cadPer: 1, label: "" }, USD: { cadPer: 1.4, label: BOC }, EUR: { cadPer: 1.62, label: BOC } });
const typed = (code, reporting, rate) => ({ [E.fxPair(code, reporting)]: { rate } });
const near = (a, b, what) => assert.ok(Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b)), `${what}: ${a} is not ${b}`);

// 100 units each of a USD, a EUR and a CAD holding at 100; targets 35/40/25; 1,000 of new money.
function plan(rates, typedRates, reporting) {
  const rows = [["USX", "USD", 35], ["EUX", "EUR", 40], ["CAX", "CAD", 25]].map(([ticker, currencyKey, targetWeight], rowIndex) => ({ rowIndex, ticker, currencyKey, targetWeight, shares: 100, price: 100, accountType: "" }));
  const fx = Object.fromEntries([...new Set(["USD", "EUR", "CAD", reporting])].map(c => [c, E.fxQuote(rates, typedRates, c, reporting).rate]));
  return E.calculateRebalancePlan(E.attachFxValues(rows, fx, reporting), "new_money", 1000);
}

test("a rate typed for CAD while reporting in USD changes nothing once the reporting currency is CAD again (RB-02)", () => {
  const own = typed("CAD", "USD", 0.7);
  assert.deepEqual(E.fxQuote(official(), own, "CAD", "USD"), { rate: 0.7, kind: "manual", label: "Entered by you" });
  assert.deepEqual(E.fxQuote(official(), own, "USD", "CAD"), { rate: 1.4, kind: "official", label: BOC });
  assert.deepEqual(E.fxQuote(official(), own, "EUR", "CAD"), { rate: 1.62, kind: "official", label: BOC });
  // 14,000 + 16,200 + 10,000 = 40,200; targets of 41,200 are 14,420 / 16,480 / 10,300.
  const p = plan(official(), own, "CAD");
  near(p.summary.totalCurrent, 40200, "total");
  p.results.forEach((r, i) => { near(r.currentValue, [14000, 16200, 10000][i], `${r.ticker} value`); near(r.tradeValue, [420, 280, 300][i], `${r.ticker} buy`); });
  assert.deepEqual(plan(official(), own, "CAD"), plan(official(), {}, "CAD"), "the same plan as without the typed rate");
});

test("a typed rate is used for its own pair only: other currencies keep the official rate", () => {
  const own = typed("CAD", "USD", 0.7);
  const eur = E.fxQuote(official(), own, "EUR", "USD");
  assert.equal(eur.kind, "official");
  near(eur.rate, 1.62 / 1.4, "EUR in USD");
  // 100 x 100 x 0.70 = 7,000 for CAX; 10,000 for USX; 10,000 x 1.62 / 1.40 for EUX.
  near(plan(official(), own, "USD").summary.totalCurrent, 7000 + 10000 + 16200 / 1.4, "total in USD");
  assert.equal(E.fxQuote(official(), typed("USD", "CAD", 1.5), "CAD", "USD").kind, "official", "typed the other way round: another pair");
});

test("the reporting currency needs no rate, and a typed rate works without any official one (RB-07)", () => {
  const none = { CAD: { cadPer: 1, label: "" } };
  assert.deepEqual(E.fxQuote(none, {}, "USD", "USD"), { rate: 1, kind: "same", label: "reporting currency" });
  assert.equal(E.fxQuote(none, {}, "CAD", "USD"), null, "no rate from anywhere: unavailable, never 1");
  assert.equal(E.fxQuote(none, {}, "EUR", "USD"), null);
  assert.deepEqual(E.fxQuote(none, typed("CAD", "USD", 0.71), "CAD", "USD"), { rate: 0.71, kind: "manual", label: "Entered by you" });
  assert.deepEqual(E.fxQuote(none, typed("USD", "USD", 2), "USD", "USD").rate, 1, "a currency is always 1 of itself");
  assert.equal(E.fxQuote(none, {}, "", "USD"), null);
  assert.equal(E.fxQuote(none, {}, null, "USD"), null);
});

test("an official rate names the source of every side it is built from", () => {
  const ECB = "European Central Bank, 2026-11-20";
  const mixed = { ...official(), DKK: { cadPer: 0.2171, label: ECB } };
  assert.equal(E.fxQuote(mixed, {}, "DKK", "CAD").label, ECB);
  assert.equal(E.fxQuote(mixed, {}, "CAD", "DKK").label, ECB, "CAD is the base: the other side is the source");
  assert.equal(E.fxQuote(mixed, {}, "CAD", "USD").label, BOC);
  assert.equal(E.fxQuote(mixed, {}, "EUR", "USD").label, BOC, "one source for both sides is named once");
  assert.equal(E.fxQuote(mixed, {}, "DKK", "USD").label, `DKK: ${ECB}; USD: ${BOC}`);
});

test("rates that are not a positive number are never used", () => {
  for (const bad of [0, -1, NaN, Infinity, null, undefined, "x"]) {
    assert.equal(E.fxQuote({ CAD: { cadPer: 1 }, USD: { cadPer: bad } }, {}, "USD", "CAD"), null, `official ${bad}`);
    assert.equal(E.fxQuote(official(), { [E.fxPair("USD", "CAD")]: { rate: bad } }, "USD", "CAD").kind, "official", `typed ${bad}`);
  }
});
