import fs from 'node:fs/promises';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
export const projectLicenses = {
  'GPL-3.0.txt': 'LICENSE',
  'CONTENT-LICENSE.md': 'content/LICENSE.md',
  'ECDICT-LICENSE': 'content/scope/ECDICT-LICENSE',
  'THIRD_PARTY_NOTICES.md': 'THIRD_PARTY_NOTICES.md',
};

// Use the same source bytes when populating public/ and checking the production build.
async function licenseFiles() {
  const files = new Map();
  const records = [];
  const visited = new Set();

  async function include(target, source) {
    const content = await fs.readFile(source);
    if (!content.length) throw new Error(`Empty license: ${source}`);
    files.set(target, content);
  }

  async function visit(name, parent = root) {
    let dir = path.join(parent, 'node_modules', name);
    try {
      await fs.access(path.join(dir, 'package.json'));
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
      dir = path.join(root, 'node_modules', name);
    }
    const pkg = JSON.parse(await fs.readFile(path.join(dir, 'package.json'), 'utf8'));
    const id = `${pkg.name}@${pkg.version}`;
    if (visited.has(id)) return;
    visited.add(id);
    const record = {
      name: pkg.name, version: pkg.version, license: pkg.license ?? 'See bundled license',
      repository: pkg.repository, files: [],
    };
    let hasLicense = false;
    for (const file of (await fs.readdir(dir)).sort()) {
      if (!/^(license|copying|notice)(\.|$|-)/i.test(file)) continue;
      const source = path.join(dir, file);
      if (!(await fs.stat(source)).isFile()) continue;
      if (/^(license|copying)/i.test(file)) hasLicense = true;
      const target = `${pkg.name.replaceAll('/', '_').replaceAll('@', '')}-${pkg.version}-${file}`;
      await include(`dependencies/${target}`, source);
      record.files.push(target);
    }
    if (!hasLicense) throw new Error(`Missing license file for ${id}`);
    records.push(record);
    for (const dep of Object.keys(pkg.dependencies ?? {})) await visit(dep, dir);
  }

  for (const [name, source] of Object.entries(projectLicenses)) await include(name, path.join(root, source));
  const pkg = JSON.parse(await fs.readFile(path.join(root, 'package.json'), 'utf8'));
  for (const name of Object.keys(pkg.dependencies)) await visit(name);
  files.set('dependencies/manifest.json', Buffer.from(JSON.stringify(records, null, 2)));
  return files;
}

export async function checkLicenses(directory) {
  for (const [name, expected] of await licenseFiles()) {
    const actual = await fs.readFile(path.join(directory, name));
    if (!actual.equals(expected)) throw new Error(`Stale ${name}. Run npm run build before packaging.`);
  }
}

if (import.meta.main) {
  const directory = path.join(root, 'public/licenses');
  const files = await licenseFiles();
  await fs.mkdir(path.join(directory, 'dependencies'), {recursive: true});
  for (const [name, bytes] of files) await fs.writeFile(path.join(directory, name), bytes);
  console.log(`Collected ${files.size} license, notice and manifest files.`);
}
