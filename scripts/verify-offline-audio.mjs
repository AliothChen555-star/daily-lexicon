// Optional end-to-end decode pass. No network, app profile or microphone required.
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { strict as assert } from 'node:assert';

const root = new URL('../public/audio/', import.meta.url);
const clips = JSON.parse(fs.readFileSync(new URL('manifest.json', root)));
const pack = JSON.parse(fs.readFileSync(new URL('../content/pack.json', import.meta.url)));
assert.equal(clips.length, pack.expectedWords * 3);
assert.equal(new Set(clips.map(clip => clip.file)).size, clips.length);

const browser = await chromium.launch({ channel: 'chrome' });
try {
  const context = await browser.newContext({ offline: true });
  const page = await context.newPage();
  await page.evaluate(() => { window.decoder = new OfflineAudioContext(1, 48000, 48000); });
  const failures = [];
  let maxDrift = 0;
  // Limit the number of simultaneous buffers even for a full vocabulary.
  const batch = 96;
  for (let start = 0; start < clips.length; start += batch) {
    const inputs = clips.slice(start, start + batch).map(({ file, sha256, seconds }) => {
      assert.match(file, /^(?:[a-z]+|x_(?:[0-9a-f]{2})+)(?:--[12])?\.(?:wav|ogg)$/);
      const data = fs.readFileSync(new URL(file, root));
      assert.equal(createHash('sha256').update(data).digest('hex'), sha256, file);
      assert.ok(Number.isFinite(seconds) && seconds > 0, file);
      return { file, seconds, content: data.toString('base64') };
    });
    const results = await page.evaluate(async list => Promise.all(list.map(async ({ file, seconds, content }) => {
      try {
        const bytes = Uint8Array.fromBase64 ? Uint8Array.fromBase64(content)
          : Uint8Array.from(atob(content), ch => ch.charCodeAt(0));
        const decoded = await window.decoder.decodeAudioData(bytes.buffer);
        const delta = Math.abs(decoded.duration - seconds);
        const samples = decoded.getChannelData(0);
        let sum = 0;
        for (const value of samples) sum += value * value;
        if (!(sum > 0) || !Number.isFinite(sum)) return { file, error: 'Silent or invalid samples' };
        if (!(delta <= .025)) return { file, error: 'Duration differs by more than 25 ms' };
        return { file, delta };
      } catch (error) {
        return { file, error: String(error) };
      }
    })), inputs);
    for (const result of results) {
      if (result.error) failures.push(result);
      else maxDrift = Math.max(maxDrift, result.delta);
    }
    if (start % (batch * 20) === 0) console.log('Decoded', start + inputs.length, '/', clips.length);
  }
  console.log('Decoded', clips.length, 'files. Failures', failures.length, 'Max drift (ms)', (maxDrift * 1000).toFixed(3));
  if (failures.length) {
    console.error(failures.slice(0, 25));
    process.exitCode = 1;
  }
} finally {
  await browser.close();
}
