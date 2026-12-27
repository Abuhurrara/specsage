/** Round axis values from zero to just above the highest value, for counts. */
export function ticks(highest: number): number[] {
  const rough = Math.max(1, highest / 4);
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? 10 * power;
  const whole = Math.max(1, Math.round(step));
  const steps = Math.max(1, Math.ceil(highest / whole));
  return Array.from({ length: steps + 1 }, (_, index) => index * whole);
}
