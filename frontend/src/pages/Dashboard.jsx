import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { useNavigate } from 'react-router-dom';
import { useWebSocket } from '../hooks/useWebSocket';
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Line, ComposedChart,
} from 'recharts';
import { Play, Square, RefreshCw, Check, FileText, PieChart } from 'lucide-react';
import { LOCAL_TZ_ABBR, ET_TZ_ABBR, nowET, nowLocal } from '../utils/time';
import { useAccount } from '../context/AccountContext';

const n = (v) => (v != null && v !== '' ? Number(v) : null);

function StatCard({ label, value, sub, color = 'var(--text-primary)', testId }) {
  return (
    <div data-testid={testId} style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: '16px 20px' }}>
      <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.15em', marginBottom: 8 }}>
        {label}
      </div>
      <div style={{ fontSize: 22, fontFamily: 'JetBrains Mono', fontWeight: 300, color, marginBottom: 2 }}>{value}</div>
      {sub && <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{sub}</div>}
    </div>
  );
}

function RegimeBadge({ regime }) {
  const labels = {
    bull: 'BULL', neutral: 'NEUTRAL', fear: 'FEAR',
    choppy: 'CHOPPY', bear_mode: 'BEAR', extreme_fear: 'X-FEAR',
  };
  return (
    <span className={`regime-${regime}`} style={{
      fontFamily: 'JetBrains Mono', fontSize: 11, fontWeight: 700,
      letterSpacing: '0.12em', padding: '3px 8px', border: '1px solid', display: 'inline-block',
    }}>
      {labels[regime] || regime?.toUpperCase()}
    </span>
  );
}

const TIMEFRAMES = ['1D', '1W', '1M'];

