import assert from "node:assert/strict";
import test from "node:test";

import { validateBusinessFormData } from "./validation.ts";

function toFormData(entries: Record<string, string>): FormData {
  const form = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    form.set(key, value);
  }
  return form;
}

test("accepts valid business profile input and normalizes fields", () => {
  const result = validateBusinessFormData(
    toFormData({
      name: "  Cedar Bakery  ",
      industry: "Food & Hospitality",
      location: "  Pune, India ",
      currency: "inr",
      business_size: "",
      reporting_frequency: "monthly",
    }),
  );

  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.name, "Cedar Bakery");
    assert.equal(result.data.location, "Pune, India");
    assert.equal(result.data.currency, "INR");
    assert.equal(result.data.business_size, null);
    assert.equal(result.data.reporting_frequency, "monthly");
  }
});

test("rejects blank business name and invalid currency", () => {
  const result = validateBusinessFormData(
    toFormData({
      name: "   ",
      currency: "RUPEES",
      reporting_frequency: "monthly",
    }),
  );

  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.ok(result.fieldErrors.name);
    assert.ok(result.fieldErrors.currency);
  }
});
