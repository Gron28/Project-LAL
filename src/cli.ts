import { open, search } from './library.ts';

const [command, ...args] = process.argv.slice(2);

try {
  if (command === 'research' && args.includes('--sources')) {
    const flags = new Set(['--sources', '--title', '--manuals']);
    if (args.some(arg => arg.startsWith('--') && !flags.has(arg))) throw new Error('Unknown option');
    const query = args.filter(arg => !flags.has(arg)).join(' ').trim();
    if (!query) throw new Error('A search query is required');
    console.log(JSON.stringify(search(query, args.includes('--title'), args.includes('--manuals')), null, 2));
  } else if (command === 'open' && args.length === 1) {
    const result = open(args[0]);
    console.log(result.source + (result.page ? '#page=' + result.page : '') + '\n\n' + result.text);
  } else {
    console.log('LAL v2 | Offline reference library\n\n  lal2 research --sources [--title|--manuals] QUERY\n  lal2 open LOCATOR\n  lal2 desktop');
    if (command && command !== '--help') process.exitCode = 2;
  }
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
}
