// Render the same flat, excited Sunny artwork for iOS and installed web apps.
// Run with Node.js and sharp available (npm package or NODE_PATH).
const path = require('node:path');
const sharp = require('sharp');
const root = path.resolve(__dirname, '..');
const source = path.join(root, 'web/icon.svg');
(async () => {
  for (const [file, size] of [
    ['ios/Sunday/Assets.xcassets/AppIcon.appiconset/AppIcon.png', 1024],
    ['web/icon-512.png', 512],
    ['web/icon-192.png', 192],
    ['web/apple-touch-icon.png', 180],
  ]) {
    await sharp(source, { density: 1200 }).resize(size, size)
      .flatten({ background: '#ffffff' }).removeAlpha().png()
      .toFile(path.join(root, file));
  }
})().catch(error => { console.error(error); process.exit(1); });
