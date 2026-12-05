#!/usr/bin/env node
/**
 * Batch SVG->300DPI PNG renderer + Contact-Sheet Montage generator (v4.0.0).
 * Usage:
 *   node render_contact_sheet.js <figures_dir> [output_contact_sheet.png]
 *
 * 1. Renders all *.svg in <figures_dir> to 300 DPI *.png in parallel.
 * 2. Composites all exam *.png (excluding _*) into a 3-column labeled overview
 *    image (_contact_sheet.png) so Designer / Reviewer can inspect all figures
 *    in ONE single ViewImage call instead of 30-50 separate multimodal calls.
 */

const fs = require("fs");
const path = require("path");

function loadSharp() {
  try {
    return require("sharp");
  } catch (error) {
    const userProfile = process.env.USERPROFILE || "";
    const candidates = [
      path.join(userProfile, ".dsh", "profiles", "node_modules", "sharp"),
      path.join(userProfile, ".workbuddy", "binaries", "node", "workspace", "node_modules", "sharp"),
    ];
    for (const cand of candidates) {
      try {
        if (fs.existsSync(cand)) {
          return require(cand);
        }
      } catch (e) {}
    }
    throw new Error("The sharp package is unavailable. Ensure NODE_PATH includes sharp.");
  }
}

function escapeXml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function naturalCompare(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
}

async function main() {
  const [, , dirArg, outArg] = process.argv;
  if (!dirArg) {
    throw new Error("Usage: node render_contact_sheet.js <figures_dir> [output_contact_sheet.png]");
  }
  const figDir = path.resolve(dirArg);
  if (!fs.existsSync(figDir)) {
    throw new Error(`Figures directory does not exist: ${figDir}`);
  }
  const sharp = loadSharp();
  const dpi = parseInt(process.env.PNG_DPI || "300", 10);

  // Step 1: Batch render all SVGs to 300 DPI PNGs
  const entries = fs.readdirSync(figDir);
  const svgs = entries
    .filter((n) => n.toLowerCase().endsWith(".svg") && !n.startsWith("_"))
    .sort(naturalCompare);

  await Promise.all(
    svgs.map(async (svgName) => {
      const svgPath = path.join(figDir, svgName);
      const pngPath = path.join(figDir, svgName.replace(/\.svg$/i, ".png"));
      await sharp(svgPath, { density: dpi }).png().toFile(pngPath);
    })
  );

  // Step 2: Collect all figure PNGs (excluding _contact_sheet.png or _*)
  const pngs = fs
    .readdirSync(figDir)
    .filter((n) => n.toLowerCase().endsWith(".png") && !n.startsWith("_"))
    .sort(naturalCompare);

  if (pngs.length === 0) {
    process.stdout.write(`RENDERED_SVGS: ${svgs.length} | NO_PNGS_FOUND\n`);
    return;
  }

  const cols = Math.min(3, pngs.length);
  const rows = Math.ceil(pngs.length / cols);
  const cellW = 560;
  const headerH = 38;
  const imgH = 340;
  const cellH = headerH + imgH;
  const pad = 16;
  const sheetW = pad + cols * (cellW + pad);
  const sheetH = pad + rows * (cellH + pad);

  const composites = [];
  for (let i = 0; i < pngs.length; i++) {
    const name = pngs[i];
    const col = i % cols;
    const row = Math.floor(i / cols);
    const x = pad + col * (cellW + pad);
    const y = pad + row * (cellH + pad);

    const cardSvg = Buffer.from(
      `<svg xmlns="http://www.w3.org/2000/svg" width="${cellW}" height="${cellH}">` +
        `<rect x="0.5" y="0.5" width="${cellW - 1}" height="${cellH - 1}" rx="6" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>` +
        `<rect x="1" y="1" width="${cellW - 2}" height="${headerH}" rx="5" fill="#f1f5f9"/>` +
        `<text x="14" y="25" font-family="Consolas, Arial, sans-serif" font-size="18" font-weight="bold" fill="#0f172a">[${i + 1}/${pngs.length}] ${escapeXml(name)}</text>` +
      `</svg>`
    );
    composites.push({ input: cardSvg, left: x, top: y });

    const thumbBuf = await sharp(path.join(figDir, name))
      .resize(cellW - 20, imgH - 16, {
        fit: "contain",
        background: { r: 255, g: 255, b: 255, alpha: 1 },
      })
      .png()
      .toBuffer();

    composites.push({ input: thumbBuf, left: x + 10, top: y + headerH + 8 });
  }

  const outPath = path.resolve(outArg || path.join(figDir, "_contact_sheet.png"));
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  await sharp({
    create: {
      width: sheetW,
      height: sheetH,
      channels: 4,
      background: { r: 248, g: 250, b: 252, alpha: 1 },
    },
  })
    .composite(composites)
    .png()
    .toFile(outPath);

  process.stdout.write(
    `RENDERED_SVGS: ${svgs.length} | FIGURES: ${pngs.length} | CONTACT_SHEET: ${outPath} | ${sheetW}x${sheetH}\n`
  );
}

main().catch((error) => {
  process.stderr.write(`ERROR: ${error.message}\n`);
  process.exit(1);
});
