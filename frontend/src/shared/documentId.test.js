import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import { documentId } from './documentId.js';

test('교실 HTTP 환경에서도 회의록용 UUID v4를 만든다', () => {
  const source = { getRandomValues: bytes => webcrypto.getRandomValues(bytes) };
  const ids = new Set(Array.from({ length: 40 }, () => documentId(source)));
  assert.equal(ids.size, 40);
  for (const id of ids) assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.equal(documentId({ randomUUID: () => 'native' }), 'native');
});
