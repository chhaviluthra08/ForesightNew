import assert from "node:assert/strict";
import test from "node:test";

import { safeNextPath } from "./redirect.ts";

test("uses the workspace when no next path is provided", () => {
  assert.equal(safeNextPath(null), "/workspace");
  assert.equal(safeNextPath(undefined), "/workspace");
  assert.equal(safeNextPath(""), "/workspace");
});

test("keeps internal paths", () => {
  assert.equal(safeNextPath("/workspace"), "/workspace");
  assert.equal(safeNextPath("/workspace/reports"), "/workspace/reports");
});

test("rejects external and protocol-relative targets", () => {
  assert.equal(safeNextPath("https://example.com"), "/workspace");
  assert.equal(safeNextPath("//example.com"), "/workspace");
  assert.equal(safeNextPath("/\\example.com"), "/workspace");
  assert.equal(safeNextPath("/login"), "/workspace");
});