function pctWeight(w) {
  if (w == null) return '—';
  const x = Number(w);
  if (Number.isNaN(x)) return '—';
  return `${(Math.abs(x) <= 1 ? x * 100 : x).toFixed(1)}%`;
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { apiBase } = useAccount();
  const { connected, lastEvent } = useWebSocket();
  const [account, setAccount] = useState(null);
  const [positions, setPositions] = useState([]);
  const [regime, setRegime] = useState(null);
  const [status, setStatus] = useState({ is_running: false, is_halted: false, loop_count: 0 });
  const [perf, setPerf] = useState(null);
  const [fundStatus, setFundStatus] = useState(null);
  const [pipeline, setPipeline] = useState(null);
  const [allocation, setAllocation] = useState(null);
  const [theses, setTheses] = useState([]);
  const [starting, setStarting] = useState(false);
  const [runningPipe, setRunningPipe] = useState(false);
  const [pipeMsg, setPipeMsg] = useState('');
  const [navTimeframe, setNavTimeframe] = useState('1W');
  const [navData, setNavData] = useState([]);
  const [countdown, setCountdown] = useState('');
  const [clocks, setClocks] = useState({ et: '', local: '' });
  const [showSpy, setShowSpy] = useState(true);
  const [showQqq, setShowQqq] = useState(false);

  const fetchNav = useCallback(async (tf) => {
    try {
      const r = await axios.get(`${apiBase}/nav?timeframe=${tf}`);
      const rawPts = r.data.data || [];
      let anchorIdx = -1;
      let anchorVal = null;
      let anchorSpy = null;
      let anchorQqq = null;
      for (let i = 0; i < rawPts.length; i++) {
        const d = rawPts[i];
        if (anchorVal === null && d.value > 0) anchorVal = d.value;
        if (anchorSpy === null && d.spy != null && d.spy > 0) anchorSpy = d.spy;
        if (anchorQqq === null && d.qqq != null && d.qqq > 0) anchorQqq = d.qqq;
        if (anchorVal !== null && anchorSpy !== null && anchorQqq !== null) {
          anchorIdx = i;
          break;
        }
      }
      setNavData(rawPts.map((d, i) => ({
        ts: d.ts,
        value: d.value,
        spy_norm: (i >= anchorIdx && anchorIdx >= 0 && d.spy != null && anchorSpy && anchorVal)
          ? (d.spy / anchorSpy) * anchorVal : null,
        qqq_norm: (i >= anchorIdx && anchorIdx >= 0 && d.qqq != null && anchorQqq && anchorVal)
          ? (d.qqq / anchorQqq) * anchorVal : null,
        label: new Date(d.ts).toLocaleDateString([], { month: 'short', day: 'numeric' }),
      })));
    } catch (e) { /* ignore */ }
  }, [apiBase]);

  const fetchData = useCallback(async () => {
    try {
      const [accR, posR, regR, statusR, perfR, fundR, pipeR, allocR, thesisR] = await Promise.all([
        axios.get(`${apiBase}/account`),
        axios.get(`${apiBase}/positions`),
        axios.get(`${apiBase}/regime`),
        axios.get(`${apiBase}/system/status`),
        axios.get(`${apiBase}/performance`),
        axios.get(`${apiBase}/fund/status`).catch(() => null),
        axios.get(`${apiBase}/fund/pipeline/latest`).catch(() => null),
        axios.get(`${apiBase}/fund/allocation`).catch(() => null),
        axios.get(`${apiBase}/fund/theses`).catch(() => null),
      ]);
      setAccount(accR.data);
      setPositions(posR.data || []);
      setRegime(regR.data);
      setStatus(statusR.data);
      setPerf(perfR.data);
      setFundStatus(fundR?.data || null);
      setPipeline(pipeR?.data || null);
      setAllocation(allocR?.data || null);
      setTheses(thesisR?.data?.theses || thesisR?.data?.candidates || []);
    } catch (e) { /* ignore */ }
  }, [apiBase]);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 20000);
    return () => clearInterval(interval);
  }, [fetchData]);

  useEffect(() => {
    fetchNav(navTimeframe);
    const interval = setInterval(() => fetchNav(navTimeframe), 60000);
    return () => clearInterval(interval);
  }, [navTimeframe, fetchNav]);

  useEffect(() => {
    const tick = () => {
      setClocks({ et: nowET(), local: nowLocal() });
      if (!account) return setCountdown('');
      const target = account.is_market_open ? account.next_close : account.next_open;
      if (!target) return setCountdown('');
      const diff = new Date(target) - Date.now();
      if (diff <= 0) return setCountdown('00:00:00');
      const h = Math.floor(diff / 3600000);
      const m = Math.floor((diff % 3600000) / 60000);
      const s = Math.floor((diff % 60000) / 1000);
      setCountdown(`${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`);
    };
    tick();
    const interval = setInterval(tick, 1000);
    return () => clearInterval(interval);
  }, [account]);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === 'system_status') {
      setStatus((prev) => ({ ...prev, is_running: lastEvent.is_running, is_halted: lastEvent.is_halted }));
    }
    if (lastEvent.type === 'fund_pipeline_complete' || lastEvent.type === 'loop_tick') {
      fetchData();
    }
    if (lastEvent.type === 'position_update') {
      setPositions(lastEvent.positions || []);
    }
  }, [lastEvent, fetchData]);

  const toggleSystem = async () => {
    setStarting(true);
    try {
      if (status.is_running) await axios.post(`${apiBase}/system/stop`);
      else {
        if (status.is_halted) await axios.post(`${apiBase}/system/reset`);
        await axios.post(`${apiBase}/system/start`);
      }
      await fetchData();
    } catch (e) { /* ignore */ }
    setStarting(false);
  };

  const runPipeline = async () => {
    setRunningPipe(true);
    setPipeMsg('');
    try {
      const r = await axios.post(`${apiBase}/fund/pipeline/run`, { execute: true });
      const ex = r.data.execution;
      const n = ex?.orders_executed;
      setPipeMsg(
        `Run ${r.data.run_id?.slice(0, 8)} — ${r.data.shortlist?.length || 0} shortlist` +
        (ex ? ` · exec ${ex.status}${n != null ? ` (${n} orders)` : ''}` : ''),
      );
      await fetchData();
    } catch (e) {
      setPipeMsg(e?.response?.data?.detail || e.message || 'Pipeline failed');
    }
    setRunningPipe(false);
  };

  const portfolioValue = account ? account.portfolio_value : 0;
  const totalGain = perf?.total_gain ?? (portfolioValue ? portfolioValue - (perf?.initial_deposit || 5000) : 0);
  const roi = perf?.roi ?? perf?.overall?.roi;
  const maxDd = perf?.max_drawdown ?? perf?.overall?.max_drawdown;
  const run = pipeline?.run || null;
  const allocDoc = allocation?.allocation || allocation || {};
  const rawWeights = allocDoc.weights || run?.allocation || {};
  const sleeveDetail = allocDoc.sleeves || run?.sleeves || {};
  const sleeveBudgets = allocDoc.sleeve_budgets || run?.sleeve_budgets || fundStatus?.sleeve_budgets_neutral || {};
  const tickerSleeve = {};
  Object.entries(sleeveDetail).forEach(([sid, d]) => {
    (d?.names || Object.keys(d?.weights || {})).forEach((t) => {
      if (!tickerSleeve[t]) tickerSleeve[t] = sid;
    });
  });
  const sleeveLabel = { core: 'CORE', value: 'VALUE', disrupt: 'DISRUPT', discovery: 'DARKHORSE' };
  const weightRows = Object.entries(rawWeights)
    .filter(([k]) => k !== 'CASH')
    .map(([ticker, weight]) => ({
      ticker,
      weight,
      sleeve: tickerSleeve[ticker] || 'core',
    }))
    .sort((a, b) => Number(b.weight) - Number(a.weight));
  const cashW = rawWeights.CASH ?? Math.max(0, 1 - weightRows.reduce((s, r) => s + Number(r.weight || 0), 0));
  const allocStatus = allocDoc.status || run?.status || 'none';
  const shortlist = Array.isArray(run?.shortlist)
    ? run.shortlist.map((x) => (typeof x === 'string' ? { ticker: x } : x))
    : (pipeline?.shortlist || []);
  const thesisPreview = (theses.length ? theses : shortlist).slice(0, 8);

  return (
    <div style={{ padding: 24 }} className="w-full">
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 20, flexWrap: 'wrap', gap: 12 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
            <h1 style={{ fontFamily: 'JetBrains Mono', fontSize: 20, fontWeight: 700, letterSpacing: '0.08em', margin: 0 }}>
              FUND OVERVIEW
            </h1>
            <span style={{
              fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.12em',
              padding: '3px 8px', border: '1px solid var(--primary)', color: 'var(--primary)',
            }}>
              {fundStatus?.fund_mode ? 'FUND MODE' : 'LEGACY'}
            </span>
            {fundStatus?.fund_autonomy && (
              <span style={{
                fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.12em',
                padding: '3px 8px', border: '1px solid var(--success)', color: 'var(--success)',
              }}>
                AUTONOMOUS
              </span>
            )}
            {fundStatus?.disable_intraday && (
              <span style={{
                fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.1em',
                padding: '3px 8px', border: '1px solid var(--border)', color: 'var(--text-muted)',
              }}>
                INTRADAY OFF
              </span>
            )}
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
            Research daily → rebalance monthly &nbsp;·&nbsp;
            Research → Score → Multi-sleeve allocate → Execute &nbsp;·&nbsp;
            Market {account?.is_market_open ? 'OPEN' : 'CLOSED'}
            {countdown ? ` · ${countdown}` : ''} &nbsp;·&nbsp;
            ET {clocks.et} ({ET_TZ_ABBR}) · Local {clocks.local} ({LOCAL_TZ_ABBR})
            {connected ? ' · LIVE' : ' · OFFLINE'}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={runPipeline}
            disabled={runningPipe}
            style={{
              background: 'rgba(0,229,255,0.1)', border: '1px solid var(--border-active)',
              color: 'var(--primary)', padding: '8px 14px', cursor: 'pointer',
              fontFamily: 'JetBrains Mono', fontSize: 11, fontWeight: 700, letterSpacing: '0.08em',
              display: 'flex', alignItems: 'center', gap: 6, opacity: runningPipe ? 0.6 : 1,
            }}
          >
            <RefreshCw size={12} className={runningPipe ? 'agent-running' : ''} />
            {runningPipe ? 'RUNNING…' : 'RUN PIPELINE'}
          </button>
          <button
            type="button"
            onClick={() => navigate('/allocation')}
            style={{
              background: 'transparent', border: '1px solid var(--border)', color: 'var(--text-secondary)',
              padding: '8px 14px', cursor: 'pointer', fontFamily: 'JetBrains Mono', fontSize: 11,
              display: 'flex', alignItems: 'center', gap: 6,
            }}
          >
            <PieChart size={12} /> ALLOCATION
          </button>
          <button
            type="button"
            onClick={toggleSystem}
            disabled={starting}
            style={{
              background: status.is_running ? 'rgba(255,59,48,0.08)' : 'rgba(0,255,135,0.08)',
              border: `1px solid ${status.is_running ? 'rgba(255,59,48,0.4)' : 'rgba(0,255,135,0.4)'}`,
              color: status.is_running ? '#FF3B30' : 'var(--success)',
              padding: '8px 14px', cursor: 'pointer', fontFamily: 'JetBrains Mono', fontSize: 11,
              display: 'flex', alignItems: 'center', gap: 6,
            }}
          >
            {status.is_running ? <Square size={12} /> : <Play size={12} />}
            {status.is_running ? 'PAUSE ENGINE' : 'START ENGINE'}
          </button>
        </div>
      </div>

      {pipeMsg && (
        <div style={{
          marginBottom: 16, padding: '10px 14px', border: '1px solid var(--border)',
          background: 'var(--surface)', fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--text-secondary)',
        }}>
          {pipeMsg}
        </div>
      )}

      {/* KPI row — fund metrics, not day-trade WR */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-5">
        <StatCard
          label="AUM"
          value={portfolioValue ? `$${n(portfolioValue)?.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : '—'}
          sub="Paper fund book"
        />
        <StatCard
          label="TOTAL P&L"
          value={`${totalGain >= 0 ? '+' : ''}$${n(totalGain)?.toFixed(0) ?? '—'}`}
          sub={roi != null ? `${roi >= 0 ? '+' : ''}${Number(roi).toFixed(2)}% ROI` : 'vs deposit'}
          color={totalGain >= 0 ? 'var(--success)' : '#FF3B30'}
        />
        <StatCard
          label="MAX DD"
          value={maxDd != null ? `${Number(maxDd).toFixed(1)}%` : '—'}
          sub="Risk rail"
          color={maxDd != null && Number(maxDd) < -10 ? '#FF3B30' : 'var(--text-primary)'}
        />
        <StatCard
          label="HOLDINGS"
          value={String(positions.length)}
          sub={allocStatus === 'pending' || allocStatus === 'pending_approval' ? 'Awaiting approve' : 'Core book'}
        />
        <StatCard
          label="ALLOCATION"
          value={String(allocStatus).replace('_', ' ').toUpperCase()}
          sub={`${weightRows.length} names · cash ${pctWeight(cashW)}`}
          color={allocStatus === 'approved' ? 'var(--success)' : 'var(--primary)'}
        />
        <StatCard
          label="SHORTLIST"
          value={String(shortlist.length || thesisPreview.length)}
          sub={run?.run_id ? `run ${String(run.run_id).slice(0, 8)}` : 'No pipeline yet'}
        />
      </div>

      {/* NAV + Regime */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-5">
        <div className="lg:col-span-2" style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
            <div style={{ fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)' }}>
              FUND NAV vs BENCHMARK
            </div>
            <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
              {TIMEFRAMES.map((tf) => (
                <button
                  key={tf}
                  type="button"
                  onClick={() => setNavTimeframe(tf)}
                  style={{
                    background: navTimeframe === tf ? 'rgba(0,229,255,0.12)' : 'transparent',
                    border: `1px solid ${navTimeframe === tf ? 'var(--primary)' : 'var(--border)'}`,
                    color: navTimeframe === tf ? 'var(--primary)' : 'var(--text-muted)',
                    padding: '2px 8px', fontSize: 10, fontFamily: 'JetBrains Mono', cursor: 'pointer',
                  }}
                >
                  {tf}
                </button>
              ))}
              <button type="button" onClick={() => setShowSpy((v) => !v)} style={{
                background: 'transparent', border: '1px solid var(--border)', color: showSpy ? 'var(--primary)' : 'var(--text-muted)',
                padding: '2px 6px', fontSize: 9, fontFamily: 'JetBrains Mono', cursor: 'pointer',
              }}>SPY</button>
              <button type="button" onClick={() => setShowQqq((v) => !v)} style={{
                background: 'transparent', border: '1px solid var(--border)', color: showQqq ? 'var(--primary)' : 'var(--text-muted)',
                padding: '2px 6px', fontSize: 9, fontFamily: 'JetBrains Mono', cursor: 'pointer',
              }}>QQQ</button>
            </div>
          </div>
          <div style={{ height: 220 }}>
            {navData.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={navData}>
                  <CartesianGrid stroke="rgba(255,255,255,0.04)" />
                  <XAxis dataKey="label" tick={{ fill: '#666', fontSize: 10 }} />
                  <YAxis domain={['auto', 'auto']} tick={{ fill: '#666', fontSize: 10 }} width={56} />
                  <Tooltip contentStyle={{ background: '#111', border: '1px solid #333', fontSize: 11 }} />
                  <Area type="monotone" dataKey="value" stroke="var(--primary)" fill="rgba(0,229,255,0.08)" strokeWidth={2} />
                  {showSpy && <Line type="monotone" dataKey="spy_norm" stroke="#888" dot={false} strokeWidth={1} />}
                  {showQqq && <Line type="monotone" dataKey="qqq_norm" stroke="#a78bfa" dot={false} strokeWidth={1} />}
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
                NO NAV HISTORY
              </div>
            )}
          </div>
        </div>

        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: 16 }}>
          <div style={{ fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)', marginBottom: 14 }}>
            MARKET REGIME
          </div>
          <div style={{ marginBottom: 16 }}>
            <RegimeBadge regime={regime?.regime || status.regime || 'neutral'} />
          </div>
          <div style={{ display: 'grid', gap: 10, fontFamily: 'JetBrains Mono', fontSize: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>VIX</span>
              <span>{regime?.vix != null ? Number(regime.vix).toFixed(1) : '—'}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>FEAR/GREED</span>
              <span>{regime?.fear_greed != null ? `${regime.fear_greed}/100` : '—'}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>BREADTH</span>
              <span>{regime?.breadth != null ? `${(Number(regime.breadth) <= 1 ? Number(regime.breadth) * 100 : Number(regime.breadth)).toFixed(0)}%` : '—'}</span>
            </div>
            <div style={{ borderTop: '1px solid var(--border)', paddingTop: 10, marginTop: 4, color: 'var(--text-muted)', fontSize: 10, lineHeight: 1.5 }}>
              Regime scales Disrupt/Discovery risk. Four sleeves: Core · Value · Disrupt · Darkhorse.
            </div>
          </div>
        </div>
      </div>

      {/* Sleeve budgets */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
        {['core', 'value', 'disrupt', 'discovery'].map((sid) => {
          const d = sleeveDetail[sid] || {};
          const bud = sleeveBudgets[sid] ?? fundStatus?.sleeves?.[sid]?.budget;
          return (
            <div key={sid} style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: '12px 14px' }}>
              <div style={{ fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.12em', color: 'var(--text-muted)', marginBottom: 6 }}>
                {sleeveLabel[sid] || sid.toUpperCase()}
              </div>
              <div style={{ fontFamily: 'JetBrains Mono', fontSize: 16, color: 'var(--primary)' }}>
                {bud != null ? `${(Number(bud) * 100).toFixed(0)}%` : '—'}
              </div>
              <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
                {(d.names || []).length || 0} names · invested {d.invested != null ? `${(Number(d.invested) * 100).toFixed(0)}%` : '—'}
              </div>
            </div>
          );
        })}
      </div>

      {/* Proposed book + theses */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-5">
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)' }}>
          <div style={{
            padding: '12px 16px', borderBottom: '1px solid var(--border)', display: 'flex',
            justifyContent: 'space-between', alignItems: 'center',
          }}>
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)' }}>
              PROPOSED BOOK
            </span>
            <button
              type="button"
              onClick={() => navigate('/allocation')}
              style={{
                background: 'transparent', border: 'none', color: 'var(--primary)', cursor: 'pointer',
                fontFamily: 'JetBrains Mono', fontSize: 10, display: 'flex', alignItems: 'center', gap: 4,
              }}
            >
              <Check size={11} /> REBALANCE
            </button>
          </div>
          {!weightRows.length ? (
            <div style={{ padding: 36, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
              NO ALLOCATION — RUN PIPELINE
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  {['TICKER', 'WEIGHT', 'SLEEVE'].map((h) => (
                    <th key={h} style={{
                      textAlign: 'left', padding: '10px 16px', fontSize: 10, fontFamily: 'JetBrains Mono',
                      letterSpacing: '0.1em', color: 'var(--text-muted)', borderBottom: '1px solid var(--border)',
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {weightRows.map((row) => (
                  <tr key={row.ticker} style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                    <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontWeight: 700 }}>{row.ticker}</td>
                    <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', color: 'var(--primary)' }}>{pctWeight(row.weight)}</td>
                    <td style={{ padding: '12px 16px', fontSize: 11, color: 'var(--text-muted)' }}>
                      {sleeveLabel[row.sleeve] || row.sleeve?.toUpperCase()}
                    </td>
                  </tr>
                ))}
                <tr>
                  <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', color: 'var(--text-muted)' }}>CASH</td>
                  <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono' }}>{pctWeight(cashW)}</td>
                  <td style={{ padding: '12px 16px', fontSize: 11, color: 'var(--text-muted)' }}>BUFFER</td>
                </tr>
              </tbody>
            </table>
          )}
        </div>

        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)' }}>
          <div style={{
            padding: '12px 16px', borderBottom: '1px solid var(--border)', display: 'flex',
            justifyContent: 'space-between', alignItems: 'center',
          }}>
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)' }}>
              ACTIVE THESES
            </span>
            <button
              type="button"
              onClick={() => navigate('/theses')}
              style={{
                background: 'transparent', border: 'none', color: 'var(--primary)', cursor: 'pointer',
                fontFamily: 'JetBrains Mono', fontSize: 10, display: 'flex', alignItems: 'center', gap: 4,
              }}
            >
              <FileText size={11} /> ALL THESES
            </button>
          </div>
          {!thesisPreview.length ? (
            <div style={{ padding: 36, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
              NO THESES — RUN PIPELINE
            </div>
          ) : (
            <div style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
              {thesisPreview.map((t, i) => {
                const ticker = t.ticker || t.symbol || '—';
                const thesis = t.thesis || t.one_liner || '—';
                const comp = t.composite ?? t.composite_score;
                return (
                  <div key={`${ticker}-${i}`} style={{ border: '1px solid var(--border)', padding: '10px 12px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                      <span style={{ fontFamily: 'JetBrains Mono', fontWeight: 700, fontSize: 13 }}>{ticker}</span>
                      {comp != null && (
                        <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--primary)' }}>
                          {Number(comp).toFixed(2)}
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.45 }}>{thesis}</div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Live holdings */}
      <div style={{ background: 'var(--surface)', border: '1px solid var(--border)' }}>
        <div style={{
          padding: '12px 16px', borderBottom: '1px solid var(--border)',
          fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)',
        }}>
          LIVE HOLDINGS
        </div>
        {!positions.length ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
            NO HOLDINGS — APPROVE ALLOCATION TO FUND THE BOOK
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  {['TICKER', 'QTY', 'ENTRY', 'CURRENT', 'MKT VALUE', 'P&L'].map((h) => (
                    <th key={h} style={{
                      textAlign: 'left', padding: '10px 16px', fontSize: 10, fontFamily: 'JetBrains Mono',
                      letterSpacing: '0.1em', color: 'var(--text-muted)', borderBottom: '1px solid var(--border)',
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {positions.map((p) => {
                  const pnl = Number(p.unrealized_pl ?? p.unrealized_pnl ?? 0);
                  return (
                    <tr key={p.symbol || p.ticker} style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontWeight: 700 }}>{p.symbol || p.ticker}</td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 12 }}>{p.qty}</td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 12 }}>${Number(p.avg_entry_price || p.entry_price || 0).toFixed(2)}</td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 12 }}>${Number(p.current_price || p.market_value / (p.qty || 1) || 0).toFixed(2)}</td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 12 }}>${Number(p.market_value || 0).toFixed(0)}</td>
                      <td style={{
                        padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 12,
                        color: pnl >= 0 ? 'var(--success)' : '#FF3B30',
                      }}>
                        {pnl >= 0 ? '+' : ''}{pnl.toFixed(2)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
