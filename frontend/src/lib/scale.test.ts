import { expect, it } from "vitest";
import { ticks } from "./scale";

it("chooses round whole numbers that cover the highest value", () => {
  expect(ticks(0)).toEqual([0, 1]);
  expect(ticks(3)).toEqual([0, 1, 2, 3]);
  expect(ticks(7)).toEqual([0, 2, 4, 6, 8]);
  expect(ticks(100)).toEqual([0, 50, 100]);
  for (let highest = 1; highest < 3000; highest++) {
    const values = ticks(highest);
    expect(values.at(-1)).toBeGreaterThanOrEqual(highest);
    expect(values.length).toBeLessThanOrEqual(6);
    expect(values.every(Number.isInteger)).toBe(true);
  }
});
