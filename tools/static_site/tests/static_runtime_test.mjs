import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const site = process.env.STATIC_SITE;
if (!site) throw new Error("STATIC_SITE is required");

globalThis.location = {
  href: "http://localhost/BeadMatch/games/mathfacts/",
  search: "",
};

class MemoryStorage {
  constructor() { this.data = new Map(); }
  getItem(key) { return this.data.has(key) ? this.data.get(key) : null; }
  setItem(key, value) { this.data.set(key, String(value)); }
  removeItem(key) { this.data.delete(key); }
}

globalThis.localStorage = new MemoryStorage();
globalThis.window = {
  BEADMATCH_STATIC: {
    basePath: "/BeadMatch",
    dataRoot: "/BeadMatch/data",
  },
};
globalThis.window.fetch = async (input, init) => {
  const resolved = typeof input === "string"
    ? new URL(input, globalThis.location.href).href
    : input;
  const request = resolved instanceof Request ? resolved : new Request(resolved, init);
  const pathname = decodeURIComponent(new URL(request.url).pathname);
  if (process.env.DEBUG_STATIC_RUNTIME) console.error("static fetch:", pathname);
  if (!pathname.startsWith("/BeadMatch/data/")) {
    return new Response("not found", { status: 404 });
  }
  const file = path.join(site, pathname.slice("/BeadMatch/".length));
  return new Response(fs.readFileSync(file), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
};

const runtime = fs.readFileSync(
  path.join(site, "static", "static-api.js"),
  "utf8",
);
vm.runInThisContext(runtime, { filename: "static-api.js" });

async function json(url, init) {
  const response = await window.fetch(url, init);
  if (!response.ok) {
    throw new Error("HTTP " + response.status + ": " + await response.text());
  }
  return response.json();
}

const levels = await json("http://localhost/BeadMatch/api/games/mathfacts/levels");
assert.equal(levels.total, 26);

const next = await json(
  "http://localhost/BeadMatch/api/games/mathfacts/next?level=1&after=1-9",
);
assert.equal(next.id, "2-8");

const starred = await json("http://localhost/BeadMatch/api/star", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    game: "mathfacts",
    puzzle_id: "2-8",
    level: 1,
    starred: true,
  }),
});
assert.equal(starred.starred, true);

const stars = await json("http://localhost/BeadMatch/api/stars?game=mathfacts");
assert.equal(stars.count, 1);

const history = await json("http://localhost/BeadMatch/api/history");
assert.equal(history.events[0].puzzle_id, "2-8");

const settings = await json("http://localhost/BeadMatch/api/difficulty-settings");
assert.equal(settings.count, 1);

console.log("static runtime ok");
