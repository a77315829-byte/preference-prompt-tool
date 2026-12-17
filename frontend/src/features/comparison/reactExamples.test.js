import assert from 'node:assert/strict';
import test from 'node:test';
import { mount } from '../../../test-support/appHarness.js';

test('React 결과의 팀 예시를 실행해도 내 선택과 프롬프트가 유지된다', async () => {
  const session = { session_id: 'sample', domain_key: 'coding', source_text: '상품 검색',
    total_rounds: 3, answered: 2, demo_mode: true, done: false,
    axes: [{ name: 'code_structure', estimate: 'compact' }, { name: 'style_management', estimate: 'theme' }],
    pair: { pair_id: 'last', a: { text: '첫 번째', combo: { type_detail: 'explicit' } },
      b: { text: '두 번째', combo: { type_detail: 'inferred' } } } };
  const response = data => ({ ok: true, status: 200, json: async () => structuredClone(data) });
  const ui = await mount('https://example.test/?team=team-invited', 'coding', async path => {
    if (path === '/api/sessions') return response({ session });
    if (path === '/api/sessions/sample/choices') {
      return response({ session: { ...session, done: true, answered: 3, pair: null,
        prompts: { ko: '내 코딩 지침' }, prompt_language: 'ko', prompt: '내 코딩 지침', exports: [] } });
    }
    return null;
  });
  try {
    await ui.click('내 선호 고르기 시작');
    await ui.click('이 내용으로 시작');
    await ui.act(async () => document.querySelector('.comparison-option').click());
    const panel = document.querySelector('.react-examples');
    await ui.act(async () => panel.querySelector('summary').click());
    for (const button of panel.querySelectorAll('.rx-body button')) {
      await ui.act(async () => button.click());
      assert.equal(button.getAttribute('aria-expanded'), 'true');
    }
    await ui.click('상품 검색');
    assert.equal(panel.querySelectorAll('li').length, 6);
    await ui.click('색상 변경 실습');
    await ui.click('한 곳씩 수정');
    const colors = () => [...panel.querySelectorAll('.rx-body p')].map(p => p.style.color);
    assert.notEqual(...colors());
    await ui.click('왼쪽 문구도 수정');
    assert.equal(...colors());
    assert.match(panel.textContent, /내 선택과 다름/);
    assert.match(panel.textContent, /내 선택과 같음/);
    assert.match(panel.textContent, /내 선택 미정/);
    assert.equal(document.querySelector('.prompt-box code').textContent, '내 코딩 지침');
  } finally { await ui.close(); }
});
