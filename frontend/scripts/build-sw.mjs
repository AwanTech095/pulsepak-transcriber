import { createHash } from 'node:crypto'
import { readdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = dirname(dirname(fileURLToPath(import.meta.url)))
const dist = join(root, 'dist')
async function walk(directory) {
  const files = []
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    if (entry.isSymbolicLink()) throw new Error('Offline assets cannot be symbolic links.')
    const path = join(directory, entry.name)
    if (entry.isDirectory()) files.push(...await walk(path))
    else if (entry.name !== 'sw.js' && !entry.name.endsWith('.map')) files.push(path)
  }
  return files.sort()
}
const template = await readFile(join(root, 'public', 'sw.js'), 'utf8')
const hash = createHash('sha256').update(template)
const files = await walk(dist)
const urls = ['/']
for (const file of files) {
  const path = relative(dist, file).replaceAll('\\', '/')
  hash.update(path).update(await readFile(file))
  if (path !== 'index.html') urls.push('/' + path)
}
const release = hash.digest('hex').slice(0, 16)
const script = template.replace('__PULSEPAK_BUILD_ID__', release).replace('__PULSEPAK_PRECACHE__', JSON.stringify(urls))
await writeFile(join(dist, 'sw.js'), script)
console.log(`Offline shell ${release}: ${urls.length} precached resources`)
