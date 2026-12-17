import test from 'node:test';
import assert from 'node:assert/strict';
import { checkTeamRules, TEAM_RULE_EXAMPLES } from './teamRuleChecks.js';

const profile = { language: 'TypeScript', framework: 'React' };
const verdicts = results => results.map(result => result.status);

test('team checks report violations and pasted lines while unfamiliar rules stay unverified', async () => {
  const results = await checkTeamRules([...TEAM_RULE_EXAMPLES, '기존 공개 API 유지'],
    '예시입니다.\n```tsx\nvar count: any = 1;\n\tconsole["log"](count);\n```', profile);
  assert.deepEqual(verdicts(results), ['violation', 'violation', 'violation', 'violation', 'needs_review']);
  assert.match(results[0].reason, /3행/);
  assert.match(results[2].reason, /4행/);
});

test('comments, strings, and a property named any do not count as code violations', async () => {
  const results = await checkTeamRules(TEAM_RULE_EXAMPLES, `// var count: any; console.log(count);
const flags = { any: true };
const message = "var x: any; console.log(x)";
export function View() { return <span>{message}</span>; }`, profile);
  assert.deepEqual(verdicts(results), ['compliant', 'compliant', 'compliant', 'compliant']);
});

test('partial, invalid, or unsupported blocks withhold compliance', async () => {
  const completeThenPartial = '```ts\nconst first: number = 1;\n```\n```ts\nconst next =';
  assert.deepEqual(verdicts(await checkTeamRules(TEAM_RULE_EXAMPLES, completeThenPartial, profile)),
                   ['needs_review', 'needs_review', 'needs_review', 'needs_review']);
  assert.deepEqual(verdicts(await checkTeamRules(TEAM_RULE_EXAMPLES.slice(0, 3), '```python\nprint("ok")\n```', profile)),
                   ['needs_review', 'needs_review', 'needs_review']);
  assert.deepEqual(verdicts(await checkTeamRules(TEAM_RULE_EXAMPLES.slice(0, 3), 'const incomplete =', profile)),
                   ['needs_review', 'needs_review', 'needs_review']);
});
