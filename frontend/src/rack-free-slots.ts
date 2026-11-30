import type { Rack } from "./types";

export interface RackFreeSpan {
  start_u: number;
  end_u: number;
  units: number;
}

export function rackContiguousFreeSpans(rack: Rack, minUnits = 1): RackFreeSpan[] {
  if (
    rack.occupancy_restricted ||
    rack.status !== "in_use" ||
    rack.is_active === false ||
    !rack.total_u ||
    rack.total_u < 1
  ) {
    return [];
  }
  const totalU = rack.total_u;
  const blocked = new Uint8Array(totalU + 1);
  const ranges: Array<{ start_u: number; end_u: number }> = [];
  for (const allocation of rack.allocations || []) {
    ranges.push({ start_u: allocation.start_u, end_u: allocation.end_u });
  }
  for (const reservation of rack.reservations || []) {
    if (reservation.status && reservation.status !== "active") continue;
    ranges.push({ start_u: reservation.start_u, end_u: reservation.end_u });
  }
  ranges.sort((a, b) => a.start_u - b.start_u || a.end_u - b.end_u);
  for (const range of ranges) {
    const start = Math.max(1, range.start_u);
    const end = Math.min(totalU, range.end_u);
    for (let u = start; u <= end; u += 1) blocked[u] = 1;
  }
  // Canonical 1U gap rule: a single 1U sandwiched between two occupied/reserved blocks is unavailable.
  for (let i = 1; i < ranges.length; i += 1) {
    const prev = ranges[i - 1];
    const curr = ranges[i];
    if (curr.start_u - prev.end_u === 2) {
      const gapU = prev.end_u + 1;
      if (gapU >= 1 && gapU <= totalU) blocked[gapU] = 1;
    }
  }

  const spans: RackFreeSpan[] = [];
  let start = 0;
  for (let u = 1; u <= totalU; u += 1) {
    if (!blocked[u]) {
      if (!start) start = u;
    } else if (start) {
      const units = u - start;
      if (units >= minUnits) spans.push({ start_u: start, end_u: u - 1, units });
      start = 0;
    }
  }
  if (start) {
    const units = totalU - start + 1;
    if (units >= minUnits) spans.push({ start_u: start, end_u: totalU, units });
  }
  return spans;
}

export function rackMaxContiguousFreeU(rack: Rack): number {
  const spans = rackContiguousFreeSpans(rack, 1);
  let max = 0;
  for (const span of spans) {
    if (span.units > max) max = span.units;
  }
  return max;
}
