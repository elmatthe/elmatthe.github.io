// The only third-party code on the pages is Chart.js, and it is this site's own copy: no page
// contacts a CDN. The pages and documents say so too (SEC-03: the Stock page told visitors, in the
// list of who can read a saved key, that the library came from jsDelivr after it had moved here).
import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../../..", import.meta.url));
const files = (folder, ending) => fs.readdirSync(path.join(ROOT, folder)).filter(name => name.endsWith(ending)).map(name => `${folder}/${name}`);
const read = name => fs.readFileSync(path.join(ROOT, name), "utf8");

test("every library a page loads is a copy on this site that matches its integrity hash", () => {
  const entries = files("projects", ".html").flatMap(page => [...read(page).matchAll(/^\s+- src: (\S+)\s+integrity: (sha384-\S+)/gm)].map(m => [page, m[1], m[2]]));
  assert.deepEqual(entries.map(([page]) => page).sort(), ["projects/monte-carlo-simulator.html", "projects/stock-data-dashboard-tool.html"]);
  for (const [page, src, integrity] of entries) {
    assert.match(src, /^\/assets\/vendor\//, `${page} loads ${src}`);
    // As committed and served: a Windows checkout can write the text with CRLF line ends.
    const committed = read(src).replaceAll("\r\n", "\n");
    assert.equal(`sha384-${crypto.createHash("sha384").update(committed).digest("base64")}`, integrity, src);
  }
  for (const page of [...files("projects", ".html"), ...files("_layouts", ".html"), ...files("_includes", ".html")]) {
    assert.doesNotMatch(read(page), /<script[^>]+src="https?:/i, `${page} has a script from another site`);
  }
});

test("no page or document says that a library comes from another site", () => {
  // The release notes tell what was true then.
  const texts = [...files("projects", ".html"), ...files("_layouts", ".html"), ...files("_includes", ".html"), ...files("_tools", ".md").filter(name => !name.endsWith("RELEASE_NOTES.md")),
    ...["Stock-Data-Dashboard-Tool", "monte-carlo-retirement-simulator", "portfolio-rebalancer-tool", "CPI-Webscraper"].flatMap(tool => [`projects/${tool}/README.md`, `projects/${tool}/md-instructions/Briefing.md`]).filter(name => fs.existsSync(path.join(ROOT, name)))];
  assert.ok(texts.length > 15, `${texts.length} texts`);
  const wrong = texts.flatMap(name => read(name).split(/\r?\n/).map((line, i) => [`${name}:${i + 1}`, line]).filter(([, line]) => /jsdelivr|unpkg|cdnjs|(from|by) a CDN|only outside script/i.test(line)).map(([place, line]) => `${place}: ${line.trim().slice(0, 120)}`));
  assert.deepEqual(wrong, []);
  assert.match(read("projects/stock-data-dashboard-tool.html"), /loads no script from another site: its chart library is a copy kept on this website/);
});
