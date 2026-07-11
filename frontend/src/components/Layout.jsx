import React, { useState, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import axios from 'axios';
import { useWebSocket } from '../hooks/useWebSocket';
import { useAccount } from '../context/AccountContext';
import AccountSwitcher from './AccountSwitcher';
import { ACCOUNTS } from '../lib/accounts';

import {
  LayoutDashboard, TrendingUp, Brain, BarChart2, List, Settings,
  AlertTriangle, Wifi, WifiOff, Activity, PieChart, FileText,
} from 'lucide-react';

const NAV_ITEMS = [
  { path: '/', icon: LayoutDashboard, label: 'Portfolio' },
  { path: '/positions', icon: TrendingUp, label: 'Holdings' },
  { path: '/allocation', icon: PieChart, label: 'Allocation' },
  { path: '/theses', icon: FileText, label: 'Theses' },
  { path: '/brain', icon: Brain, label: 'Research' },
  { path: '/performance', icon: BarChart2, label: 'Performance' },
  { path: '/universe', icon: List, label: 'Watchlist' },
  { path: '/settings', icon: Settings, label: 'Settings' },
];

export default function Layout({ children }) {
  const location = useLocation();
  const { apiBase, accountId, setAccountId } = useAccount();
  const { connected, lastEvent } = useWebSocket();
  const [systemStatus, setSystemStatus] = useState({
    is_running: false, is_halted: false, regime: 'neutral',
    daily_pnl: 0, llm_cost_today: 0, loop_count: 0,
  });
  const [accountSummaries, setAccountSummaries] = useState({});
  const [halting, setHalting] = useState(false);

  useEffect(() => {
    const fetch = () => axios.get(`${apiBase}/system/status`)
      .then(r => setSystemStatus(r.data)).catch(() => {});
    fetch();
    const interval = setInterval(fetch, 10000);
    return () => clearInterval(interval);
  }, [apiBase]);

  useEffect(() => {
    const fetchAll = async () => {
      const results = await Promise.allSettled(
        ACCOUNTS.map(async (a) => {
          const [statusRes, accountRes] = await Promise.all([
            axios.get(`${a.apiUrl}/system/status`, { timeout: 8000 }),
            axios.get(`${a.apiUrl}/account`, { timeout: 8000 }),
          ]);
          return {
            id: a.id,
            label: a.label,
            equity: accountRes.data?.equity,
            daily_pnl: accountRes.data?.daily_pnl,
            is_running: statusRes.data?.is_running,
          };
        }),
      );
      const next = {};
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') next[r.value.id] = r.value;
        else next[ACCOUNTS[i].id] = { id: ACCOUNTS[i].id, label: ACCOUNTS[i].label, offline: true };
      });
      setAccountSummaries(next);
    };
    fetchAll();
    const interval = setInterval(fetchAll, 20000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === 'system_status') {
      setSystemStatus(prev => ({
        ...prev,
        is_running: lastEvent.is_running,
        is_halted: lastEvent.is_halted,
      }));
    }
    if (lastEvent.type === 'loop_tick') {
      setSystemStatus(prev => ({
        ...prev,
        regime: lastEvent.regime,
        loop_count: lastEvent.loop_count,
        llm_cost_today: lastEvent.llm_cost_today,
      }));
    }
  }, [lastEvent]);

  const handleEmergencyHalt = async () => {
    if (!window.confirm('EMERGENCY HALT: Close all positions and stop all trading?')) return;
    setHalting(true);
    try {
      await axios.post(`${apiBase}/system/emergency-halt`);
    } catch (e) {}
    setHalting(false);
  };

  const regimeClass = `regime-${systemStatus.regime.replace('_', '-')}` ;
  const regimeLabel = systemStatus.regime.replace('_', ' ').toUpperCase();

  return (
    <div style={{ background: 'var(--bg)', height: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* Top Header */}
      <header
        style={{
          borderBottom: '1px solid var(--border)',
          background: 'rgba(8,8,10,0.95)',
          backdropFilter: 'blur(12px)',
          padding: '0 20px',
          height: '52px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexShrink: 0,
          zIndex: 100,
        }}
      >
        {/* Logo */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Activity size={18} color="var(--primary)" />
            <span style={{ fontFamily: 'JetBrains Mono', fontWeight: 700, fontSize: 15, color: 'var(--primary)', letterSpacing: '0.05em' }}>
              MOONSHOTX HEDGEFUND
            </span>
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.1em' }}>v1.1</span>
          </div>
          {/* Status indicator */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 16 }}>
            <div style={{
              width: 7, height: 7, borderRadius: '50%',
              background: systemStatus.is_halted ? '#FF3B30' : systemStatus.is_running ? '#00FF87' : '#666',
              boxShadow: systemStatus.is_running ? '0 0 6px rgba(0,255,135,0.5)' : 'none',
            }} />
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em' }}>
              {systemStatus.is_halted ? 'HALTED' : systemStatus.is_running ? 'RUNNING' : 'IDLE'}
            </span>
          </div>
        </div>

        {/* Center stats */}
        <div className="hidden lg:flex" style={{ alignItems: 'center', gap: 16 }}>
          <AccountSwitcher />
          <div style={{ display: 'flex', gap: 8 }}>
            {ACCOUNTS.map((a) => {
              const s = accountSummaries[a.id];
              const active = a.id === accountId;
              const pnl = s?.daily_pnl;
              const pnlColor = pnl == null ? 'var(--text-muted)' : pnl >= 0 ? 'var(--success)' : '#FF3B30';
              return (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => setAccountId(a.id)}
                  style={{
                    background: active ? 'rgba(0,229,255,0.08)' : 'transparent',
                    border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                    padding: '4px 8px',
                    cursor: 'pointer',
                    fontFamily: 'JetBrains Mono',
                    fontSize: 9,
                    color: 'var(--text-secondary)',
                  }}
                  title={s?.offline ? 'Offline' : `${a.label} equity`}
                >
                  <div style={{ letterSpacing: '0.08em', color: active ? 'var(--primary)' : 'var(--text-muted)' }}>{a.label}</div>
                  <div style={{ color: s?.offline ? 'var(--text-muted)' : 'var(--text-primary)' }}>
                    {s?.offline ? '—' : s?.equity != null ? `$${Number(s.equity).toLocaleString(undefined, { maximumFractionDigits: 0 })}` : '…'}
                  </div>
                  {!s?.offline && pnl != null && (
                    <div style={{ color: pnlColor, fontSize: 8 }}>{pnl >= 0 ? '+' : ''}{pnl.toFixed(0)} today</div>
                  )}
                </button>
              );
            })}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>REGIME</span>
            <span className={`${regimeClass}`} style={{
              fontFamily: 'JetBrains Mono', fontSize: 10, fontWeight: 700,
              letterSpacing: '0.12em', padding: '2px 6px', border: '1px solid',
            }}>
              {regimeLabel}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>LOOPS</span>
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--primary)' }}>{systemStatus.loop_count}</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>LLM $</span>
            <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, color: systemStatus.llm_cost_today > 20 ? '#FF3B30' : 'var(--text-secondary)' }}>
              ${systemStatus.llm_cost_today.toFixed(2)}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            {connected ? <Wifi size={12} color="var(--success)" /> : <WifiOff size={12} color="var(--text-muted)" />}
            <span style={{ fontSize: 10, color: connected ? 'var(--success)' : 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
              {connected ? 'LIVE' : 'OFFLINE'}
            </span>
          </div>
        </div>

        {/* Emergency Halt */}
        <button
          data-testid="emergency-halt-btn"
          onClick={handleEmergencyHalt}
          disabled={halting}
          className="halt-pulse"
          style={{
            background: '#FF3B30',
            color: '#FFFFFF',
            border: 'none',
            padding: '6px 16px',
            fontFamily: 'JetBrains Mono',
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: '0.12em',
            cursor: 'pointer',
            display: 'flex', alignItems: 'center', gap: 6,
            opacity: halting ? 0.7 : 1,
          }}
        >
          <AlertTriangle size={12} />
          {halting ? 'HALTING...' : 'EMERGENCY HALT'}
        </button>
      </header>

      {/* Mobile Stats Row - Only visible on small screens */}
      <div className="flex lg:hidden overflow-x-auto whitespace-nowrap hide-scrollbar" style={{ 
        background: 'var(--surface)', 
        borderBottom: '1px solid var(--border)',
        padding: '8px 16px',
        gap: 16,
        alignItems: 'center'
      }}>
        <AccountSwitcher compact />
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>REGIME</span>
          <span className={`${regimeClass}`} style={{
            fontFamily: 'JetBrains Mono', fontSize: 10, fontWeight: 700,
            letterSpacing: '0.12em', padding: '2px 6px', border: '1px solid',
          }}>
            {regimeLabel}
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>LOOPS</span>
          <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--primary)' }}>{systemStatus.loop_count}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>LLM $</span>
          <span style={{ fontFamily: 'JetBrains Mono', fontSize: 11, color: systemStatus.llm_cost_today > 20 ? '#FF3B30' : 'var(--text-secondary)' }}>
            ${systemStatus.llm_cost_today.toFixed(2)}
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          {connected ? <Wifi size={12} color="var(--success)" /> : <WifiOff size={12} color="var(--text-muted)" />}
          <span style={{ fontSize: 10, color: connected ? 'var(--success)' : 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
            {connected ? 'LIVE' : 'OFFLINE'}
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        {/* Sidebar - Desktop Only */}
        <nav className="hidden md:flex flex-col shrink-0 pt-2" style={{
          width: 200,
          borderRight: '1px solid var(--border)',
          background: 'var(--surface)',
        }}>
          {NAV_ITEMS.map(({ path, icon: Icon, label }) => {
            const isActive = path === '/'
              ? location.pathname === '/'
              : location.pathname.startsWith(path);
            return (
              <NavLink
                key={path}
                to={path}
                data-testid={`nav-${label.toLowerCase().replace(' ', '-')}-link`}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  padding: '10px 16px',
                  textDecoration: 'none',
                  color: isActive ? 'var(--primary)' : 'var(--text-secondary)',
                  borderLeft: isActive ? '2px solid var(--primary)' : '2px solid transparent',
                  background: isActive ? 'rgba(0,229,255,0.05)' : 'transparent',
                  fontSize: 12,
                  fontWeight: isActive ? 600 : 400,
                  letterSpacing: '0.06em',
                  transition: 'all 150ms ease',
                }}
              >
                <Icon size={14} />
                {label}
              </NavLink>
            );
          })}

          {/* System status in sidebar bottom */}
          <div style={{ marginTop: 'auto', padding: '12px 16px', borderTop: '1px solid var(--border)' }}>
            <AccountSwitcher compact />
            <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em', marginTop: 8, marginBottom: 4 }}>
              PAPER FUND
            </div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
              Alpaca Markets
            </div>
          </div>
        </nav>

        {/* Main Content */}
        <main className="flex-1 overflow-auto pb-[60px] md:pb-0" style={{ background: 'var(--bg)' }}>
          {children}
        </main>

        {/* Mobile Bottom Navigation */}
        <nav className="md:hidden fixed bottom-0 left-0 right-0 h-[60px] flex justify-around items-center z-50" style={{
          background: 'var(--surface)',
          borderTop: '1px solid var(--border)',
        }}>
          {NAV_ITEMS.map(({ path, icon: Icon, label }) => {
            const isActive = path === '/'
              ? location.pathname === '/'
              : location.pathname.startsWith(path);
            return (
              <NavLink
                key={path}
                to={path}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '4px',
                  color: isActive ? 'var(--primary)' : 'var(--text-secondary)',
                  textDecoration: 'none',
                  fontSize: '9px',
                  fontWeight: isActive ? 600 : 400,
                  fontFamily: 'JetBrains Mono',
                  letterSpacing: '0.05em',
                  width: '100%',
                  height: '100%',
                }}
              >
                <Icon size={20} />
                <span className="hidden sm:inline-block">{label.split(' ')[0]}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>
    </div>
  );
}
