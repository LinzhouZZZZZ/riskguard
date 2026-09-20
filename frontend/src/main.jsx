import {SessionContext,useSession,roleLabel,UserManagement,CaseWorkflow,Backtesting,FxRates,Governance,IntegrationSettings} from './Operations';
import {t, locale, localize, getLanguage, setLanguage} from './i18n';
import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { History as HistoryIcon, ShieldCheck, LayoutDashboard, Activity, Workflow, BriefcaseBusiness, ScrollText, Search, ChevronRight, ChevronLeft, ArrowUpRight, ArrowRight, Plus, X, Check, RefreshCw, LogOut, CircleHelp, Bell, Command, SlidersHorizontal, CheckCircle2, ShieldAlert, Fingerprint, Globe2, CreditCard, KeyRound, UserRound, Tag, LockKeyhole, Clock3, Filter, MoreHorizontal, Layers3, ExternalLink, Zap, Download, AlertTriangle } from 'lucide-react';
import './style.css';
const labels = localize({
  ALLOW: '放行',
  REVIEW: '人工复核',
  BLOCK: '拦截',
  CHALLENGE: '安全验证',
  REQUIRE_MFA: '二次认证',
  LIMIT: '限制操作'
});
const eventNames = localize({
  PAYMENT_CREATED: '支付交易',
  LOGIN_ATTEMPT: '账户登录',
  USER_REGISTERED: '账户注册',
  PAYMENT_FAILED: '支付失败',
  PASSWORD_RESET: '密码重置',
  COUPON_CLAIMED: '优惠券领取'
});
const icons = {
  PAYMENT_CREATED: CreditCard,
  LOGIN_ATTEMPT: KeyRound,
  USER_REGISTERED: UserRound,
  PAYMENT_FAILED: CreditCard,
  PASSWORD_RESET: LockKeyhole,
  COUPON_CLAIMED: Tag
};
const featureNames = localize({
  transaction_amount: '交易金额',
  transaction_currency: '交易币种',
  transaction_amount_base: '基准币种金额',
  base_currency: '基准币种',
  fx_rate: '事件时点汇率',
  fx_rate_as_of: '汇率生效时间',
  fx_rate_source: '汇率来源',
  fx_conversion_status: '汇率换算状态',
  account_age_days: '账户年龄（天）',
  transaction_count_10m: '10 分钟支付次数',
  transaction_count_24h: '24 小时支付次数',
  customer_30d_average_amount: '30 天平均金额',
  customer_30d_average_amount_base: '30 天平均金额（基准币种）',
  failed_payment_count_24h: '24 小时支付失败次数',
  failed_login_count_10m: '10 分钟登录失败次数',
  device_account_count: '设备关联账户数',
  is_new_device: '新设备',
  ip_country_match: '地区一致',
  customer_blacklisted: '客户黑名单',
  device_blacklisted: '设备黑名单',
  ip_blacklisted: 'IP 黑名单',
  registration_count_ip_1h: '1 小时同 IP 注册数',
  coupon_claim_count_24h: '24 小时领券次数'
});
const ruleNames = localize({
  FX001: '汇率缺失或过期',
  R001: '高额支付',
  R002: '交易金额异常增长',
  R003: '短时高频支付',
  R004: '新设备高额支付',
  R005: '交易地区不一致',
  L001: '连续登录失败',
  L003: '新设备异地登录',
  G001: '同 IP 高频注册',
  C001: '高频优惠券领取',
  F001: '连续支付失败',
  P001: '新设备重置密码'
});
const navs = localize([['overview', '风险概览', LayoutDashboard], ['events', '事件中心', Activity], ['strategies', '策略管理', Workflow], ['fx', '汇率管理', Globe2], ['cases', '案件工作台', BriefcaseBusiness], ['backtests', '历史回测', HistoryIcon], ['governance','效果与交付',ShieldCheck], ['integrations','接入配置',KeyRound], ['users', '团队与权限', UserRound], ['audit', '审计日志', ScrollText]]);
const statusNames = localize({
  OPEN: '待处理', ASSIGNED:'已分配', IN_REVIEW:'调查中', ESCALATED:'已升级',
  RESOLVED: '已结案',
  ACTIVE: '运行中',
  DRAFT: '草稿',
  DISABLED: '已停用',
  TESTING: '测试中',
  ARCHIVED: '已归档', APPROVAL_PENDING:'待审批', APPROVED:'已批准',
  PENDING:'待交付', DELIVERED:'已交付', FAILED:'交付失败', DEAD:'已进入死信'
});
const resolutionNames = localize({
  FALSE_POSITIVE: '误报 · 正常行为',
  CONFIRMED_FRAUD: '确认欺诈',
  APPROVED: '审核通过',
  BLOCKED: '确认拦截'
});
const num = n => new Intl.NumberFormat(locale()).format(n || 0);
const date = s => new Date(s).toLocaleString(locale(), {
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false
});
const money = (v, c) => v == null ? '—' : `${c || ''} ${Number(v).toLocaleString(locale(), {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
})}`;
function rname(r) {
  return ruleNames[r.key || r.rule] || (r.key || r.rule).replace(/.*_customer_deny/, t("客户黑名单拦截")).replace(/.*_device_deny/, t("设备黑名单拦截")).replace(/.*_ip_deny/, t("IP 黑名单拦截"));
}
async function api(path, options = {}) {
  const res = await fetch('/api' + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers
    }
  });
  if (!res.ok) {
    let body;
    try {
      body = await res.json();
    } catch {}
    ;
    const error = new Error(typeof body?.detail === 'string' ? t(body.detail) : body?.detail?.map?.(x => x.msg).join('；') || t("请求失败 ({0})", res.status));
    error.status = res.status;
    throw error;
  }
  return res.json();
}
function Badge({
  value
}) {
  return <span className={'badge ' + value}><i />{labels[value] || statusNames[value] || value}</span>;
}
function Empty({
  text = t("暂无符合条件的数据")
}) {
  return <div className="empty"><Layers3 size={30} /><strong>{text}</strong><span>{t("调整筛选条件，或提交一条测试事件。")}</span></div>;
}
function Pager({
  page,
  total,
  size,
  onChange
}) {
  return <div className="pager"><span>{t("共 {0} 条记录 · 每页 {1} 条",num(total),size)}</span><div><button disabled={!page} onClick={() => onChange(page - 1)} aria-label={t("上一页")}><ChevronLeft size={16} /></button><span>{page + 1} / {Math.max(1, Math.ceil(total / size))}</span><button disabled={(page + 1) * size >= total} onClick={() => onChange(page + 1)} aria-label={t("下一页")}><ChevronRight size={16} /></button></div></div>;
}
function useDialog(onClose) {
  useEffect(() => {
    const previous = document.activeElement,
      old = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const dialog = document.querySelector('[role="dialog"]');
    const focusables = () => [...(dialog?.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex="0"]') || [])].filter(el => el.getClientRects().length);
    focusables()[0]?.focus();
    const handle = e => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
      if (e.key === 'Tab') {
        const items = focusables(),
          first = items[0],
          last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener('keydown', handle);
    return () => {
      document.body.style.overflow = old;
      document.removeEventListener('keydown', handle);
      previous?.focus();
    };
  }, []);
}
function Modal({
  title,
  sub,
  onClose,
  children,
  wide = false
}) {
  useDialog(onClose);
  return <div className="overlay" onMouseDown={e => e.target === e.currentTarget && onClose()}><section role="dialog" aria-modal="true" aria-label={title} className={'modal ' + (wide ? 'wide' : '')}><header><div><h2>{title}</h2><p>{sub}</p></div><button className="iconbtn" onClick={onClose} aria-label={t("关闭")}><X size={20} /></button></header>{children}</section></div>;
}
function Condition({
  node
}) {
  if (node.all || node.any) return <span>{(node.all || node.any).map((x, i) => <React.Fragment key={i}>{i > 0 && <b className="operator"> {node.all ? t("且") : t("或")} </b>}<Condition node={x} /></React.Fragment>)}</span>;
  const v = typeof node.value === 'object' && !Array.isArray(node.value) ? `${featureNames[node.value.feature]} × ${node.value.multiplier || 1}` : typeof node.value === 'boolean' ? node.value ? t("是") : t("否") : Array.isArray(node.value) ? node.value.join(' / ') : String(node.value);
  return <span>{featureNames[node.feature] || node.feature} <b className="operator">{node.op}</b> <strong>{v}</strong></span>;
}
function LanguagePicker(){return <label className="language-picker"><Globe2 size={15}/><select aria-label="Language / 语言 / Langue" value={getLanguage()} onChange={e=>setLanguage(e.target.value)}><option value="zh">中文</option><option value="en">English</option><option value="fr">Français</option></select></label>}
function Login({
  onLogin
}) {
  const [username,setUsername]=useState('admin'), [password,setPassword]=useState(''),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  return <div className="login"><div className="login-language"><LanguagePicker/></div><div className="login-art"><div className="brand"><span className="brand-icon"><ShieldCheck /></span>RiskGuard<span className="edition">SME</span></div><div className="login-copy"><span className="eyebrow">RISK OPERATIONS, CONNECTED.</span><h1>{t("每一次决策，")}<br />{t("都有据可循。")}</h1><p>{t("连接业务事件、风险策略与人工调查。")}<br />{t("让复杂的风险判断，成为清晰的行动。")}</p><div className="login-flow"><Activity /><i /><Workflow /><i /><ShieldCheck /></div></div><small>RiskGuard · SME Risk Control Platform</small></div><form onSubmit={async e => {
      e.preventDefault();
      setBusy(true);
      try {
        await api('/console/session', {
          method: 'POST',
          body: JSON.stringify({
            username, password
          })
        });
        onLogin();
      } catch (e) {
        setError(e.message);
      } finally {
        setBusy(false);
      }
    }}><span className="eyebrow">WORKSPACE ACCESS</span><h2>{t("进入风险工作台")}</h2><p>{t("使用个人账号登录，所有操作记录到具体成员。")}</p><label>{t("用户名")}<input autoFocus value={username} onChange={e=>setUsername(e.target.value)} required autoComplete="username" /></label><label>{t("密码")}<input type="password" value={password} onChange={e=>setPassword(e.target.value)} required autoComplete="current-password" /></label>{error && <div className="error">{error}</div>}<button className="primary" disabled={busy}>{busy ? t("正在连接…") : t("进入工作台")}<ArrowRight size={17} /></button><small>{t("首次登录：管理员凭据位于项目 .env 文件")}<br />{t("会话有效期 8 小时，管理员可随时撤销。")}</small></form></div>;
}
function App() {
  const [language,setCurrentLanguage]=useState(getLanguage());
  useEffect(()=>{const handle=()=>setCurrentLanguage(getLanguage());window.addEventListener('riskguard-language',handle);return()=>window.removeEventListener('riskguard-language',handle)},[]);
  const [authenticated, setAuthenticated] = useState(null),
    [me,setMe]=useState(null), [team,setTeam]=useState([]),
    [page, setPage] = useState('overview'),
    [overview, setOverview] = useState(null),
    [recent, setRecent] = useState([]),
    [strategies, setStrategies] = useState([]),
    [features, setFeatures] = useState([]),
    [refresh, setRefresh] = useState(0),
    [error, setError] = useState(''),
    [toast, setToast] = useState(''),
    [modal, setModal] = useState(null),
    [drawer, setDrawer] = useState(null),
    [loadingDetail, setLoadingDetail] = useState(false),
    [globalQuery, setGlobalQuery] = useState('');
  const reload = () => setRefresh(v => v + 1);
  useEffect(() => {
    if (!authenticated) return;
    const timer = setInterval(reload, 30000);
    return () => clearInterval(timer);
  }, [authenticated]);
  const notify = text => {
    setToast(text);
    setTimeout(() => setToast(''), 4000);
  };
  useEffect(() => {
    let alive = true;
    Promise.all([api('/console/overview'), api('/console/events?limit=6'), api('/console/strategies'), api('/features'),api('/me'),api('/team')]).then(([o, e, s, f, m, members]) => {
      if (!alive) return;
      setMe(m);setTeam(members);setOverview(o);
      setRecent(e.items);
      setStrategies(s);
      setFeatures(f);
      setAuthenticated(true);
      setError('');
    }).catch(e => {
      if (!alive) return;
      if (e.status === 401) {setAuthenticated(false);setDrawer(null);setModal(null);setPage('overview')}else setError(e.message);
    });
    return () => {
      alive = false;
    };
  }, [refresh]);
  useEffect(() => {
    const h = e => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        document.getElementById('global-search')?.focus();
      }
    };
    document.addEventListener('keydown', h);
    return () => document.removeEventListener('keydown', h);
  }, []);
  async function openEvent(id, caseId) {
    setLoadingDetail(true);
    try {
      const data = caseId ? await api('/cases/' + caseId) : await api('/events/' + encodeURIComponent(id));
      if (caseId) {
        const ev = await api('/events/' + encodeURIComponent(data.decision.event_id));
        setDrawer({
          ...ev,
          case: data.case, history:data.history
        });
      } else {
        let c = null;
        if (data.decision.case_id) c = await api('/cases/' + data.decision.case_id);
        setDrawer({
          ...data,
          case: c?.case, history:c?.history||[]
        });
      }
    } catch (e) {
      notify(e.message);
    } finally {
      setLoadingDetail(false);
    }
  }
  if (authenticated === false) return <Login onLogin={reload} />;
  if (!overview || !me) return <div className="boot"><ShieldCheck size={40} /><h2>RiskGuard</h2><p>{error || t("正在连接风险工作台…")}</p>{error && <button onClick={reload}>{t("重新连接")}</button>}</div>;
  const navigate = p => {
    setPage(p);
    setGlobalQuery('');
  };
  const logout = async () => {
    await api('/console/session', {method:'DELETE'});
    setAuthenticated(false);setPage('overview');setDrawer(null);setModal(null);
  };
  return <SessionContext.Provider value={{me,team}}><div className="shell"><aside className="sidebar"><a className="brand" href="#" onClick={e => {
        e.preventDefault();
        navigate('overview');
      }}><span className="brand-icon"><ShieldCheck size={23} /></span>RiskGuard</a><div className="workspace"><span className="workspace-avatar">{(me.organisation?.name||'R').slice(0,1).toUpperCase()}</span><div><strong>{me.organisation?.name||t("RiskGuard 工作空间")}</strong><small>{t("SME · 本地环境")}</small></div><span className="workspace-dot" /></div><div className="nav-label">{t("工作空间")}</div><nav>{navs.filter(([id])=>!['users','integrations'].includes(id)||me.role==='ADMIN').map(([id, label, Icon]) => <button key={id} aria-label={label} className={page === id ? 'selected' : ''} onClick={() => navigate(id)}><Icon size={19} /><span>{label}</span>{id === 'cases' && overview.pending_cases > 0 && <em>{overview.pending_cases}</em>}</button>)}</nav><div className="sidebar-bottom"><div className="system-card"><div><span className="live-dot" />{t("决策服务已连接")}</div><p>{t("{0} 套策略正在保护业务",overview.active_strategies)}</p><small>{t("更新于")} {new Date(overview.updated_at).toLocaleTimeString(locale(), {
              hour12: false
            })}</small></div><button className="help-link" onClick={() => setModal({
          type: 'help'
        })}><CircleHelp size={18} />{t("工作台使用指南")}<ArrowUpRight size={15} /></button><div className="profile"><span className="avatar">RG</span><div><strong>{me.display_name}</strong><small>{roleLabel(me.role)}</small></div><button className="iconbtn" aria-label={t("退出登录")} title={t("退出登录")} onClick={logout}><LogOut size={16} /></button></div></div></aside>
 <div className="main-shell"><header className="topbar"><div className="breadcrumb">{t("工作空间")}<ChevronRight size={14} /><strong>{navs.find(n => n[0] === page)?.[1]}</strong></div><div className="top-tools"><LanguagePicker/><form className="global-search" onSubmit={e => {
            e.preventDefault();
            setPage('events');
          }}><Search size={16} /><input id="global-search" placeholder={t("搜索事件或客户…")} value={globalQuery} onChange={e => setGlobalQuery(e.target.value)} /><kbd>Ctrl K</kbd></form><span className="environment"><i />{t("本地开发")}</span><button className="iconbtn notification" onClick={() => navigate('cases')} aria-label={t("待处理案件")}><Bell size={19} />{overview.pending_cases > 0 && <i />}</button><button className="secondary top-logout" onClick={logout} aria-label={t("退出登录")}><LogOut size={15}/><span>{t("退出登录")}</span></button></div></header>
 <main><div className="page-heading"><div><div className="eyebrow">RISK OPERATIONS / {page.toUpperCase()}</div><h1>{navs.find(n => n[0] === page)?.[1]}</h1><p>{{
                overview: t("洞察业务风险，让每一次决策都有据可循。"),
                events: t("从业务事件到风险结论，还原每一次决策。"),
                strategies: t("让风控逻辑可配置、可追溯，也可安全回滚。"),
                cases: t("聚合风险证据，完成从发现到处置的闭环。"),
                users:t("让成员各司其职，关键操作可追溯。"), integrations:t("管理当前组织的业务接入密钥和决策交付地址。"), fx:t("管理事件时点汇率，让不同币种使用同一风险口径。"), governance:t("用确认标签衡量效果，并跟踪每一条业务决策的交付。"), backtests:t("上线之前，先用历史证据检验策略变化。"), audit: t("关键操作完整留痕，让策略和处置有迹可查。")
              }[page]}</p></div><div className="heading-actions"><button className="secondary" onClick={reload}><RefreshCw size={15} />{t("刷新")}</button><button className="primary" onClick={() => setModal({
              type: 'event'
            })}><Plus size={17} />{t("提交测试事件")}</button></div></div>
 {error && <div className="error">{error}<button onClick={reload}>{t("重试")}</button></div>}
 {page === 'overview' && <><div className="context-strip"><span><span className="live-dot" />{t("实时连接 PostgreSQL")}</span><span>{t("本地演示工作空间 · 示例数据已标记")}</span><span>{t("指标范围：全部记录")}<span className="separator">/</span>{t("趋势：近 7 天（UTC）")}</span></div><div className="metrics">{[[t("累计决策事件"), num(overview.total), t("所有接入业务场景"), Activity, 'purple'], [t("风险拦截率"), `${new Intl.NumberFormat(locale(),{minimumFractionDigits:1,maximumFractionDigits:1}).format(overview.total?(overview.counts.BLOCK||0)/overview.total*100:0)}%`, t("{0} 次风险已拦截", num(overview.counts.BLOCK)), ShieldCheck, 'green'], [t("待处理案件"), num(overview.pending_cases), t("需要人工关注与调查"), BriefcaseBusiness, 'orange'], [t("运行中策略"), String(overview.active_strategies), t("覆盖支付、账户与营销场景"), Workflow, 'blue']].map(([label, value, sub, Icon, color], i) => <button className="metric" key={label} onClick={() => navigate(['events', 'events', 'cases', 'strategies'][i])}><div><span>{label}</span><span className={'metric-icon ' + color}><Icon size={18} /></span></div><strong>{value}</strong><p>{i === 2 && <span className="tiny-dot" />}{sub}<ArrowUpRight size={14} /></p></button>)}</div><div className="charts-grid"><section className="panel trend-panel"><div className="panel-heading"><div><h2>{t("事件与风险趋势")}</h2><p>{t("了解业务流量与风险变化")}</p></div><span className="period"><Clock3 size={14} />{t("近 7 天")}</span></div><Trend data={overview.trend} /></section><section className="panel distribution"><div className="panel-heading"><div><h2>{t("决策分布")}</h2><p>{t("每一个事件，都有明确去向")}</p></div><ShieldCheck size={18} className="muted" /></div><Distribution overview={overview} /></section></div><div className="lower-grid"><section className="panel recent"><div className="panel-heading"><div><h2>{t("最新风险事件")}<span className="subtle-tag">LIVE</span></h2><p>{t("业务事件与实时决策结果")}</p></div><button className="text-button" onClick={() => navigate('events')}>{t("全部事件")}<ArrowRight size={15} /></button></div><EventTable items={recent} onOpen={openEvent} compact /></section><section className="attention-card"><div className="attention-icon"><BriefcaseBusiness size={23} /></div><span className="eyebrow">HUMAN IN THE LOOP</span><h2>{t("关键判断，")}<br />{t("留给你的专业。")}</h2><p>{t("还有 {0} 个案件等待调查。查看命中规则与特征证据，完成下一步处置。",overview.pending_cases)}</p><button onClick={() => navigate('cases')}>{t("进入案件工作台")}<ArrowRight size={17} /></button><div className="attention-bottom"><ShieldCheck size={14} />{t("每次处置自动记录审计日志")}</div></section></div></>}
 {page === 'events' && <Events key={globalQuery} query={globalQuery} refresh={refresh} onOpen={openEvent} />}
 {page === 'cases' && <Cases refresh={refresh} onOpen={openEvent} />}
 {page === 'strategies' && <Strategies strategies={strategies} onSelect={s => setModal({
          type: 'strategy',
          strategy: s
        })} />}
 {page==='users'&&me.role==='ADMIN'&&<UserManagement api={api} Modal={Modal} refresh={refresh} onChange={reload}/>}
 {page==='backtests'&&<Backtesting api={api} strategies={strategies} refresh={refresh}/>}
 {page==='fx'&&<FxRates api={api} refresh={refresh}/>}
 {page==='governance'&&<Governance api={api} refresh={refresh}/>}
 {page==='integrations'&&<IntegrationSettings api={api} refresh={refresh}/>}
 {page === 'audit' && <Audit refresh={refresh} />}
 <footer><span><ShieldCheck size={13} />{t("RiskGuard SME · 风险决策与运营平台")}</span><span>{t("可解释决策 · 完整证据 · 审计留痕")}</span></footer></main></div>
 {toast && <div className="toast" role="status"><CheckCircle2 size={18} />{toast}</div>}{loadingDetail && <div className="loading-toast">{t("正在加载决策证据…")}</div>}
 {modal?.type === 'event' && <EventForm onClose={() => setModal(null)} onDone={r => {
      setModal(null);
      reload();
      notify(t("事件已完成决策并保存"));
      openEvent(r.event_id);
    }} />}
 {modal?.type === 'strategy' && <StrategyModal strategy={modal.strategy} features={features} onClose={() => setModal(null)} onDone={msg => {
      setModal(null);
      reload();
      notify(msg);
    }} />}
 {modal?.type === 'help' && <Modal title={t("让风险判断成为清晰的行动")} sub={t("工作台使用指南")} onClose={() => setModal(null)}><div className="modal-body guide">{[['01', t("接入业务事件"), t("点击“提交测试事件”，选择支付、登录等场景。每次提交会真实写入本地数据库，测试事件会带有演示标记。")], ['02', t("理解风险决策"), t("在事件中心点击一行，即可查看特征、命中规则、策略版本和具体比较证据。")], ['03', t("完成案件处置"), t("人工复核事件自动创建案件。填写调查结论与原因后结案，原始决策保持不变。")], ['04', t("迭代风控策略"), t("调整阈值或规则会创建草稿版本。检查后再发布；重新发布历史版本即可回滚。")]].map(([n, h, p]) => <div key={n}><span>{n}</span><section><h3>{h}</h3><p>{p}</p></section></div>)}</div></Modal>}
 {drawer && <DecisionDrawer data={drawer} onClose={() => setDrawer(null)} onResolved={async () => {reload();await openEvent(drawer.event.external_id,drawer.case.id);notify(t('案件已更新'));}} />}
 </div></SessionContext.Provider>;
}
function Trend({
  data
}) {
  const max = Math.max(4, ...data.map(x => x.total));
  const width = 680,
    height = 172;
  const points = key => data.map((d, i) => `${45 + i * 99},${height - d[key] / max * 132}`).join(' ');
  return <div className="trend"><div className="chart-legend"><span><i className="purple-bg" />{t("全部事件")}</span><span><i className="orange-bg" />{t("风险事件（非放行）")}</span></div><svg viewBox="0 0 690 214" role="img" aria-label={t("近7天事件与风险趋势")}><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#7861db" stopOpacity=".17" /><stop offset="100%" stopColor="#7861db" stopOpacity="0" /></linearGradient></defs>{[0, .25, .5, .75, 1].map(n => <g key={n}><line x1="45" y1={height - n * 132} x2="644" y2={height - n * 132} stroke="#eceef2" strokeDasharray="4 5" /><text x="25" y={height - n * 132 + 4} textAnchor="end">{Math.round(max * n)}</text></g>)}<polygon points={`45,${height} ${points('total')} 639,${height}`} fill="url(#area)" /><polyline points={points('total')} fill="none" stroke="#7861db" strokeWidth="2.8" strokeLinejoin="round" /><polyline points={points('risk')} fill="none" stroke="#e4a052" strokeWidth="2.3" strokeLinejoin="round" />{data.map((d, i) => <g key={d.date}><circle cx={45 + i * 99} cy={height - d.total / max * 132} r="4" fill="white" stroke="#7861db" strokeWidth="2"><title>{d.date}{t("：全部")}{d.total}{t("，风险")}{d.risk}</title></circle><text x={45 + i * 99} y="203" textAnchor="middle">{new Date(d.date+'T00:00:00Z').toLocaleDateString(locale(),{month:'2-digit',day:'2-digit',timeZone:'UTC'})}</text></g>)}</svg></div>;
}
function Distribution({
  overview
}) {
  const colors = {
      ALLOW: '#7560d6',
      BLOCK: '#dd777e',
      REVIEW: '#eab46e',
      OTHER: '#b9bfd5'
    },
    counts = overview.counts;
  const parts = [['ALLOW', counts.ALLOW || 0], ['BLOCK', counts.BLOCK || 0], ['REVIEW', counts.REVIEW || 0], ['OTHER', (counts.LIMIT || 0) + (counts.CHALLENGE || 0) + (counts.REQUIRE_MFA || 0)]];
  let offset = 0;
  return <div><div className="donut-wrap"><svg viewBox="0 0 180 180"><circle cx="90" cy="90" r="66" fill="none" stroke="#f0eff5" strokeWidth="20" />{parts.map(([k, n]) => {
          const length = n / (overview.total || 1) * 414.69,
            off = offset;
          offset += length;
          return <circle key={k} cx="90" cy="90" r="66" fill="none" stroke={colors[k]} strokeWidth="20" strokeDasharray={`${Math.max(0, length - 3)} ${414.69 - Math.max(0, length - 3)}`} strokeDashoffset={-off} transform="rotate(-90 90 90)" />;
        })}</svg><div><strong>{num(overview.total)}</strong><span>{t("累计决策")}</span></div></div><div className="distribution-legend">{parts.map(([k, n]) => <div key={k}><span><i style={{
            background: colors[k]
          }} />{labels[k] || t("验证 / 限制")}</span><strong>{n}</strong><small>{new Intl.NumberFormat(locale(),{minimumFractionDigits:1,maximumFractionDigits:1}).format(overview.total?n/overview.total*100:0)}%</small></div>)}</div></div>;
}
function EventTable({
  items,
  onOpen,
  compact = false
}) {
  if (!items.length) return <Empty />;
  return <div className="table-scroll"><table><thead><tr><th>{t("事件 / 客户")}</th><th>{t("业务场景")}</th>{!compact && <th>{t("交易金额")}</th>}<th>{t("风险分")}</th><th>{t("决策结果")}</th><th>{t("发生时间")}</th><th /></tr></thead><tbody>{items.map(e => {
          const Icon = icons[e.event_type] || Activity;
          return <tr key={e.event_id} onClick={() => onOpen(e.event_id)} tabIndex={0} onKeyDown={k => k.key === 'Enter' && onOpen(e.event_id)}><td><div className="event-id">{e.event_id}{e.demo && <span className="demo-tag">{t("演示")}</span>}</div><small>{e.customer_id}</small></td><td><span className="event-kind"><Icon size={15} />{eventNames[e.event_type]}</span></td>{!compact && <td className="numeric">{money(e.amount, e.currency)}</td>}<td><span className={'risk-score ' + (e.score >= 70 ? 'high' : e.score >= 40 ? 'medium' : 'low')}><i />{e.score}<small>/ 100</small></span></td><td><Badge value={e.outcome} /></td><td className="date-cell">{date(e.timestamp)}</td><td><ChevronRight size={15} /></td></tr>;
        })}</tbody></table></div>;
}
function Events({
  query,
  refresh,
  onOpen
}) {
  const [q, setQ] = useState(query),
    [search, setSearch] = useState(query),
    [outcome, setOutcome] = useState(''),
    [type, setType] = useState(''),
    [page, setPage] = useState(0),
    [result, setResult] = useState(null),
    [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    setResult(null);
    api(`/console/events?${new URLSearchParams({
      q: search,
      outcome,
      event_type: type,
      offset: page * 10,
      limit: 10
    })}`).then(r => {
      if (active) {
        setResult(r);
        setError('');
      }
    }).catch(e => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [search, outcome, type, page, refresh]);
  return <section className="panel"><div className="table-toolbar"><form className="input-search" onSubmit={e => {
        e.preventDefault();
        setPage(0);
        setSearch(q);
      }}><Search size={17} /><input aria-label={t("筛选事件或客户")} placeholder={t("搜索事件编号或客户 ID")} value={q} onChange={e => setQ(e.target.value)} /><button>{t("搜索")}</button></form><div><select aria-label={t("业务场景")} value={type} onChange={e => {
          setType(e.target.value);
          setPage(0);
        }}><option value="">{t("全部业务场景")}</option>{Object.entries(eventNames).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select><select aria-label={t("决策结果")} value={outcome} onChange={e => {
          setOutcome(e.target.value);
          setPage(0);
        }}><option value="">{t("全部决策结果")}</option>{Object.entries(labels).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div></div>{error ? <div className="error">{error}</div> : result ? <><EventTable items={result.items} onOpen={onOpen} /><Pager page={page} total={result.total} size={10} onChange={setPage} /></> : <div className="empty">{t("正在读取事件…")}</div>}</section>;
}
function Cases({
  refresh,
  onOpen
}) {
  const {team}=useSession();
  const [mine,setMine]=useState(false);
  const [status, setStatus] = useState('PENDING'),
    [page, setPage] = useState(0),
    [result, setResult] = useState(null),
    [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    api(`/console/cases?mine=${mine}&status=${status}&offset=${page * 10}&limit=10`).then(r => {
      if (active) {
        setResult(r);
        setError('');
      }
    }).catch(e => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [status, mine, page, refresh]);
  return <section className="panel"><div className="table-toolbar"><div className="tabs">{[['PENDING', t("待处理")], ['RESOLVED', t("已结案")], ['', t("全部案件")]].map(([k, n]) => <button className={status === k ? 'active' : ''} key={k} onClick={() => {
          setStatus(k);
          setPage(0);
        }}>{n}</button>)}</div><select aria-label={t("负责人")} value={String(mine)} onChange={e=>{setMine(e.target.value==='true');setPage(0)}}><option value="false">{t("全部负责人")}</option><option value="true">{t("我的案件")}</option></select></div>{error ? <div className="error">{error}</div> : !result ? <div className="empty">{t("正在读取案件…")}</div> : <>{result.items.length ? <div className="table-scroll"><table><thead><tr><th>{t("关联事件")}</th><th>{t("客户")}</th><th>{t("风险分")}</th><th>{t("案件状态")}</th><th>{t("负责人")}</th><th>{t("调查结论")}</th><th>{t("创建时间")}</th><th /></tr></thead><tbody>{result.items.map(c => <tr key={c.id} onClick={() => onOpen(c.event_id, c.id)} tabIndex={0} onKeyDown={e => e.key === 'Enter' && onOpen(c.event_id, c.id)}><td><div className="event-id">{c.event_id}{c.demo && <span className="demo-tag">{t("演示")}</span>}</div><small>{eventNames[c.event_type]}</small></td><td>{c.customer_id}</td><td><span className="risk-score medium"><i />{c.score}</span></td><td><Badge value={c.status} /></td><td>{team.find(u=>u.id===c.assigned_to)?.display_name||c.assigned_to||t("未分配")}</td><td>{resolutionNames[c.resolution] || t("等待调查")}</td><td className="date-cell">{date(c.created_at)}</td><td><ChevronRight size={16} /></td></tr>)}</tbody></table></div> : <Empty text={t("当前没有待处理的案件")} />}<Pager page={page} total={result.total} size={10} onChange={setPage} /></>}</section>;
}
function Strategies({
  strategies,
  onSelect
}) {
  const [filter, setFilter] = useState('ACTIVE');
  const rows = strategies.filter(s => !filter || s.status === filter);
  return <><div className="strategy-intro"><span><Layers3 size={17} />{t("策略按版本发布，历史决策始终保留原始规则证据。")}</span><div className="tabs">{[['ACTIVE', t("运行中")], ['DRAFT', t("草稿")], ['APPROVAL_PENDING',t("待审批")], ['APPROVED',t("已批准")], ['', t("全部版本")]].map(([k, v]) => <button key={k} className={filter === k ? 'active' : ''} onClick={() => setFilter(k)}>{v}</button>)}</div></div><div className="strategy-grid">{rows.map(s => {
        const Icon = icons[s.event_type];
        return <button className="strategy-card" key={s.id} onClick={() => onSelect(s)}><div className="strategy-card-top"><span className="strategy-icon"><Icon size={23} /></span><Badge value={s.status} /></div><h2>{eventNames[s.event_type]}{t("策略")}<small>v{s.version}</small></h2><p>{s.event_type}</p><div className="strategy-rule-summary"><span><Workflow size={15} />{t("{0} 条规则",s.rules.length)}</span><span><ShieldAlert size={15} />{t("{0} 条直接决策",s.rules.filter(r => r.kind === 'DECISION').length)}</span></div><div className="threshold-bar"><i style={{
              width: s.review_threshold + '%'
            }} /><i style={{
              width: s.block_threshold - s.review_threshold + '%'
            }} /><i style={{
              width: 100 - s.block_threshold + '%'
            }} /></div><div className="threshold-labels"><span>{t("放行 <")} {s.review_threshold}</span><span>{t("复核 ≥")} {s.review_threshold}</span><span>{t("拦截 ≥")} {s.block_threshold}</span></div><div className="strategy-card-foot">{t("查看规则与版本")}<ArrowUpRight size={17} /></div></button>;
      })}</div>{!rows.length && <Empty text={t("暂无此状态的策略")} />}</>;
}
function Audit({
  refresh
}) {
  const [result, setResult] = useState(null),
    [page, setPage] = useState(0),
    [error, setError] = useState('');
  useEffect(() => {
    api(`/console/audit?limit=15&offset=${page * 15}`).then(setResult).catch(e => setError(e.message));
  }, [page, refresh]);
  const names = {
    EVALUATE_EVENT: t("完成风险决策"),
    CREATE_CUSTOMER: t("创建客户档案"),
    CREATE_RULE_VERSION: t("创建规则版本"),
    CREATE_STRATEGY_VERSION: t("创建策略版本"),
    ACTIVATE_STRATEGY: t("发布策略"),
    REQUEST_STRATEGY_APPROVAL:t("申请策略审批"),
    APPROVE_STRATEGY:t("批准策略"),
    RUN_BACKTEST:t("运行历史回测"),
    LABEL_EVENT:t("确认风险标签"),
    CREATE_FX_RATE:t("新增汇率版本"),
    DISPATCH_OUTBOX:t("交付决策消息"),
    RETRY_OUTBOX:t("重试决策消息"),
    ADD_BLACKLIST: t("添加黑名单"),
    RESOLVE_CASE: t("完成案件处置")
  };
  return <section className="panel"><div className="panel-heading"><div><h2>{t("操作记录")}</h2><p>{t("由服务自动记录，工作台不提供修改或删除入口。")}</p></div><span className="period"><LockKeyhole size={14} />{t("只读审计")}</span></div>{error ? <div className="error">{error}</div> : result ? <><div className="table-scroll"><table><thead><tr><th>{t("操作")}</th><th>{t("执行方")}</th><th>{t("对象标识")}</th><th>{t("结果 / 详情")}</th><th>{t("时间")}</th></tr></thead><tbody>{result.items.map(a => <tr key={a.id}><td><span className="audit-action"><span className="audit-dot" />{names[a.action] || a.action}</span></td><td>{a.actor === 'gateway' ? t("决策服务") : a.actor === 'api-key' ? t("工作空间操作员") : a.actor}</td><td className="mono small">{a.entity_id.slice(0, 18)}…</td><td>{a.detail.outcome ? <Badge value={a.detail.outcome} /> : a.detail.resolution ? resolutionNames[a.detail.resolution] : a.detail.key || t("已记录")}</td><td className="date-cell">{date(a.created_at)}</td></tr>)}</tbody></table></div><Pager page={page} total={result.total} size={15} onChange={setPage} /></> : <div className="empty">{t("正在读取操作记录…")}</div>}</section>;
}
function EventForm({
  onClose,
  onDone
}) {
  const [form, setForm] = useState({
      event_type: 'PAYMENT_CREATED',
      customer_id: 'demo-customer',
      device_id: 'test-device-' + Math.random().toString(36).slice(2, 7),
      ip_address: '192.0.2.20',
      country: 'AU',
      amount: '4500.00',
      currency: 'AUD',
      success: true
    }),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const field = (k, v) => setForm({
    ...form,
    [k]: v
  });
  return <Modal title={t("提交测试事件")} sub={t("通过真实决策链路验证风险策略")} onClose={onClose}><form className="modal-body" onSubmit={async e => {
      e.preventDefault();
      setBusy(true);
      try {
        const payload = {
          demo: true
        };
        if (form.event_type.startsWith('PAYMENT')) Object.assign(payload, {
          amount: form.amount,
          currency: form.currency
        });
        if (form.event_type === 'LOGIN_ATTEMPT') payload.success = form.success;
        const r = await api('/events', {
          method: 'POST',
          body: JSON.stringify({
            event_id: 'TEST-' + Date.now(),
            event_type: form.event_type,
            customer_id: form.customer_id,
            device_id: form.device_id || null,
            ip_address: form.ip_address || null,
            country: form.country || null,
            timestamp: new Date().toISOString(),
            payload
          })
        });
        onDone(r);
      } catch (e) {
        setError(e.message);
      } finally {
        setBusy(false);
      }
    }}><div className="notice"><Activity size={18} /><span>{t("事件将真实入库，并可能创建复核案件。所有测试事件均标记为「演示」。")}</span></div><div className="form-grid"><label className="full">{t("业务场景")}<select value={form.event_type} onChange={e => field('event_type', e.target.value)}>{Object.entries(eventNames).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label><label>{t("客户 ID")}<input required value={form.customer_id} onChange={e => field('customer_id', e.target.value)} /></label><label>{t("设备标识")}<input value={form.device_id} onChange={e => field('device_id', e.target.value)} /></label><label>{t("IP 地址")}<input value={form.ip_address} onChange={e => field('ip_address', e.target.value)} /></label><label>{t("所在国家 / 地区")}<select value={form.country} onChange={e => field('country', e.target.value)}><option value="AU">{t("澳大利亚 · AU")}</option><option value="SG">{t("新加坡 · SG")}</option><option value="US">{t("美国 · US")}</option><option value="CN">{t("中国 · CN")}</option><option value="GB">{t("英国 · GB")}</option></select></label>{form.event_type.startsWith('PAYMENT') && <><label>{t("交易金额")}<input type="number" min="0.01" step="0.01" required value={form.amount} onChange={e => field('amount', e.target.value)} /></label><label>{t("币种")}<select value={form.currency} onChange={e => field('currency', e.target.value)}><option>AUD</option><option>USD</option><option>SGD</option></select></label></>}{form.event_type === 'LOGIN_ATTEMPT' && <label className="full">{t("登录结果")}<select value={String(form.success)} onChange={e => field('success', e.target.value === 'true')}><option value="true">{t("登录成功")}</option><option value="false">{t("登录失败")}</option></select></label>}</div>{error && <div className="error">{error}</div>}<div className="form-footer"><button type="button" className="secondary" onClick={onClose}>{t("取消")}</button><button className="primary" disabled={busy}>{busy ? t("正在评估…") : t("提交并查看决策")}<ArrowRight size={16} /></button></div></form></Modal>;
}
function DecisionDrawer({
  data,
  onClose,
  onResolved
}) {
  const {me}=useSession();
  const {
    event: e,
    decision: d,
    case: c
  } = data;
  const [tab, setTab] = useState('rules'),
    [resolution, setResolution] = useState('FALSE_POSITIVE'),
    [reason, setReason] = useState(''),
    [labelValue,setLabelValue]=useState('FRAUD'),
    [labelSource,setLabelSource]=useState('MANUAL'),
    [labelReason,setLabelReason]=useState(''),
    [labelLoss,setLabelLoss]=useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  useDialog(onClose);
  return <div className="drawer-overlay" onMouseDown={x => x.target === x.currentTarget && onClose()}><aside className="drawer" role="dialog" aria-modal="true" aria-label={t("决策调查详情")}><header><div><span className="eyebrow">DECISION INVESTIGATION</span><h2>{t("决策调查详情")}</h2></div><button className="iconbtn" onClick={onClose} aria-label={t("关闭调查详情")}><X size={21} /></button></header><div className="drawer-body"><div className="decision-banner"><div><Badge value={d.outcome} /><h3>{e.external_id}</h3><p>{eventNames[e.event_type]} · {date(e.occurred_at)}</p></div><div className="big-score"><strong>{d.score}</strong><span>{t("风险分 / 100")}</span></div></div><div className="detail-grid"><div><span>{t("客户 ID")}</span><strong>{e.customer_id}</strong></div><div><span>{t("交易金额")}</span><strong>{money(e.payload.amount, e.payload.currency)}</strong></div><div><span>{t("设备标识")}</span><strong>{e.device_id || t("未提供")}</strong></div><div><span>{t("IP / 地区")}</span><strong>{e.ip_address || '—'} · {e.country || '—'}</strong></div></div><div className="evidence-chain"><Activity size={16} /><span>{t("事件接入")}</span><ChevronRight size={13} /><Layers3 size={16} /><span>{t("特征计算")}</span><ChevronRight size={13} /><Workflow size={16} /><span>{t("策略 v")}{d.strategy.version}</span><ChevronRight size={13} /><ShieldCheck size={16} /></div><div className="tabs detail-tabs"><button className={tab === 'rules' ? 'active' : ''} onClick={() => setTab('rules')}>{t("规则证据")}<em>{t("{0} 条命中",d.evaluations.filter(r => r.matched).length)}</em></button><button className={tab === 'features' ? 'active' : ''} onClick={() => setTab('features')}>{t("特征快照")}</button></div>{tab === 'rules' ? <div className="evaluation-list">{[...d.evaluations].sort((a, b) => Number(b.matched) - Number(a.matched)).map(r => <div className={'evaluation ' + (r.matched ? 'matched' : '')} key={r.rule}><div className="evaluation-head"><span className="evaluation-mark">{r.matched ? <Check size={15} /> : <span>−</span>}</span><strong>{rname(r)}</strong><small>v{r.version}</small><span className="match-label">{r.matched ? t("已命中") : t("未命中")}</span></div><Evidence evidence={r.evidence} /></div>)}</div> : <div className="features-list">{Object.entries(d.features).map(([k, v]) => <div key={k}><span>{featureNames[k] || k}<small>{k} · v{d.feature_versions[k]}</small></span><strong>{v == null ? t("数据缺失") : typeof v === 'boolean' ? v ? t("是") : t("否") : String(v)}</strong></div>)}</div>}
 {data.label?<div className="resolved-result"><CheckCircle2 size={20}/><div><strong>{data.label.label==='FRAUD'?t("确认欺诈"):t("确认正常")}</strong><p>{data.label.reason}</p><small>{data.label.source} · {date(data.label.observed_at)}</small></div></div>:me.role!=='ANALYST'&&<form className="resolution-section" onSubmit={async ev=>{ev.preventDefault();setBusy(true);setError('');try{await api(`/events/${encodeURIComponent(e.external_id)}/label`,{method:'POST',body:JSON.stringify({label:labelValue,source:labelSource,observed_at:new Date().toISOString(),loss_amount_base:labelLoss||null,reason:labelReason})});await onResolved()}catch(ex){setError(ex.message)}finally{setBusy(false)}}}><h3><ShieldCheck size={18}/>{t("确认风险标签")}</h3><div className="form-grid"><label>{t("标签")}<select value={labelValue} onChange={ev=>setLabelValue(ev.target.value)}><option value="FRAUD">{t("确认欺诈")}</option><option value="LEGITIMATE">{t("确认正常")}</option></select></label><label>{t("标签来源")}<select value={labelSource} onChange={ev=>setLabelSource(ev.target.value)}><option value="MANUAL">{t("人工确认")}</option><option value="CHARGEBACK">{t("拒付")}</option><option value="CUSTOMER_REPORT">{t("客户报告")}</option></select></label><label>{t("损失金额（AUD）")}<input type="number" min="0" step="0.01" value={labelLoss} onChange={ev=>setLabelLoss(ev.target.value)}/></label><label className="full">{t("标签依据")}<textarea required minLength="3" maxLength="2000" value={labelReason} onChange={ev=>setLabelReason(ev.target.value)}/></label></div><button className="primary" disabled={busy||labelReason.trim().length<3}>{t("保存风险标签")}</button></form>}{c && <CaseWorkflow key={c.id} api={api} data={c} history={data.history||[]} onChange={onResolved}/>}<div className="decision-foot"><LockKeyhole size={14} />{t("证据已随决策保存 · 策略")}{d.strategy.key} v{d.strategy.version}</div></div></aside></div>;
}
function Evidence({
  evidence: e
}) {
  if (e.all || e.any) return <div className="evidence-group">{(e.all || e.any).map((v, i) => <Evidence key={i} evidence={v} />)}</div>;
  const format = v => v === null ? t("缺失") : typeof v === 'boolean' ? v ? t("是") : t("否") : Array.isArray(v) ? v.join(' / ') : String(v);
  return <p className="evidence-line"><span>{featureNames[e.feature]}</span><strong>{format(e.actual)}</strong><span className="muted">{e.op}</span><span>{format(e.expected)}</span>{e.status === 'MISSING' && <small>{t("数据不足")}</small>}</p>;
}
function ConditionEditor({
  node,
  onChange,
  features
}) {
  if (node.all || node.any) {
    const key = node.all ? 'all' : 'any';
    return <div className="condition-editor-group"><select aria-label={t("条件组合")} value={key} onChange={e => onChange({
        [e.target.value]: node[key]
      })}><option value="all">{t("同时满足以下条件")}</option><option value="any">{t("满足任一条件")}</option></select>{node[key].map((n, i) => <ConditionEditor key={i} node={n} features={features} onChange={v => onChange({
        [key]: node[key].map((x, j) => i === j ? v : x)
      })} />)}</div>;
  }
  const kind = features.find(f => f.name === node.feature)?.data_type || 'number',
    ref = node.value && typeof node.value === 'object' && !Array.isArray(node.value);
  return <div className="condition-editor"><select aria-label={t("风险特征")} value={node.feature} onChange={e => {
      const f = features.find(f => f.name === e.target.value);
      onChange({
        feature: f.name,
        op: '==',
        value: f.data_type === 'boolean' ? true : f.data_type === 'number' ? 0 : ''
      });
    }}>{features.map(f => <option key={f.name} value={f.name}>{featureNames[f.name] || f.name}</option>)}</select><select aria-label={t("比较运算")} value={node.op} onChange={e => onChange({
      ...node,
      op: e.target.value
    })}>{(kind === 'number' ? ['==', '!=', '>', '>=', '<', '<='] : ['==', '!=']).map(op => <option key={op}>{op}</option>)}</select>{ref ? <div className="reference-input"><span>{featureNames[node.value.feature]} ×</span><input aria-label={t("特征倍数")} type="number" step="0.1" required value={node.value.multiplier || 1} onChange={e => onChange({
        ...node,
        value: {
          ...node.value,
          multiplier: Number(e.target.value)
        }
      })} /></div> : kind === 'boolean' ? <select aria-label={t("条件值")} value={String(node.value)} onChange={e => onChange({
      ...node,
      value: e.target.value === 'true'
    })}><option value="true">{t("是")}</option><option value="false">{t("否")}</option></select> : <input aria-label={t("条件阈值")} required type={kind === 'number' ? 'number' : 'text'} step="any" value={node.value} onChange={e => onChange({
      ...node,
      value: kind === 'number' ? Number(e.target.value) : e.target.value
    })} />}</div>;
}
function StrategyModal({
  strategy: s,
  features,
  onClose,
  onDone
}) {
  const {me}=useSession();
  const [review, setReview] = useState(s.review_threshold),
    [block, setBlock] = useState(s.block_threshold),
    [rules, setRules] = useState(s.rules.map(r => ({
      ...r
    }))),
    [editing, setEditing] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [mode, setMode] = useState('view'),
    [approvalReason,setApprovalReason]=useState('');
  const edited = JSON.stringify(rules) !== JSON.stringify(s.rules) || Number(review) !== s.review_threshold || Number(block) !== s.block_threshold;
  async function save() {
    setBusy(true);
    setError('');
    try {
      const result = await api(`/console/strategies/${s.id}/revise`, {
        method: 'POST',
        body: JSON.stringify({
          review_threshold: Number(review),
          block_threshold: Number(block),
          rules: rules.map(({
            id,
            condition,
            weight,
            outcome
          }) => ({
            id,
            condition,
            weight,
            outcome
          }))
        })
      });
      const version = result.version;
      onDone(t("策略 v{0} 草稿已创建，可检查后发布", version));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function transition(path,message){setBusy(true);setError('');try{await api(path,{method:'POST',body:JSON.stringify({reason:approvalReason})});onDone(message)}catch(e){setError(e.message);setBusy(false)}}
  return <Modal wide title={t("{0}策略", eventNames[s.event_type])} sub={t("版本 v{0} · {1} 条规则 · 历史决策不受编辑影响", s.version, s.rules.length)} onClose={onClose}><div className="modal-body"><div className="strategy-modal-banner"><Badge value={s.status} /><span>{s.event_type}</span>{mode === 'view' && me.role!=='ANALYST' && <button className="secondary" onClick={() => setMode('edit')}><SlidersHorizontal size={15} />{t("调整并创建新版本")}</button>}</div>{mode === 'edit' && <div className="notice"><Layers3 size={18} /><span>{t("修改会保存为新的草稿，当前运行版本保持不变。")}</span></div>}<div className="threshold-settings"><label>{t("人工复核阈值")}<input type="number" min="1" max="99" disabled={mode === 'view'} value={review} onChange={e => setReview(e.target.value)} /></label><label>{t("风险拦截阈值")}<input type="number" min="2" max="100" disabled={mode === 'view'} value={block} onChange={e => setBlock(e.target.value)} /></label><p>{t("直接决策规则优先于评分阈值。")}<br />{t("黑名单命中可直接拦截。")}</p></div><h3 className="section-title">{t("策略规则")}<span>{t("{0} 条规则",rules.length)}</span></h3><div className="strategy-rules">{rules.map((r, i) => <div key={r.id} className="strategy-rule"><div className="strategy-rule-heading"><span className={'rule-type ' + r.kind}>{r.kind === 'SCORE' ? t("评分") : r.kind === 'ACTION' ? t("动作") : t("决策")}</span><strong>{rname(r)}</strong><span className="rule-effect">{r.kind === 'SCORE' ? t("+{0} 分", r.weight) : labels[r.outcome]}</span>{mode === 'edit' && <button className="text-button" onClick={() => setEditing(editing === i ? null : i)}>{editing === i ? t("收起") : t("调整")}</button>}</div>{editing === i ? <div className="rule-edit-area"><ConditionEditor node={r.condition} features={features} onChange={c => setRules(rules.map((v, j) => i === j ? {
              ...v,
              condition: c
            } : v))} />{r.kind === 'SCORE' ? <label className="inline-label">{t("风险权重")}<input type="number" min="1" max="100" value={r.weight} onChange={e => setRules(rules.map((v, j) => i === j ? {
                ...v,
                weight: Number(e.target.value)
              } : v))} /></label> : <label className="inline-label">{t("命中动作")}<select value={r.outcome} onChange={e => setRules(rules.map((v, j) => i === j ? {
                ...v,
                outcome: e.target.value
              } : v))}>{Object.entries(labels).filter(([k]) => r.kind !== 'ACTION' || ['CHALLENGE', 'REQUIRE_MFA', 'LIMIT'].includes(k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>}</div> : <p><Condition node={r.condition} /></p>}</div>)}</div>{mode==='view'&&['DRAFT','APPROVAL_PENDING'].includes(s.status)&&<label className="full">{t("审批理由")}<textarea maxLength="1000" value={approvalReason} onChange={e=>setApprovalReason(e.target.value)} placeholder={t("说明回测结果、影响范围和发布理由…")}/></label>}{s.approval_note&&<div className="notice"><CheckCircle2 size={18}/><span>{s.approval_note}</span></div>}{error && <div className="error">{error}</div>}<div className="form-footer"><button className="secondary" onClick={onClose}>{t("关闭")}</button>{mode === 'edit' ? <button className="primary" disabled={busy || !edited || Number(review) < 1 || Number(block) > 100 || Number(review) >= Number(block)} onClick={save}>{busy ? t("正在保存…") : t("保存为新版本草稿")}</button> : s.status==='DRAFT'&&me.role!=='ANALYST' ? <button className="primary" disabled={busy||approvalReason.trim().length<3} onClick={()=>transition(`/strategies/${s.id}/request-approval`,t("策略 v{0} 已提交审批",s.version))}>{t("申请审批")}<ArrowRight size={16}/></button> : s.status==='APPROVAL_PENDING'&&me.role==='ADMIN' ? <><button className="secondary" disabled={busy||approvalReason.trim().length<3} onClick={()=>transition(`/strategies/${s.id}/reject`,t("策略 v{0} 已驳回",s.version))}>{t("驳回此版本")}</button>{s.requested_by!==me.id&&<button className="primary" disabled={busy||approvalReason.trim().length<3} onClick={()=>transition(`/strategies/${s.id}/approve`,t("策略 v{0} 已批准",s.version))}>{t("批准此版本")}<ArrowRight size={16}/></button>}</> : ['APPROVED','DISABLED'].includes(s.status)&&me.role==='ADMIN' ? <button className="primary" disabled={busy} onClick={()=>transition(`/strategies/${s.id}/activate`,t("策略 v{0} 已发布",s.version))}>{t("发布此版本")}<ArrowRight size={16}/></button> : null}</div>{s.status !== 'ACTIVE' && mode === 'view' && <p className="small muted">{t("草稿需先完成回测和双人审批，批准后才能发布；已运行版本可紧急回滚。")}</p>}</div></Modal>;
}
createRoot(document.getElementById('root')).render(<App />);
