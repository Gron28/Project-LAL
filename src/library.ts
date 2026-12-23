import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, realpathSync, statSync } from 'node:fs';
import { join, dirname, basename } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { DatabaseSync } from 'node:sqlite';

export const root = dirname(dirname(fileURLToPath(import.meta.url)));
const runtime = join(root, 'runtime/root/usr');
const archive = process.env.LAL2_ARCHIVE ?? '/mnt/data/Kiwix-Archives/wikipedia_en_all_maxi_2024-01.zim';
const essentials = join(root, 'essentials');
const archiveId = 'ada09bae-8e7e-547b-35ba-f75e9ca2af8c';

type Document = { id: string; file: string; title: string; edition: string; publisher: string; language: string };
type Hit = { title: string; edition: string; locator: string; passage: string; source: string; readerUrl: string; publisher?: string; page?: number; heading?: string };

function run(exe: string, args: string[], input?: string, seconds = 60): string {
  const result = spawnSync(exe, args, {
    input, encoding: 'utf8', timeout: seconds * 1000, maxBuffer: 32 * 1024 * 1024,
    env: { ...process.env, LD_LIBRARY_PATH: join(runtime, 'lib/x86_64-linux-gnu') },
  });
  if (result.error || result.status !== 0) {
    throw new Error(`${basename(exe)}: ${result.error?.message ?? (result.stderr.trim() || String(result.signal ?? result.status))}`);
  }
  return result.stdout;
}

function tool(name: string, args: string[], seconds?: number): string {
  return run(join(runtime, 'bin', name), args, undefined, seconds);
}

function verifiedArchive(): void {
  if (!existsSync(archive)) throw new Error('Wikipedia archive unavailable: ' + archive);
  if (!statSync(archive).isFile()) throw new Error('Wikipedia archive is not a file');
  const info = tool('zimdump', ['info', archive]);
  if (!info.includes('uuid: ' + archiveId)) throw new Error('Unexpected Wikipedia archive identity');
}

function article(index: number): string {
  const html = tool('zimdump', ['show', '--idx=' + index, archive]);
  return run('python3', [join(root, 'src/html-text.py')], html);
}

function words(query: string): string[] {
  const aliases: Record<string, string> = {
    lluvia: 'rain rainfall', pluviómetro: 'rain gauge', compresión: 'compression',
    archivo: 'file', recuperar: 'recover', temperatura: 'temperature',
  };
  return [...new Set((query.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [])
    .flatMap(word => [word, ...(aliases[word]?.split(' ') ?? [])])
    .filter(word => word.length > 1))];
}

function excerpt(text: string, query: string): string {
  const terms = words(query);
  const paragraphs = text.split(/\n+/).map(line => line.trim()).filter(line => line.length > 70);
  const score = (line: string) => terms.filter(word => line.toLowerCase().includes(word)).length;
  paragraphs.sort((a, b) => score(b) - score(a));
  return (paragraphs[0] ?? text.trim()).slice(0, 650);
}

function pagePassage(body: string, query: string): { passage: string; heading?: string } {
  const terms = words(query);
  const lines = body.split('\n').map(line => line.trim());
  let best = 0;
  let highScore = -1;
  for (const [index, line] of lines.entries()) {
    if (line.length < 30 || /(?:\.\s*){4}/.test(line)) continue;
    const score = terms.filter(term => line.toLowerCase().includes(term)).length;
    if (score > highScore) {
      best = index;
      highScore = score;
    }
  }
  let heading: string | undefined;
  for (let i = 0; i <= best; i++) {
    const numbered = lines[i].match(/^\d+(?:\.\d+)*\.\s+([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]+)$/);
    if (numbered) {
      heading = numbered[1];
      if (/^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]+$/.test(lines[i + 1] ?? '')) heading += ' ' + lines[i + 1];
    } else if (lines[i] && /^(?:-{3,}|\*{3,}|={3,})$/.test(lines[i + 1] ?? '')) {
      heading = lines[i];
    } else if (/^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{3,}$/.test(lines[i]) && !heading?.endsWith(lines[i])) {
      heading = lines[i];
    }
  }
  const passage = lines.slice(best, best + 4).join('\n').trim().slice(0, 650);
  return { passage: passage || body.trim().slice(0, 650), heading };
}

function wikiHit(index: number, query: string): Hit | undefined {
  const detail = tool('zimdump', ['list', '--details', '--idx=' + index, archive]);
  const title = detail.match(/\* title:\s*(.+)/)?.[1];
  const path = detail.match(/^path: (.+)$/m)?.[1];
  if (!title || !path || !detail.includes('text/html')) return;
  return { title, edition: 'Wikipedia English, 2024-01', source: path,
    locator: `zim:${archiveId}:${index}`, passage: excerpt(article(index), query),
    readerUrl: `http://127.0.0.1:8089/content/wikipedia_en_all_maxi_2024-01/${path.split('/').map(encodeURIComponent).join('/')}` };
}

