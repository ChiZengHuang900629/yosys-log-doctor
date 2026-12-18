/* Only used by replay.py in a new, private working directory. No web input. */
import { WASI } from 'node:wasi';
import fs from 'node:fs';
import path from 'node:path';

const mod = await WebAssembly.compile(fs.readFileSync(process.argv[2]));
const jobs = JSON.parse(fs.readFileSync('jobs.json', 'utf8'));
const results = [];
for (const {rtl, script} of jobs) {
  fs.writeFileSync('design.v', rtl);
  const fd = fs.openSync('out.txt', 'w');
  try {
    const wasi = new WASI({ version: 'preview1', args: script ? ['yosys', '-p', script] : ['yosys','-V'],
      env: {}, preopens: {'.': path.resolve('.')}, stdout: fd, stderr: fd, returnOnExit: true });
    const instance = await WebAssembly.instantiate(mod, wasi.getImportObject());
    const code = wasi.start(instance);
    results.push({code, output: fs.readFileSync('out.txt','utf8')});
  } finally {
    try { fs.closeSync(fd); } catch (e) { if (e.code !== 'EBADF') throw e; }
  }
}
fs.writeFileSync('results.json', JSON.stringify(results));
