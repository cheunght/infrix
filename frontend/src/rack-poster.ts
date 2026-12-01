import type { Rack } from "./types";

export interface RackPosterLabels {
  statusLabel: (rack: Rack) => string;
  assetStatusLabel: (status: string) => string;
  locationFallback: string;
  ownerLabel: string;
  capacityLine: (used: number, total: number, rate: number, free: number, reserved: number) => string;
  installedHeading: (count: number) => string;
  colU: string;
  colDevice: string;
  colModel: string;
  colStatus: string;
  emptyRack: string;
  restrictedOccupancy: string;
  legendDevice: string;
  legendRepair: string;
  legendReserved: string;
  legendGap: string;
  reservedTag: string;
  exportedAt: (time: string) => string;
  notAvailable: string;
}

export interface RackPosterOptions {
  includeDeviceTable: boolean;
  includeModelSerial: boolean;
  includeFooter: boolean;
  usedU: (rack: Rack) => number;
  utilization: (rack: Rack) => number;
  utilizationColor: (rack: Rack) => string;
  labels: RackPosterLabels;
  exportedAtText?: string;
}

function escapeXml(value: string | number | null | undefined): string {
  return String(value ?? "").replace(/[&<>'"]/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "'": "&#39;",
    '"': "&quot;",
  })[ch] || ch);
}

function truncateText(text: string, maxChars: number): string {
  if (text.length <= maxChars) return text;
  return `${text.slice(0, Math.max(1, maxChars - 1))}…`;
}

function activeReservations(rack: Rack) {
  return (rack.reservations || []).filter((r) => !r.status || r.status === "active");
}

function computeGapUnits(rack: Rack): number[] {
  const ranges = [
    ...(rack.allocations || []).map((a) => ({ start_u: a.start_u, end_u: a.end_u })),
    ...activeReservations(rack).map((r) => ({ start_u: r.start_u, end_u: r.end_u })),
  ].sort((a, b) => a.start_u - b.start_u || a.end_u - b.end_u);
  const gaps: number[] = [];
  for (let i = 1; i < ranges.length; i += 1) {
    if (ranges[i].start_u - ranges[i - 1].end_u === 2) {
      const gapU = ranges[i - 1].end_u + 1;
      if (gapU >= 1 && gapU <= rack.total_u) gaps.push(gapU);
    }
  }
  return gaps;
}

