import { copyFile } from 'node:fs/promises';
import { stageMonitor } from './build-monitor.mjs';

await Promise.all([
  copyFile('index.html', 'dist/index.html'),
  stageMonitor('dist'),
  copyFile('node_modules/react/umd/react.production.min.js', 'dist/assets/react.js'),
  copyFile('node_modules/react-dom/umd/react-dom.production.min.js', 'dist/assets/react-dom.js'),
  copyFile('node_modules/react/LICENSE', 'dist/assets/react-LICENSE.txt'),
  copyFile('node_modules/react-dom/LICENSE', 'dist/assets/react-dom-LICENSE.txt'),
  copyFile('react.mjs', 'dist/assets/react.mjs'),
  copyFile('react-dom.mjs', 'dist/assets/react-dom.mjs'),
]);
