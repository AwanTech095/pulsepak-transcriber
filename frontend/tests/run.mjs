// Node tests cover controls, emulated IndexedDB and sync without a browser/paid API.
import { build } from 'esbuild'
import { mkdtempSync, writeFileSync, unlinkSync, rmdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'

const directory = mkdtempSync(join(tmpdir(), 'pulsepak-ui-test-'))
const file = join(directory, 'workspace.test.cjs')
try {
  const result = await build({ entryPoints: ['tests/workspace.test.tsx'], bundle: true,
    platform: 'node', format: 'cjs', write: false, jsx: 'automatic', loader: { '.png': 'dataurl' },
    define: { 'import.meta.env.PROD': 'false' } })
  writeFileSync(file, result.outputFiles[0].contents)
  const test = spawnSync(process.execPath, ['--test', file], { stdio: 'inherit' })
  process.exitCode = test.status ?? 1
} finally {
  try { unlinkSync(file) } finally { rmdirSync(directory) }
}
