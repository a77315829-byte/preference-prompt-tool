export const TEAM_RULE_EXAMPLES = ['any 타입 사용 금지', 'var 사용 금지', 'console.log 사용 금지', '탭 들여쓰기 금지'];

const RULES = {
  'any 타입 사용 금지': 'any',
  'var 사용 금지': 'var',
  'console.log 사용 금지': 'log',
  '탭 들여쓰기 금지': 'tab',
};

const LABELS = { any: '명시적 any 타입', var: 'var 선언', log: '직접 console.log 호출', tab: '탭 들여쓰기' };
const LANGUAGES = { javascript: 'JS', js: 'JS', jsx: 'JSX', typescript: 'TS', ts: 'TS', tsx: 'TSX' };
const needsReview = 'needs_review';

function extractBlocks(answer) {
  const lines = answer.split(/\r?\n/);
  if (!lines.some(line => /^\s*```/.test(line))) {
    return { blocks: [{ text: answer, tag: '', start: 1 }], incomplete: false };
  }
  const blocks = [];
  let open = null;
  lines.forEach((line, index) => {
    if (open) {
      if (/^\s*```\s*$/.test(line)) {
        if (open.lines.join('\n').trim()) blocks.push({ text: open.lines.join('\n'), tag: open.tag, start: open.start });
        open = null;
      } else open.lines.push(line);
    } else {
      const fence = line.match(/^\s*```\s*([^\s`]*)[^`]*$/);
      if (fence) open = { tag: fence[1].toLowerCase(), start: index + 2, lines: [] };
    }
  });
  return { blocks, incomplete: Boolean(open) };
}

function codeFindings(ts, blocks, language, framework) {
  const findings = {};
  const checked = { any: 0, var: 0, log: 0 };
  let missing = false;
  let missingTypes = false;
  for (const block of blocks) {
    const kind = block.tag ? LANGUAGES[block.tag] : language === 'typescript'
      ? (framework === 'react' ? 'TSX' : 'TS') : language === 'javascript' ? (framework === 'react' ? 'JSX' : 'JS') : null;
    if (!kind) { missing = true; continue; }
    const file = ts.createSourceFile(`answer.${kind.toLowerCase()}`, block.text, ts.ScriptTarget.Latest, true, ts.ScriptKind[kind]);
    if (file.parseDiagnostics.length || !file.statements.length) { missing = true; continue; }
    const typed = kind === 'TS' || kind === 'TSX';
    if (typed) checked.any += 1;
    else missingTypes = true;
    checked.var += 1;
    checked.log += 1;
    function mark(rule, node) {
      findings[rule] ??= block.start + file.getLineAndCharacterOfPosition(node.getStart(file)).line;
    }
    function visit(node) {
      if (typed && node.kind === ts.SyntaxKind.AnyKeyword) mark('any', node);
      if (ts.isVariableDeclarationList(node) && !(node.flags & ts.NodeFlags.BlockScoped)) mark('var', node);
      if (ts.isCallExpression(node)) {
        const access = node.expression;
        const directLog = ts.isPropertyAccessExpression(access) && access.name.text === 'log';
        const indexedLog = ts.isElementAccessExpression(access) && access.argumentExpression &&
          ts.isStringLiteral(access.argumentExpression) && access.argumentExpression.text === 'log';
        if ((directLog || indexedLog) && ts.isIdentifier(access.expression) && access.expression.text === 'console') mark('log', access);
      }
      ts.forEachChild(node, visit);
    }
    visit(file);
  }
  return { findings, checked, missing, missingTypes };
}

export async function checkTeamRules(rules, answer, profile) {
  const { blocks, incomplete } = extractBlocks(answer);
  const keys = rules.map(rule => RULES[rule.trim().toLowerCase().replace(/[.!。]+$/, '').trim()]);
  const language = profile.language.toLowerCase();
  const framework = (profile.framework || '').toLowerCase();
  const syntaxNeeded = keys.some(key => key === 'any' || key === 'var' || key === 'log');
  const syntax = syntaxNeeded && blocks.length ? codeFindings(await import('typescript'), blocks, language, framework) : null;
  return rules.map((rule, index) => {
    const key = keys[index];
    const result = (status, reason) => ({ rule, status, reason });
    if (!Object.hasOwn(LABELS, key)) {
      return result(needsReview, '이 규칙은 자동 검사 기준이 없습니다. 팀 기준과 붙여넣은 코드를 직접 대조해 주세요.');
    }
    if (!answer.trim() || !blocks.length) return result(needsReview, '확인할 코드가 없습니다.');
    if (key === 'tab') {
      for (const block of blocks) {
        const line = block.text.split(/\r?\n/).findIndex(value => /^[ \t]*\t/.test(value));
        if (line !== -1) return result('violation', `붙여넣은 내용 ${block.start + line}행에 탭 들여쓰기가 있습니다.`);
      }
    } else {
      const line = syntax?.findings[key];
      if (line !== undefined) return result('violation', `붙여넣은 내용 ${line}행에서 ${LABELS[key]}을(를) 찾았습니다.`);
      if (!syntax?.checked[key] || syntax.missing || (key === 'any' && syntax.missingTypes)) {
        return result(needsReview, '일부 코드를 이 규칙으로 해석할 수 없습니다. 지원되는 JS/TS 코드와 파일 범위를 확인해 주세요.');
      }
    }
    if (incomplete) return result(needsReview, '닫히지 않은 코드 블록이 있어 전체를 판정할 수 없습니다.');
    return result('compliant', `검사한 코드에서 ${LABELS[key]}이(가) 발견되지 않았습니다.`);
  });
}
