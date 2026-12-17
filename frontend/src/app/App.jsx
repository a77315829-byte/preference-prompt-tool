import { AnimatePresence, motion } from 'motion/react';
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { clearAccountDrafts, moveAnonymousDrafts } from '../shared/draftCache';
import ComparisonSection from '../features/comparison/ComparisonSection';
import ScrollStory from '../features/landing/ScrollStory';
import PromptPolishSection from '../features/polish/PromptPolishSection';
import PromptWorkspaceSection from '../features/prompt-workspace/PromptWorkspaceSection';
import TeamsSection from '../features/teams/TeamsSection';
import TemplateLibrarySection from '../features/templates/TemplateLibrarySection';
import AccountSection from '../shared/auth/AccountSection';
import AuthSection from '../shared/auth/AuthSection';
import { fetchMe, logout } from '../shared/auth/authApi';
import { flowOfDomain } from '../shared/domainLabels';
import './App.css';
import '../features/landing/landing.css';
import '../features/comparison/comparison.css';

const PreferencesSection = lazy(() => import('../features/preferences/PreferencesSection'));
const CodingInstructionsSection = lazy(() => import('../features/coding-instructions/CodingInstructionsSection'));
const HandoffsSection = lazy(() => import('../features/handoffs/HandoffsSection'));
const PersonalSpace = lazy(() => import('../features/space/PersonalSpace'));

