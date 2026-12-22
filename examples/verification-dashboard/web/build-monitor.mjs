import { copyFile, mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export async function stageMonitor(target) {
  const output = resolve(target);
  await mkdir(resolve(output, 'assets'), { recursive: true });
  await Promise.all([
    copyFile(new URL('monitor.html', import.meta.url), resolve(output, 'monitor.html')),
    copyFile(new URL('src/monitor.mjs', import.meta.url), resolve(output, 'assets/monitor.mjs')),
    copyFile(new URL('src/style.css', import.meta.url), resolve(output, 'assets/style.css')),
  ]);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await stageMonitor(process.argv[2] ?? 'dist');
}