function formatNow(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

function safeFileSegment(raw: string): string {
  return raw.replace(/[^a-zA-Z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "rack";
}

export function buildRackPosterSvg(rack: Rack, options: RackPosterOptions): {
  svg: string;
  width: number;
  height: number;
} {
  const { labels } = options;
  const totalU = Math.max(1, rack.total_u || 42);
  const restricted = Boolean(rack.occupancy_restricted);
  const showTable = options.includeDeviceTable && !restricted;
  const devices = restricted
    ? []
    : [...(rack.allocations || [])].sort((a, b) => b.end_u - a.end_u || a.asset - b.asset);
  const reservations = restricted ? [] : activeReservations(rack);
  const gaps = restricted ? [] : computeGapUnits(rack);

  const width = showTable ? 1040 : 540;
  const padX = 32;
  const headerTop = 28;
  const headerHeight = 86;
  const contentTop = headerTop + headerHeight + 16;

  // Compute elevation height cleanly so 42U–48U fit comfortably on one A4 sheet
  const uHeight = totalU <= 24 ? 26 : totalU <= 42 ? 22 : 20;
  const cabinetInnerHeight = totalU * uHeight;
  const cabinetOuterHeight = cabinetInnerHeight + 16;

  const rowHeight = options.includeModelSerial ? 34 : 26;
  const tableHeaderHeight = 32 + 28; // section title + thead
  const tableHeight = showTable ? tableHeaderHeight + Math.max(1, devices.length) * rowHeight + 12 : 0;
  const bodyHeight = Math.max(cabinetOuterHeight, tableHeight);
  const footerHeight = options.includeFooter ? 42 : 16;
  const height = contentTop + bodyHeight + footerHeight + 16;

  const used = options.usedU(rack);
  const rate = options.utilization(rack);
  const free = rack.free_u ?? Math.max(0, totalU - used);
  const reserved = rack.reserved_u ?? 0;
  const rateColor = options.utilizationColor(rack);
  const locationText = [rack.data_center_name, rack.server_room_name].filter(Boolean).join(" / ") || labels.locationFallback;
  const rackNameText = rack.name && rack.name.trim() && !rack.name.includes(rack.code) ? rack.name.trim() : "";
  const statusText = labels.statusLabel(rack);
  const statusBg = rack.status === "disabled" || rack.is_active === false ? "#f1f5f9" : rack.status === "reserved" ? "#fffbeb" : "#f0fdf4";
  const statusFg = rack.status === "disabled" || rack.is_active === false ? "#64748b" : rack.status === "reserved" ? "#b45309" : "#15803d";

  // Cabinet geometry
  const railLabelW = 28;
  const railW = 9;
  const slotW = showTable ? 348 : width - padX * 2 - railLabelW * 2 - railW * 2;
  const cabX = padX + railLabelW;
  const slotX = cabX + railW;
  const cabTop = contentTop;
  const slotTop = cabTop + 8;

  const parts: string[] = [];
  parts.push(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `<defs>`,
    `<pattern id="gap-hatch-${rack.id}" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">`,
    `<rect width="8" height="8" fill="#e2e8f0" />`,
    `<line x1="0" y1="0" x2="0" y2="8" stroke="#cbd5e1" stroke-width="4" />`,
    `</pattern>`,
    `<pattern id="res-hatch-${rack.id}" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">`,
    `<rect width="8" height="8" fill="#eff6ff" />`,
    `<line x1="0" y1="0" x2="0" y2="8" stroke="#bfdbfe" stroke-width="3" />`,
    `</pattern>`,
    `</defs>`,
    `<style>`,
    `text { font-family: Inter, "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif; }`,
    `</style>`,
    `<rect width="${width}" height="${height}" fill="#ffffff" />`,
  );

  // Header card
  parts.push(
    `<rect x="${padX}" y="${headerTop}" width="${width - padX * 2}" height="${headerHeight}" rx="8" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1" />`,
    `<text x="${padX + 16}" y="${headerTop + 30}" font-size="20" font-weight="700" fill="#172033">${escapeXml(rack.code)}</text>`,
  );
  const codeApproxW = Math.min(260, rack.code.length * 13 + 18);
  const badgeX = padX + 16 + codeApproxW;
  parts.push(
    `<rect x="${badgeX}" y="${headerTop + 13}" width="${Math.max(46, statusText.length * 13 + 16)}" height="22" rx="11" fill="${statusBg}" />`,
    `<text x="${badgeX + Math.max(46, statusText.length * 13 + 16) / 2}" y="${headerTop + 28}" text-anchor="middle" font-size="11" font-weight="600" fill="${statusFg}">${escapeXml(statusText)}</text>`,
  );
  if (rackNameText) {
    parts.push(
      `<text x="${badgeX + Math.max(46, statusText.length * 13 + 16) + 12}" y="${headerTop + 29}" font-size="13" fill="#536481">${escapeXml(truncateText(rackNameText, 36))}</text>`,
    );
  }

  const metaLine = [
    locationText,
    rack.owner_name ? `${labels.ownerLabel}: ${rack.owner_name}` : "",
  ].filter(Boolean).join("  ·  ");
  parts.push(
    `<text x="${padX + 16}" y="${headerTop + 53}" font-size="12" fill="#536481">${escapeXml(truncateText(metaLine, showTable ? 90 : 48))}</text>`,
  );

  if (!restricted) {
    const capText = labels.capacityLine(used, totalU, rate, free, reserved);
    parts.push(
      `<text x="${padX + 16}" y="${headerTop + 74}" font-size="12" font-weight="600" fill="#172033">${escapeXml(capText)}</text>`,
    );
    // Utilization mini bar on right of header
    const barW = 140;
    const barX = width - padX - 16 - barW;
    const barY = headerTop + 64;
    const fillW = Math.round((Math.min(100, rate) / 100) * barW);
    parts.push(
      `<rect x="${barX}" y="${barY}" width="${barW}" height="8" rx="4" fill="#e2e8f0" />`,
      `<rect x="${barX}" y="${barY}" width="${fillW}" height="8" rx="4" fill="${rateColor}" />`,
    );
  } else {
    parts.push(
      `<text x="${padX + 16}" y="${headerTop + 74}" font-size="12" fill="#7183a0">${escapeXml(labels.restrictedOccupancy)}</text>`,
    );
  }

  // Cabinet enclosure frame
  parts.push(
    `<rect x="${cabX}" y="${cabTop}" width="${slotW + railW * 2}" height="${cabinetOuterHeight}" rx="4" fill="#293747" />`,
    `<rect x="${slotX}" y="${slotTop}" width="${slotW}" height="${cabinetInnerHeight}" fill="#f1f5f9" />`,
  );

  // U-grid lines and both-side U labels
  for (let u = totalU; u >= 1; u -= 1) {
    const rowIdx = totalU - u;
    const y = slotTop + rowIdx * uHeight;
    const isMajor = u % 5 === 0 || u === 1 || u === totalU;
    if (rowIdx > 0) {
      parts.push(
        `<line x1="${slotX}" y1="${y}" x2="${slotX + slotW}" y2="${y}" stroke="${isMajor ? "#94a3b8" : "#d8e0ea"}" stroke-width="${isMajor ? 1 : 0.7}" />`,
      );
    }
    const labelY = y + uHeight / 2 + 3.5;
    const labelColor = isMajor ? "#334155" : "#94a3b8";
    const labelWeight = isMajor ? "600" : "400";
    parts.push(
      `<text x="${cabX - 6}" y="${labelY}" text-anchor="end" font-size="10" font-weight="${labelWeight}" fill="${labelColor}">${u}</text>`,
      `<text x="${cabX + slotW + railW * 2 + 6}" y="${labelY}" text-anchor="start" font-size="10" font-weight="${labelWeight}" fill="${labelColor}">${u}</text>`,
    );
  }

  if (restricted) {
    parts.push(
      `<text x="${slotX + slotW / 2}" y="${slotTop + cabinetInnerHeight / 2}" text-anchor="middle" font-size="13" fill="#64748b">${escapeXml(labels.restrictedOccupancy)}</text>`,
    );
  } else {
    // Unavailable 1U gaps
    for (const gapU of gaps) {
      const y = slotTop + (totalU - gapU) * uHeight;
      parts.push(
        `<rect x="${slotX + 1}" y="${y + 1}" width="${slotW - 2}" height="${uHeight - 2}" fill="url(#gap-hatch-${rack.id})" />`,
      );
    }

    // Active reservations
    for (const res of reservations) {
      const startU = Math.max(1, Math.min(totalU, res.start_u));
      const endU = Math.max(startU, Math.min(totalU, res.end_u));
      const units = endU - startU + 1;
      const y = slotTop + (totalU - endU) * uHeight + 1;
      const h = units * uHeight - 2;
      const resLabel = truncateText(`${labels.reservedTag} · ${res.purpose || `U${startU}-U${endU}`}`, 34);
      parts.push(
        `<rect x="${slotX + 2}" y="${y}" width="${slotW - 4}" height="${h}" rx="3" fill="url(#res-hatch-${rack.id})" stroke="#60a5fa" stroke-dasharray="4 2" stroke-width="1" />`,
        `<text x="${slotX + 10}" y="${y + h / 2 + 4}" font-size="11" font-weight="600" fill="#1d4ed8">${escapeXml(resLabel)}</text>`,
      );
    }

    // Mounted devices
    for (const alloc of devices) {
      const startU = Math.max(1, Math.min(totalU, alloc.start_u));
      const endU = Math.max(startU, Math.min(totalU, alloc.end_u));
      const units = endU - startU + 1;
      const y = slotTop + (totalU - endU) * uHeight + 1;
      const h = units * uHeight - 2;
      const accent = alloc.status === "repair" ? "#d97706" : (alloc.device_type_color || "#475569");
      const bg = alloc.status === "repair" ? "#fef3c7" : "#ffffff";
      const border = alloc.status === "repair" ? "#f59e0b" : "#cbd5e1";
      const primaryName = truncateText(alloc.asset_name?.trim() || alloc.asset_no, units === 1 ? 26 : 32);
      const uRange = units === 1 ? `U${startU}` : `U${startU}-U${endU}`;
      parts.push(
        `<rect x="${slotX + 2}" y="${y}" width="${slotW - 4}" height="${h}" rx="3" fill="${bg}" stroke="${border}" stroke-width="1" />`,
        `<rect x="${slotX + 2}" y="${y}" width="4" height="${h}" rx="2" fill="${accent}" />`,
      );
      if (h >= 34) {
        const subText = truncateText([alloc.asset_no, alloc.device_type_name].filter(Boolean).join(" · "), 32);
        parts.push(
          `<text x="${slotX + 12}" y="${y + h / 2 - 2}" font-size="11.5" font-weight="600" fill="#172033">${escapeXml(primaryName)}</text>`,
          `<text x="${slotX + 12}" y="${y + h / 2 + 12}" font-size="10" fill="#64748b">${escapeXml(subText)}</text>`,
          `<text x="${slotX + slotW - 10}" y="${y + h / 2 + 4}" text-anchor="end" font-size="10" font-weight="600" fill="#64748b">${escapeXml(uRange)}</text>`,
        );
      } else {
        parts.push(
          `<text x="${slotX + 12}" y="${y + h / 2 + 3.5}" font-size="11" font-weight="600" fill="#172033">${escapeXml(primaryName)}</text>`,
          `<text x="${slotX + slotW - 10}" y="${y + h / 2 + 3.5}" text-anchor="end" font-size="10" fill="#64748b">${escapeXml(uRange)}</text>`,
        );
      }
    }
  }

  // Right-side installed devices table
  if (showTable) {
    const tableX = cabX + slotW + railW * 2 + railLabelW + 20;
    const tableW = width - padX - tableX;
    parts.push(
      `<text x="${tableX}" y="${contentTop + 18}" font-size="14" font-weight="700" fill="#172033">${escapeXml(labels.installedHeading(devices.length))}</text>`,
    );
    const theadY = contentTop + 28;
    parts.push(
      `<rect x="${tableX}" y="${theadY}" width="${tableW}" height="28" rx="4" fill="#f1f5f9" />`,
      `<text x="${tableX + 10}" y="${theadY + 18}" font-size="11" font-weight="600" fill="#475569">${escapeXml(labels.colU)}</text>`,
      `<text x="${tableX + 82}" y="${theadY + 18}" font-size="11" font-weight="600" fill="#475569">${escapeXml(labels.colDevice)}</text>`,
      `<text x="${tableX + tableW - 160}" y="${theadY + 18}" font-size="11" font-weight="600" fill="#475569">${escapeXml(labels.colModel)}</text>`,
      `<text x="${tableX + tableW - 12}" y="${theadY + 18}" text-anchor="end" font-size="11" font-weight="600" fill="#475569">${escapeXml(labels.colStatus)}</text>`,
    );
    if (!devices.length) {
      parts.push(
        `<text x="${tableX + tableW / 2}" y="${theadY + 60}" text-anchor="middle" font-size="12" fill="#94a3b8">${escapeXml(labels.emptyRack)}</text>`,
      );
    } else {
      devices.forEach((alloc, index) => {
        const y = theadY + 28 + index * rowHeight;
        const rowBg = index % 2 === 1 ? "#f8fafc" : "#ffffff";
        const dotColor = alloc.status === "repair" ? "#d97706" : (alloc.device_type_color || "#64748b");
        const uText = alloc.start_u === alloc.end_u ? `U${alloc.start_u}` : `U${alloc.start_u}-U${alloc.end_u}`;
        const nameText = truncateText(alloc.asset_name?.trim() || alloc.asset_no, 22);
        const modelText = truncateText(
          [alloc.device_type_name, alloc.model_name].filter(Boolean).join(" · ") || labels.notAvailable,
          16,
        );
        const statusColor = alloc.status === "repair" ? "#b45309" : alloc.status === "retired" ? "#64748b" : "#15803d";
        parts.push(
          `<rect x="${tableX}" y="${y}" width="${tableW}" height="${rowHeight}" fill="${rowBg}" />`,
          `<line x1="${tableX}" y1="${y + rowHeight}" x2="${tableX + tableW}" y2="${y + rowHeight}" stroke="#eef2f6" stroke-width="1" />`,
          `<text x="${tableX + 10}" y="${y + (options.includeModelSerial ? 15 : 17)}" font-size="11" font-weight="600" fill="#475569">${escapeXml(uText)}</text>`,
          `<circle cx="${tableX + 86}" cy="${y + (options.includeModelSerial ? 11 : 13)}" r="3.5" fill="${dotColor}" />`,
          `<text x="${tableX + 95}" y="${y + (options.includeModelSerial ? 15 : 17)}" font-size="11.5" font-weight="600" fill="#172033">${escapeXml(nameText)}</text>`,
        );
        if (options.includeModelSerial) {
          const sub = truncateText([alloc.asset_no, alloc.serial_number].filter(Boolean).join(" · "), 28);
          parts.push(
            `<text x="${tableX + 95}" y="${y + 28}" font-size="10" fill="#7183a0">${escapeXml(sub)}</text>`,
          );
        }
        parts.push(
          `<text x="${tableX + tableW - 160}" y="${y + (options.includeModelSerial ? 15 : 17)}" font-size="11" fill="#536481">${escapeXml(modelText)}</text>`,
          `<text x="${tableX + tableW - 12}" y="${y + (options.includeModelSerial ? 15 : 17)}" text-anchor="end" font-size="11" font-weight="600" fill="${statusColor}">${escapeXml(labels.assetStatusLabel(alloc.status))}</text>`,
        );
      });
    }
  }

  // Footer legend & timestamp
  if (options.includeFooter) {
    const footY = height - 24;
    parts.push(
      `<line x1="${padX}" y1="${footY - 16}" x2="${width - padX}" y2="${footY - 16}" stroke="#e2e8f0" stroke-width="1" />`,
      `<rect x="${padX}" y="${footY - 8}" width="10" height="10" rx="2" fill="#2563eb" />`,
      `<text x="${padX + 15}" y="${footY + 1}" font-size="11" fill="#536481">${escapeXml(labels.legendDevice)}</text>`,
      `<rect x="${padX + 80}" y="${footY - 8}" width="10" height="10" rx="2" fill="#d97706" />`,
      `<text x="${padX + 95}" y="${footY + 1}" font-size="11" fill="#536481">${escapeXml(labels.legendRepair)}</text>`,
      `<rect x="${padX + 152}" y="${footY - 8}" width="10" height="10" rx="2" fill="#eff6ff" stroke="#60a5fa" />`,
      `<text x="${padX + 167}" y="${footY + 1}" font-size="11" fill="#536481">${escapeXml(labels.legendReserved)}</text>`,
      `<rect x="${padX + 234}" y="${footY - 8}" width="10" height="10" rx="2" fill="#cbd5e1" />`,
      `<text x="${padX + 249}" y="${footY + 1}" font-size="11" fill="#536481">${escapeXml(labels.legendGap)}</text>`,
      `<text x="${width - padX}" y="${footY + 1}" text-anchor="end" font-size="11" fill="#7183a0">${escapeXml(labels.exportedAt(options.exportedAtText || formatNow()))}</text>`,
    );
  }

  parts.push("</svg>");
  return { svg: parts.join(""), width, height };
}

export function downloadRackPosterSvg(rack: Rack, options: RackPosterOptions) {
  const { svg } = buildRackPosterSvg(rack, options);
  const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${safeFileSegment(rack.code)}-layout.svg`;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function downloadRackPosterPng(rack: Rack, options: RackPosterOptions, scale = 2): Promise<void> {
  const { svg, width, height } = buildRackPosterSvg(rack, options);
  const svgBlob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  const svgUrl = URL.createObjectURL(svgBlob);
  try {
    const image = await new Promise<HTMLImageElement>((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Failed to rasterize rack layout SVG"));
      img.src = svgUrl;
    });
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas 2D context unavailable");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale);
    ctx.drawImage(image, 0, 0, width, height);
    const pngBlob = await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Failed to encode PNG"))), "image/png");
    });
    const pngUrl = URL.createObjectURL(pngBlob);
    const anchor = document.createElement("a");
    anchor.href = pngUrl;
    anchor.download = `${safeFileSegment(rack.code)}-layout.png`;
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(pngUrl);
  } finally {
    URL.revokeObjectURL(svgUrl);
  }
}

export function printRackPosters(racks: Rack[], options: RackPosterOptions, documentTitle: string): void {
  if (!racks.length) return;
  const exportedAtText = options.exportedAtText || formatNow();
  const sheets = racks.map((rack) => {
    const { svg } = buildRackPosterSvg(rack, { ...options, exportedAtText });
    return `<section class="rack-print-sheet">${svg}</section>`;
  }).join("");

  const iframe = document.createElement("iframe");
  iframe.style.position = "fixed";
  iframe.style.right = "0";
  iframe.style.bottom = "0";
  iframe.style.width = "0";
  iframe.style.height = "0";
  iframe.style.border = "0";
  iframe.setAttribute("aria-hidden", "true");
  document.body.appendChild(iframe);

  const frameDoc = iframe.contentDocument || iframe.contentWindow?.document;
  if (!frameDoc || !iframe.contentWindow) {
    iframe.remove();
    return;
  }

  frameDoc.open();
  frameDoc.write(`<!doctype html>
<html lang="${escapeXml(document.documentElement.lang || "zh-CN")}">
  <head>
    <meta charset="utf-8" />
    <title>${escapeXml(documentTitle)}</title>
    <style>
      * { box-sizing: border-box; }
      @page { size: A4 portrait; margin: 8mm; }
      html, body { margin: 0; padding: 0; background: #ffffff; }
      .rack-print-sheet {
        display: flex;
        align-items: flex-start;
        justify-content: center;
        width: 100%;
        page-break-after: always;
        break-after: page;
      }
      .rack-print-sheet:last-child {
        page-break-after: auto;
        break-after: auto;
      }
      .rack-print-sheet svg {
        width: 100%;
        max-height: 278mm;
        height: auto;
        display: block;
      }
    </style>
  </head>
  <body>${sheets}</body>
</html>`);
  frameDoc.close();

  const cleanup = () => {
    window.setTimeout(() => iframe.remove(), 1000);
  };
  iframe.contentWindow.addEventListener("afterprint", cleanup, { once: true });
  window.setTimeout(() => {
    iframe.contentWindow?.focus();
    iframe.contentWindow?.print();
    // Fallback cleanup in case afterprint doesn't fire in some browsers
    window.setTimeout(() => iframe.remove(), 60_000);
  }, 150);
}