function wikiSearch(query: string, titleOnly: boolean): Hit[] {
  verifiedArchive();
  const results: Hit[] = [];
  const hitIndices = new Set<number>();
  if (titleOnly) {
    const suggestions = tool('kiwix-search', ['-s', archive, query]).split('\n').filter(Boolean);
    for (const title of [...new Set([query, ...suggestions])].slice(0, 8)) {
      try {
        const detail = tool('zimdump', ['list', '--details', '--url=' + title.replaceAll(' ', '_'), archive]);
        const index = Number(detail.match(/\* idx:\s*(\d+)/)?.[1]);
        if (Number.isSafeInteger(index) && !hitIndices.has(index)) {
          hitIndices.add(index);
          const hit = wikiHit(index, query);
          if (hit) results.push(hit);
        }
      } catch { /* An approximate title need not have an exact entry path. */ }
      if (results.length === 5) break;
    }
  } else {
    // Searching the full text can take a minute on a hard disk; a caller with little time says how long is worth it.
    const output = tool('zimsearch', [archive, query], Number(process.env.LAL2_SEARCH_SECONDS) || undefined);
    for (const match of output.matchAll(/^article (\d+)$/gm)) {
      const index = Number(match[1]);
      if (hitIndices.has(index)) continue;
      hitIndices.add(index);
      const hit = wikiHit(index, query);
      if (hit) results.push(hit);
      if (results.length === 5) break;
    }
  }
  return results;
}

function documents(): Document[] {
  return JSON.parse(readFileSync(join(essentials, 'manifest.json'), 'utf8')) as Document[];
}

function original(doc: Document): string {
  const path = realpathSync(join(essentials, doc.file));
  if (dirname(path) !== realpathSync(essentials) || !statSync(path).isFile()) throw new Error('Invalid approved document path');
  return path;
}

function digest(path: string): string {
  return createHash('sha256').update(readFileSync(path)).digest('hex');
}

function pages(doc: Document): string[] {
  const path = original(doc);
  if (path.endsWith('.pdf')) return run('pdftotext', ['-layout', path, '-']).split('\f').filter((page, i, all) => i !== all.length - 1 || page.trim());
  return [readFileSync(path, 'utf8')];
}

function manualSearch(query: string): { hits: Hit[]; warnings: string[] } {
  const db = new DatabaseSync(':memory:');
  const warnings: string[] = [];
  try {
    db.exec('CREATE VIRTUAL TABLE pages USING fts5(id UNINDEXED, page UNINDEXED, title, body)');
    const insert = db.prepare('INSERT INTO pages VALUES (?, ?, ?, ?)');
    const docs = documents();
    for (const doc of docs) {
      try {
        let empty = 0;
        pages(doc).forEach((body, index) => {
          if (body.trim()) insert.run(doc.id, index + 1, doc.title, body);
          else empty++;
        });
        if (empty) warnings.push(`${doc.title}: ${empty} page(s) have no searchable text`);
      } catch (error) { warnings.push(String(error)); }
    }
    const terms = words(query);
    if (!terms.length) return { hits: [], warnings };
    const match = terms.map(term => '"' + term + '"').join(' OR ');
    const rows = db.prepare('SELECT id, page, body FROM pages WHERE pages MATCH ? ORDER BY bm25(pages) LIMIT 5').all(match);
    return { hits: rows.map(row => {
      const doc = docs.find(item => item.id === row.id)!;
      const path = original(doc);
      const page = Number(row.page);
      const body = String(row.body);
      return { title: doc.title, edition: doc.edition, source: path, publisher: doc.publisher, page,
        readerUrl: pathToFileURL(path).href + (path.endsWith('.pdf') ? '#page=' + page : ''),
        locator: `doc:${doc.id}:${page}:${digest(path)}`, ...pagePassage(body, query) };
    }), warnings };
  } finally {
    db.close();
  }
}

export function search(query: string, titleOnly: boolean, manualsOnly: boolean) {
  const started = performance.now();
  const manual = manualSearch(query);
  let wikipedia: Hit[] = [];
  const warnings = manual.warnings;
  if (!manualsOnly) {
    try { wikipedia = wikiSearch(query, titleOnly); }
    catch (error) { warnings.push(String(error)); }
  }
  return { outcome: wikipedia.length || manual.hits.length ? 'sources' : 'insufficient',
    elapsedMs: Math.round(performance.now() - started), wikipedia, manuals: manual.hits, warnings };
}

export function open(locator: string): { source: string; text: string; page?: number } {
  const [kind, id, entry, hash, extra] = locator.split(':');
  if (extra || !/^\d+$/.test(entry ?? '')) throw new Error('Invalid locator');
  const index = Number(entry);
  if (!Number.isSafeInteger(index)) throw new Error('Invalid locator index');
  if (kind === 'zim' && id === archiveId && !hash) {
    verifiedArchive();
    const detail = tool('zimdump', ['list', '--details', '--idx=' + index, archive]);
    return { source: detail.trim(), text: article(index) };
  }
  if (kind === 'doc' && index >= 1 && hash) {
    const doc = documents().find(item => item.id === id);
    if (!doc) throw new Error('Unknown document');
    const path = original(doc);
    if (digest(path) !== hash) throw new Error('Original document changed since search');
    const page = pages(doc)[index - 1];
    if (page === undefined) throw new Error('Page not found');
    return { source: path, page: index, text: page };
  }
  throw new Error('Invalid locator');
}
