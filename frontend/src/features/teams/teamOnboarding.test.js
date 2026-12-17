import test from 'node:test';
import assert from 'node:assert/strict';
import { mount } from '../../../test-support/appHarness.js';

test('팀 만들기 → 초대 복사 → 비교 → 이름 확인 → 명시적으로 선호 합치기', async () => {
  const ui = await mount('https://example.test/', 'coding', async (path, options) => {
    if (path === '/api/auth/me') return { ok: true, json: async () => ({ user: { id: 1, username: 'alice' } }) };
    if (path === '/api/teams' && !options.method) return { ok: true, json: async () => ({ teams: [] }) };
    return null;
  });
  try {
    await ui.click('팀 만들기 · 초대로 참여');
    assert.equal(document.querySelector('#new-team-name'), null);
    const proto = ui.dom.window.HTMLDialogElement.prototype;
    proto.showModal ??= function () { this.open = true; };
    proto.close ??= function () { this.open = false; };
    await ui.click('새 팀 만들기');
    assert.ok(document.querySelector('dialog[open] #new-team-name'));
    assert.deepEqual([...document.querySelectorAll('#new-team-domain option')].map(o => o.textContent), ['코딩 지침 맞추기', '문서 요약']);
    await ui.fill('#new-team-name', '우리 프론트엔드팀');
    await ui.act(async () => document.querySelector('form').dispatchEvent(new ui.dom.window.Event('submit', { bubbles: true, cancelable: true })));
    assert.equal(ui.state.creates, 1);
    assert.equal(document.querySelector('dialog'), null);
    assert.equal(ui.state.sessions, 0);
    await ui.click('초대 링크 복사');
    assert.equal(ui.state.copied, 'https://example.test/?team=team-invited');
    await ui.click('내 선호 고르기 시작');
    assert.ok(document.body.textContent.includes('우리 프론트엔드팀 · 2. 내 선호 고르기'));
    await ui.click('이 내용으로 시작');
    await ui.act(async () => document.querySelector('[aria-label^="예시 A 선택"]').click());
    assert.equal(ui.state.merges, 0);
    const merge = [...document.querySelectorAll('button')].find((b) => b.textContent === '내 선호를 팀 기준에 합치기');
    assert.equal(merge.disabled, false);
    assert.ok(document.querySelector('.team-me').textContent.includes('alice'));
    await ui.click('내 선호를 팀 기준에 합치기');
    assert.equal(ui.state.merges, 1);
    assert.ok(document.body.textContent.includes('반영 완료'));
    await ui.click('팀 안내와 초대로 돌아가기');
    assert.ok(document.body.textContent.includes('선호를 합친 팀원 1명'));
  } finally { await ui.close(); }
});

test('문서 요약 초대에서 원문 언어를 바꿔도 같은 팀을 유지한다', async () => {
  const ui = await mount('https://example.test/?team=team-invited', 'summarization_ko');
  try {
    assert.ok(document.body.textContent.includes('함께 개발팀'));
    assert.equal(ui.state.creates, 0);
    assert.equal(ui.state.sessions, 0);
    await ui.click('내 선호 고르기 시작');
    await ui.click('영어 요약');
    assert.ok(document.querySelector('#summarization-task'));
    assert.ok(document.body.textContent.includes('함께 개발팀 · 2. 내 선호 고르기'));
    ui.state.expectedDomain = 'summarization';
    await ui.click('이 내용으로 시작');
    assert.equal(ui.state.sessions, 1);
    assert.ok(document.querySelector('[aria-label^="예시 A 선택"]'));
    assert.equal(ui.state.team.domain_key, 'summarization_ko');
  } finally { await ui.close(); }
});

test('팀 선택을 다시 하지 않고 요약 결과 언어를 전환한다', async () => {
  const ui = await mount('https://example.test/?team=team-invited', 'summarization_ko', async path => {
    if (path !== '/api/teams/team-invited') return null;
    const team = { code: 'team-invited', name: '요약팀', domain_key: 'summarization_ko',
      members: ['alice'], agreements: [], prompt_language: 'ko', prompts: { ko: '한국어 출력' },
      alternate_summary: { prompt_language: 'ko', prompts: { ko: '영어 출력' } } };
    return { ok: true, json: async () => ({ team }) };
  });
  try {
    const prompt = () => document.querySelector('.team-result .prompt-box').textContent;
    assert.equal(prompt(), '한국어 출력');
    await ui.click('영어로 요약');
    assert.equal(prompt(), '영어 출력');
    await ui.click('한국어로 요약');
    assert.equal(prompt(), '한국어 출력');
    assert.equal(ui.state.sessions, 0);
  } finally { await ui.close(); }
});

test('없는 팀 초대는 오류를 알리고 새 팀을 임의로 만들지 않는다', async () => {
  const ui = await mount('https://example.test/?team=missing-team');
  try {
    assert.ok(document.querySelector('[role="alert"]').textContent.includes('팀을 찾을 수 없습니다'));
    assert.equal(ui.state.creates, 0);
    assert.equal(ui.state.sessions, 0);
    assert.equal([...document.querySelectorAll('button')].some((b) => b.textContent === '내 선호 고르기 시작'), false);
  } finally { await ui.close(); }
});

test('로그인 전에는 팀 생성 양식을 열지 않고 로그인으로 안내한다', async () => {
  const ui = await mount('https://example.test/');
  try {
    await ui.click('팀 기준 맞추기');
    await ui.click('로그인하고 새 팀 만들기');
    assert.equal(document.querySelector('#new-team-name'), null);
    assert.ok(document.querySelector('#auth-section'));
    assert.equal(ui.state.creates, 0);
  } finally { await ui.close(); }
});
