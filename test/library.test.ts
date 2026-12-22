import assert from 'node:assert/strict';
import { test } from 'node:test';
import { open, search } from '../src/library.ts';

test('manual citation binds original document and page', () => {
  const result = search('recover damaged files', false, true);
  assert.equal(result.outcome, 'sources');
  const hit = result.manuals.find(item => item.title === 'bzip2 and libbzip2');
  assert.ok(hit);
  const page = open(hit.locator);
  assert.match(page.text, /bzip2recover/);
  assert.ok(page.page);
  assert.throws(() => open(hit.locator.replace(/:[a-f0-9]{64}$/, ':' + '0'.repeat(64))), /changed/);
});

test('Spanish manual is discoverable and opens offline', () => {
  const result = search('descripciones páginas manual', false, true);
  const hit = result.manuals.find(item => item.title.includes('español'));
  assert.ok(hit);
  assert.match(open(hit.locator).text, /apropos/);
});

test('invalid locators are rejected', () => {
  for (const locator of ['doc:../private:1:x', 'zim:wrong:1', 'doc:bzip2-manual:0:x', 'bad']) {
    assert.throws(() => open(locator));
  }
});