function App() {
  const [initialInvite] = useState(() => new URLSearchParams(window.location.search).get('team') || '');
  const [handoffId, setHandoffId] = useState(() => new URLSearchParams(window.location.search).get('handoff') || '');
  const [handoffDraft, setHandoffDraft] = useState(null);
  const [selectedCategory, setSelectedCategory] = useState('summary');
  const [activeFlow, setActiveFlow] = useState(handoffId ? 'handoffs' : initialInvite ? 'teams' :
    new URLSearchParams(window.location.search).get('view') === 'space' ? 'space' : 'category');
  const [teamStartDomain, setTeamStartDomain] = useState('coding');
  const [sceneRequest, setSceneRequest] = useState({ index: 0, sequence: 0 });
  // 템플릿 라이브러리에서 "내 방식으로 바꾸기"로 들어왔을 때의 템플릿.
  const [template, setTemplate] = useState(null);
  // 로그인 화면으로 잠시 이동해도 진행 중인 비교와 결과를 잃지 않는다.
  const [comparisonDraft, setComparisonDraft] = useState(null);
  // 팀 프롬프트 화면에서 "비교하고 내 선택 더하기"로 들어왔을 때 팀 칸에 미리 채울 코드.
  const [teamCodeDraft, setTeamCodeDraft] = useState('');
  const [teamNameDraft, setTeamNameDraft] = useState('');
  const [preferenceId, setPreferenceId] = useState('');
  const [templateCategory, setTemplateCategory] = useState('전체');
  const [codingProfileDraft, setCodingProfileDraft] = useState(null);
  const [codingWorkTeamCode, setCodingWorkTeamCode] = useState('');
  const consumeCodingProfile = useCallback(() => setCodingProfileDraft(null), []);
  const consumeHandoffDraft = useCallback(() => setHandoffDraft(null), []);
  const handleDraftChange = useCallback((draft) => {
    setComparisonDraft(draft ? { domainKey: activeFlow, ...draft } : null);
  }, [activeFlow]);
  // 로그인 상태. undefined = 아직 모름, null = 로그인 안 함. 세션은 HttpOnly 쿠키라
  // 화면은 서버에 물어서만 안다.
  const [user, setUser] = useState(undefined);
  const [signupOpen, setSignupOpen] = useState(true);
  // 로그인 화면으로 오기 전 흐름. 로그인이 끝나면 거기로 돌아간다.
  const [returnFlow, setReturnFlow] = useState('category');
  const [authReason, setAuthReason] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const [draftGeneration, setDraftGeneration] = useState(0);
  const comparisonAccount = useRef(undefined);
  useEffect(() => {
    const previous = comparisonAccount.current;
    comparisonAccount.current = user?.id;
    // Guest -> login is an explicit server-side promotion; preserve the entered
    // save title too. Account switches must discard the old component and draft.
    if (previous != null && previous !== user?.id) {
      setComparisonDraft(null);
      setDraftGeneration(value => value + 1);
    }
  }, [user?.id]);
  const navigationRisk = useRef('');
  const setNavigationRisk = useCallback(message => { navigationRisk.current = message; }, []);
  const handleLogin = next => { if (!user) moveAnonymousDrafts(next); setUser(next); };

  useEffect(() => {
    fetchMe()
      .then((data) => { setUser(data.user); setSignupOpen(data.signupOpen !== false); })
      .catch(() => setUser(null));
  }, []);

  // 작업 공간에서 로그인을 누르면 화면을 옮기지 않고 그 안에 로그인 칸을 연다 -
  // 옮기면 작성 중인 프로젝트가 사라진다. 값이 바뀔 때마다 한 번 연다.
  const [workspaceLoginRequest, setWorkspaceLoginRequest] = useState(0);

  const requestLogin = (reason = '') => {
    if (activeFlow === 'workspace') {
      setWorkspaceLoginRequest((n) => n + 1);
      return;
    }
    setReturnFlow(activeFlow === 'login' ? 'category' : activeFlow);
    setAuthReason(reason);
    setActiveFlow('login');
  };

  const clearAccountState = () => {
    clearAccountDrafts(user);
    try { window.localStorage.removeItem('ppt-recent-teams'); } catch { /* Storage may be disabled. */ }
    setDraftGeneration(value => value + 1);
    setComparisonDraft(null); setCodingProfileDraft(null); setHandoffDraft(null); setHandoffId('');
    setTeamCodeDraft(''); setTeamNameDraft(''); setPreferenceId(''); setCodingWorkTeamCode('');
    setUser(null);
    setActiveFlow('category');
  };

  const handleLogout = async () => {
    if (!window.confirm('로그아웃하면 이 계정의 임시 초안은 이 탭에서 지워집니다. 로그아웃할까요?')) return;
    clearAccountDrafts(user);
    try { await logout(); } catch { /* 이미 끊긴 세션이어도 화면은 로그아웃 상태로 */ }
    clearAccountState();
  };

  const requestScene = (scene) => {
    setMenuOpen(false);
    setTemplate(null);
    setComparisonDraft(null);
    setTeamCodeDraft('');
    setActiveFlow('category');
    setSceneRequest(({ sequence }) => ({ index: scene, sequence: sequence + 1 }));
  };

  const handleCategoryContinue = () => {
    if (selectedCategory === 'minutes') { openSpace(); return; }
    if (selectedCategory === 'teamWork') { openHandoffs(); return; }
    setTemplate(null);
    setComparisonDraft(null);
    setTeamCodeDraft('');
    if (selectedCategory === 'coding') openCodingInstructions();
    else if (selectedCategory === 'review') setActiveFlow('review');
    else if (selectedCategory === 'email') setActiveFlow('email');
    else if (selectedCategory === 'summaryKo') setActiveFlow('summarization_ko');
    else if (selectedCategory === 'summaryHybrid') setActiveFlow('summarization_hybrid');
    else if (selectedCategory === 'macsumEval') setActiveFlow('macsum_eval_agent');
    else setActiveFlow('summarization');
  };

  const handleComparisonBack = () => {
    setTemplate(null);
    setComparisonDraft(null);
    requestScene(0);
  };

  // 템플릿의 도메인 이름이 곧 비교 화면의 흐름 이름이다.
  const handlePersonalizeTemplate = (picked) => {
    setTemplate(picked);
    setComparisonDraft(null);
    setTeamCodeDraft('');
    setActiveFlow(picked.domain);
  };

  const openTeams = () => { setTeamStartDomain('coding'); setMenuOpen(false); setActiveFlow('teams'); };
  const openSpace = () => { window.location.assign('?view=space'); };
  const openTemplates = (category = '전체') => { setTemplateCategory(category); setMenuOpen(false); setActiveFlow('templates'); };
  const openLibrary = (id = '') => { setPreferenceId(id); setMenuOpen(false); setActiveFlow('preferences'); };
  const openHandoffs = (draft = null) => { setHandoffId(''); setHandoffDraft(draft); setMenuOpen(false); setActiveFlow('handoffs'); };
  const openCodingInstructions = (profile = null, teamCode = '') => {
    setCodingWorkTeamCode(teamCode);
    setCodingProfileDraft(profile); setTemplate(null); setComparisonDraft(null); setTeamCodeDraft(''); setTeamNameDraft('');
    setActiveFlow('coding-instructions');
  };
  const compareForMyself = (domainKey) => {
    setTemplate(null); setComparisonDraft(null); setTeamCodeDraft(''); setTeamNameDraft('');
    setActiveFlow(domainKey);
  };
  const showTeam = (team) => {
    setTeamCodeDraft(team.code);
    setTeamNameDraft(team.name || team.code);
    openTeams();
  };

  const compareForTeam = (domainKey, code, name = '', teamProfile = null) => {
    if (domainKey === 'coding_profile') {
      openCodingInstructions(teamProfile ? { ...teamProfile, extra: '', preferences:
        Object.fromEntries(Object.keys(teamProfile.preferences).map(key => [key, null])) } : null, code);
      return;
    }
    setTemplate(null);
    setComparisonDraft(null);
    setTeamCodeDraft(code);
    setTeamNameDraft(name || code);
    setActiveFlow(flowOfDomain(domainKey));
  };

  return (
    <main className={`site-shell ${activeFlow !== 'category' ? 'is-flow-open' : ''}`}>
      <nav className="site-nav" aria-label="주요 메뉴" onClickCapture={event => {
        if (event.target.closest('button') && navigationRisk.current && !window.confirm(navigationRisk.current)) {
          event.preventDefault(); event.stopPropagation();
        }
      }}>
        <button className="brand-mark" type="button" onClick={() => requestScene(0)}>
          Preference Prompt<span aria-hidden="true">·</span>
        </button>

        <button className="nav-menu-button" type="button" aria-expanded={menuOpen}
          aria-controls="site-nav-links" onClick={() => setMenuOpen((open) => !open)}>
          {menuOpen ? '닫기' : '메뉴'}
        </button>
        <div className={`nav-links ${menuOpen ? 'is-open' : ''}`} id="site-nav-links" aria-label="페이지 이동">
          <button type="button" onClick={() => requestScene(0)}>시작하기</button>
          <button type="button" onClick={() => openLibrary()}>내 선호 보관함</button>
          <button type="button" onClick={() => openTemplates()}>템플릿</button>
          <button type="button" onClick={openTeams}>팀 기준 맞추기</button>
        </div>

        {user ? (
          <span className="nav-user">
            <button type="button" className="nav-account" title="내 계정" onClick={() => {
              setReturnFlow(activeFlow === 'account' ? 'category' : activeFlow);
              setActiveFlow('account');
            }}>{user.username}</button>
            <button type="button" onClick={handleLogout}>로그아웃</button>
          </span>
        ) : user === null && (
          <button className="nav-login" type="button" onClick={() => requestLogin()}>로그인</button>
        )}
        <button className={user ? 'nav-button nav-space' : 'nav-button'} type="button" onClick={user ? openSpace : () => requestScene(0)}>
          {user ? '내 공간' : '바로 시작'}
        </button>
      </nav>

      <AnimatePresence mode="wait" initial={false}>
        {activeFlow === 'space' && user !== undefined && (
          <div key="space" className="flow-view">
            {user ? <Suspense fallback={<p className="comparison-section">내 공간을 여는 중…</p>}>
              <PersonalSpace key={user.id} user={user} reportRisk={setNavigationRisk} onTeams={() => {
                if (navigationRisk.current && !window.confirm(navigationRisk.current)) return;
                setTeamCodeDraft(''); setTeamStartDomain('summarization_ko'); setActiveFlow('teams');
              }} />
            </Suspense> : <AuthSection signupOpen={signupOpen} reason="로그인하면 내 공간의 페이지와 회의록을 열 수 있습니다."
              onBack={handleComparisonBack} onDone={handleLogin} />}
          </div>
        )}
        {activeFlow === 'category' && (
          <motion.div
            className="flow-view"
            key="category"
            initial={{ opacity: 0, scale: 1.02 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.985 }}
            transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}
          >
            <ScrollStory
              selectedCategory={selectedCategory}
              onSelectCategory={setSelectedCategory}
              onContinue={handleCategoryContinue}
              onReactComparison={() => compareForMyself('coding')}
              sceneRequest={sceneRequest}
              onOpenTeams={openTeams}
              onOpenLibrary={() => openLibrary()}
            />
          </motion.div>
        )}

        {activeFlow === 'coding-instructions' && (
          <motion.div className="flow-view" key="coding-instructions" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            <Suspense fallback={<p className="comparison-section" role="status">코딩 지침 설정을 여는 중…</p>}>
              {user !== undefined && <CodingInstructionsSection key={draftGeneration} user={user} signupOpen={signupOpen} onLogin={handleLogin} onOpenLibrary={openLibrary} onOpenTeam={showTeam}
                initialProfile={codingProfileDraft} initialTeamCode={codingWorkTeamCode} onConsumeInitial={consumeCodingProfile} onBack={handleComparisonBack} onReactComparison={() => compareForMyself('coding')} />
              }
            </Suspense>
          </motion.div>
        )}

        {['coding', 'review', 'email', 'summarization', 'summarization_ko', 'summarization_hybrid', 'macsum_eval_agent'].includes(activeFlow) && (
          <motion.div
            className="flow-view"
            key={activeFlow}
            initial={{ opacity: 0, y: 34, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -24, scale: 0.99 }}
            transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
          >
            <ComparisonSection key={`${activeFlow}:${draftGeneration}`} onBack={teamCodeDraft ? openTeams : handleComparisonBack} domainKey={activeFlow}
              onSwitchDomain={(domain) => { setComparisonDraft(null); setActiveFlow(domain); }}
              template={template} initialDraft={comparisonDraft?.domainKey === activeFlow ? comparisonDraft : null}
              onDraftChange={handleDraftChange} teamCode={teamCodeDraft} teamName={teamNameDraft} onOpenTeam={showTeam}
              onRequestLogin={() => requestLogin('로그인하면 내 계정으로 팀을 만들고 팀원을 초대할 수 있어요.')}
              user={user} signupOpen={signupOpen} onLogin={setUser} onOpenLibrary={openLibrary} onCreateCoding={openCodingInstructions} />
          </motion.div>
        )}

        {activeFlow === 'templates' && (
          <motion.div className="flow-view" key="templates" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <TemplateLibrarySection key={templateCategory} initialCategory={templateCategory} onBack={handleComparisonBack} onPersonalize={handlePersonalizeTemplate}
              onWorkspace={() => setActiveFlow('workspace')} />
          </motion.div>
        )}

        {activeFlow === 'preferences' && (
          <motion.div className="flow-view" key="preferences" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            <Suspense fallback={<p className="comparison-section" role="status">내 선호 보관함을 여는 중…</p>}>
              <PreferencesSection key={user?.id || 'anonymous'} user={user} signupOpen={signupOpen} onLogin={setUser}
                initialId={preferenceId} onBack={handleComparisonBack} onStartComparison={compareForMyself} onCreateCoding={openCodingInstructions} onHandoff={openHandoffs} />
            </Suspense>
          </motion.div>
        )}

        {activeFlow === 'handoffs' && (
          <motion.div className="flow-view" key="handoffs" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            <Suspense fallback={<p className="comparison-section" role="status">작업 인수인계를 여는 중…</p>}>
              {user !== undefined && <HandoffsSection key={draftGeneration} user={user} signupOpen={signupOpen} onLogin={handleLogin} onBack={handleComparisonBack}
                onNavigationRisk={setNavigationRisk} onConsumeInitial={consumeHandoffDraft} initialId={handoffId} initialDraft={handoffDraft} />}
            </Suspense>
          </motion.div>
        )}

        {activeFlow === 'polish' && (
          <motion.div className="flow-view" key="polish" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <PromptPolishSection onBack={handleComparisonBack} />
          </motion.div>
        )}

        {activeFlow === 'account' && user && (
          <motion.div className="flow-view" key="account" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <AccountSection user={user} onBack={() => setActiveFlow(returnFlow)} onOpenSpace={openSpace} onOpenTeams={openTeams} onOpenLibrary={() => openLibrary()}
              onDeleted={clearAccountState} />
          </motion.div>
        )}

        {activeFlow === 'teams' && (
          <motion.div className="flow-view" key="teams" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <TeamsSection key={user?.id || 'anonymous'} user={user} onBack={handleComparisonBack} initialDomain={teamStartDomain}
              onLogin={() => requestLogin('새 팀을 만들거나 비공개 팀에 참여하려면 로그인해 주세요.')}
              onCompare={compareForTeam} initialInvite={teamCodeDraft || initialInvite} />
          </motion.div>
        )}

        {activeFlow === 'login' && (
          <motion.div className="flow-view" key="login" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <AuthSection signupOpen={signupOpen} reason={authReason}
              onBack={() => setActiveFlow(returnFlow)}
              onDone={(nextUser) => {
                handleLogin(nextUser);
                if (returnFlow === 'category') {
                  window.history.replaceState(null, '', '?view=space'); setActiveFlow('space');
                } else setActiveFlow(returnFlow);
              }} />
          </motion.div>
        )}

        {activeFlow === 'workspace' && (
          <motion.div className="flow-view" key="workspace" initial={{ opacity: 0, y: 34, scale: 0.99 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -24, scale: 0.99 }} transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}>
            <PromptWorkspaceSection onBack={handleComparisonBack} user={user} signupOpen={signupOpen}
              onLogin={setUser} loginRequest={workspaceLoginRequest} />
          </motion.div>
        )}

        {activeFlow === 'summary' && (
          <motion.div
            className="flow-view"
            key="summary"
            initial={{ opacity: 0, y: 34, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -24, scale: 0.99 }}
            transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
          >
            <section className="summary-notice" id="summary-notice" aria-labelledby="summary-notice-title">
              <div className="summary-notice-inner">
                <p className="section-kicker">DOCUMENT SUMMARY</p>
                <h2 id="summary-notice-title">문서 요약 기능도 준비되어 있습니다.</h2>
                <p>
                  기존 문서 요약 엔진과 Streamlit 화면은 그대로 보존되어 있습니다. React UI에서도
                  영어·한국어 문서 원문을 넣고 요약 결과를 비교해 원하는 길이와 표현 방식을 고를 수 있습니다.
                </p>
                <button className="prompt-reset-button" type="button" onClick={() => setActiveFlow('category')}>
                  카테고리로 돌아가기
                </button>
              </div>
            </section>
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  );
}

export default App;
