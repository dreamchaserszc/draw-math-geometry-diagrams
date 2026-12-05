#!/usr/bin/env node

const fs = require("fs");
const path = require("path");

async function main() {
  const [, , inputArg, outputArg] = process.argv;
  if (!inputArg || !outputArg) {
    throw new Error("Usage: node render_svg_png.js <input.svg> <output.png>");
  }

  const input = path.resolve(inputArg);
  const output = path.resolve(outputArg);
  if (!fs.existsSync(input)) {
    throw new Error(`Input SVG does not exist: ${input}`);
  }

  let sharp;
  try {
    sharp = require("sharp");
  } catch (error) {
    const userProfile = process.env.USERPROFILE || "";
    const candidates = [
      path.join(userProfile, ".dsh", "profiles", "node_modules", "sharp"),
      path.join(userProfile, ".workbuddy", "binaries", "node", "workspace", "node_modules", "sharp")
    ];
    for (const cand of candidates) {
      try {
        if (fs.existsSync(cand)) {
          sharp = require(cand);
          break;
        }
      } catch (e) {}
    }
    if (!sharp) {
      throw new Error(
        "The sharp package is unavailable. Ensure NODE_PATH includes sharp or install it."
      );
    }
  }

  fs.mkdirSync(path.dirname(output), { recursive: true });
  const dpi = parseInt(process.env.PNG_DPI || "300", 10);
  const metadata = await sharp(input, { density: dpi }).png().toFile(output);
  process.stdout.write(
    `WROTE: ${output} | ${metadata.width}x${metadata.height} | density=${dpi} | png\n`
  );
}

main().catch((error) => {
  process.stderr.write(`ERROR: ${error.message}\n`);
  process.exit(1);
});
