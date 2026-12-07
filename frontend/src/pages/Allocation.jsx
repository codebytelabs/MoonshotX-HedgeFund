import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { RefreshCw, Check } from 'lucide-react';
import { useAccount } from '../context/AccountContext';

function pct(v) {
  if (v == null || v === '') return '—';
  const n = Number(v);
  if (Number.isNaN(n)) return '—';
  const display = Math.abs(n) <= 1 ? n * 100 : n;
  return `${display.toFixed(1)}%`;
}

function num(v, d = 3) {
  if (v == null || v === '') return '—';
  const n = Number(v);
  return Number.isNaN(n) ? '—' : n.toFixed(d);
}

function ScoreBar({ value, color = 'var(--primary)' }) {
  const raw = Number(value);
  if (Number.isNaN(raw)) return <span style={{ color: 'var(--text-muted)' }}>—</span>;
  const frac = Math.abs(raw) <= 1 ? raw : raw / 100;
  const w = Math.max(0, Math.min(100, frac * 100));
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{ flex: 1, height: 3, background: 'var(--border)', borderRadius: 1, maxWidth: 80 }}>
        <div style={{ height: '100%', width: `${w}%`, background: color, borderRadius: 1 }} />
      </div>
      <span style={{ fontSize: 11, fontFamily: 'JetBrains Mono', color: 'var(--text-secondary)', minWidth: 36 }}>
        {num(raw <= 1 ? raw : raw / 100)}
      </span>
    </div>
  );
}

export default function Allocation() {
  const { apiBase } = useAccount();
  const [allocation, setAllocation] = useState(null);
  const [pipeline, setPipeline] = useState(null);
  const [loading, setLoading] = useState(true);
  const [approving, setApproving] = useState(false);
  const [message, setMessage] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setMessage('');
    try {
      const [allocRes, pipeRes] = await Promise.allSettled([
        axios.get(`${apiBase}/fund/allocation`),
        axios.get(`${apiBase}/fund/pipeline/latest`),
      ]);
      setAllocation(allocRes.status === 'fulfilled' ? allocRes.value.data : null);
      setPipeline(pipeRes.status === 'fulfilled' ? pipeRes.value.data : null);
    } catch (e) {
      setMessage('Failed to load allocation data');
    }
    setLoading(false);
  }, [apiBase]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleApprove = async () => {
    if (!window.confirm('Rebalance live broker book to these weights? Sells extras, then buys targets.')) return;
    setApproving(true);
    setMessage('');
    try {
      const runId =
        allocation?.allocation?.run_id ||
        allocation?.run_id ||
        pipeline?.run?.run_id ||
        pipeline?.run_id;
      if (!runId) {
        setMessage('No run_id — run pipeline first');
        setApproving(false);
        return;
      }
      const r = await axios.post(`${apiBase}/fund/allocation/approve`, { run_id: runId, execute: true });
      const ex = r?.data?.execution;
      const n = ex?.orders_executed ?? 0;
      setMessage(
        ex?.status === 'queued_market_closed'
          ? 'Approved — queued until market open'
          : ex?.status === 'halted'
            ? 'Approved — execution blocked (halted)'
            : `Executed: ${n} order(s) · ${ex?.status || 'done'}`,
      );
      await fetchData();
    } catch (e) {
      setMessage(e?.response?.data?.detail || e?.message || 'Approve failed');
    }
    setApproving(false);
  };

  const allocDoc = allocation?.allocation || allocation || {};
  const rawWeights = allocDoc.proposed_weights || allocDoc.weights || allocation?.positions || pipeline?.run?.allocation || {};
  const weights = Array.isArray(rawWeights)
    ? rawWeights
    : Object.entries(rawWeights || {}).map(([ticker, weight]) => ({ ticker, weight, symbol: ticker }));
  const weightSum = weights.reduce((s, w) => s + Number(w.weight ?? w.pct ?? 0), 0);
  const cashPct = allocDoc.cash_pct ?? allocDoc.cash_percent ?? allocDoc.cash ?? Math.max(0, 1 - weightSum);
  const status = allocDoc.status || allocDoc.approval_status || pipeline?.run?.status || '—';
  const scores = pipeline?.run?.shortlist
    || pipeline?.composite_scores
    || pipeline?.candidates
    || pipeline?.scores
    || allocation?.composite_scores
    || [];

  return (
    <div style={{ padding: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
        <div>
          <h1 style={{ fontFamily: 'JetBrains Mono', fontSize: 20, fontWeight: 700, letterSpacing: '0.08em' }}>
            ALLOCATION
          </h1>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
            Multi-sleeve weights (Core · Value · Disrupt · Darkhorse) · force rebalance override
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <button
            onClick={fetchData}
            disabled={loading}
            style={{
              background: 'transparent', border: '1px solid var(--border)', color: 'var(--text-muted)',
              padding: '6px 12px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6,
              fontSize: 11, fontFamily: 'JetBrains Mono',
            }}
          >
            <RefreshCw size={12} className={loading ? 'agent-running' : ''} />
            REFRESH
          </button>
          <button
            onClick={handleApprove}
            disabled={approving || loading || !weights.length}
            style={{
              background: 'rgba(0,229,255,0.1)',
              border: '1px solid var(--border-active)',
              color: 'var(--primary)',
              padding: '6px 16px',
              cursor: approving || !weights.length ? 'not-allowed' : 'pointer',
              display: 'flex', alignItems: 'center', gap: 6,
              fontFamily: 'JetBrains Mono', fontSize: 11, fontWeight: 700, letterSpacing: '0.1em',
              opacity: approving || !weights.length ? 0.5 : 1,
            }}
          >
            <Check size={12} />
            {approving ? 'EXECUTING…' : 'REBALANCE NOW'}
          </button>
        </div>
      </div>

      {message && (
        <div style={{
          marginBottom: 16, padding: '10px 14px',
          border: '1px solid var(--border)', background: 'var(--surface)',
          fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--text-secondary)',
        }}>
          {message}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
        {[
          { label: 'CASH %', value: pct(cashPct) },
          { label: 'POSITIONS', value: String(weights.length) },
          { label: 'STATUS', value: String(status).toUpperCase() },
          { label: 'PIPELINE', value: pipeline?.run_id || pipeline?.id || (scores.length ? `${scores.length} names` : '—') },
        ].map(({ label, value }) => (
          <div key={label} style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: '14px 18px' }}>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.15em', marginBottom: 6 }}>{label}</div>
            <div style={{ fontSize: 18, fontFamily: 'JetBrains Mono', fontWeight: 300, color: 'var(--text-primary)' }}>{value}</div>
          </div>
        ))}
      </div>

      <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', marginBottom: 20 }}>
        <div style={{
          padding: '12px 16px', borderBottom: '1px solid var(--border)',
          fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)',
        }}>
          PROPOSED WEIGHTS
        </div>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
            LOADING…
          </div>
        ) : !weights.length ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
            NO PROPOSED ALLOCATION — RUN FUND PIPELINE
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  {['TICKER', 'WEIGHT', 'COMPOSITE', 'SIDE', 'NOTES'].map((h) => (
                    <th key={h} style={{
                      textAlign: 'left', padding: '10px 16px', fontSize: 10,
                      fontFamily: 'JetBrains Mono', letterSpacing: '0.12em',
                      color: 'var(--text-muted)', borderBottom: '1px solid var(--border)', fontWeight: 600,
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {weights.map((row, i) => {
                  const ticker = row.ticker || row.symbol || '—';
                  const weight = row.weight ?? row.target_weight ?? row.pct;
                  const composite = row.composite ?? row.composite_score ?? row.score;
                  return (
                    <tr key={`${ticker}-${i}`} style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontWeight: 700, fontSize: 13 }}>{ticker}</td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 13, color: 'var(--primary)' }}>{pct(weight)}</td>
                      <td style={{ padding: '12px 16px' }}><ScoreBar value={composite} /></td>
                      <td style={{ padding: '12px 16px', fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--text-secondary)' }}>
                        {(row.side || 'long').toUpperCase()}
                      </td>
                      <td style={{ padding: '12px 16px', fontSize: 11, color: 'var(--text-muted)', maxWidth: 280 }}>
                        {row.notes || row.thesis || row.reason || '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div style={{ background: 'var(--surface)', border: '1px solid var(--border)' }}>
        <div style={{
          padding: '12px 16px', borderBottom: '1px solid var(--border)',
          fontFamily: 'JetBrains Mono', fontSize: 11, letterSpacing: '0.12em', color: 'var(--text-muted)',
        }}>
          COMPOSITE SCORES {pipeline?.as_of || pipeline?.timestamp ? `· ${pipeline.as_of || pipeline.timestamp}` : ''}
        </div>
        {!scores.length ? (
          <div style={{ padding: 32, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
            NO PIPELINE SCORES
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  {['#', 'TICKER', 'COMPOSITE', 'FACTORS'].map((h) => (
                    <th key={h} style={{
                      textAlign: 'left', padding: '10px 16px', fontSize: 10,
                      fontFamily: 'JetBrains Mono', letterSpacing: '0.12em',
                      color: 'var(--text-muted)', borderBottom: '1px solid var(--border)', fontWeight: 600,
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...scores]
                  .sort((a, b) => (Number(b.composite ?? b.composite_score ?? b.score) || 0) - (Number(a.composite ?? a.composite_score ?? a.score) || 0))
                  .map((row, i) => {
                    const ticker = row.ticker || row.symbol || '—';
                    const composite = row.composite ?? row.composite_score ?? row.score;
                    const factors = row.factors || row.factor_breakdown || row.scores;
                    const factorStr = factors && typeof factors === 'object' && !Array.isArray(factors)
                      ? Object.entries(factors).map(([k, v]) => `${k}:${num(v, 2)}`).join(' · ')
                      : '—';
                    return (
                      <tr key={`${ticker}-s-${i}`} style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                        <td style={{ padding: '10px 16px', fontFamily: 'JetBrains Mono', fontSize: 11, color: 'var(--text-muted)' }}>{i + 1}</td>
                        <td style={{ padding: '10px 16px', fontFamily: 'JetBrains Mono', fontWeight: 700, fontSize: 13 }}>{ticker}</td>
                        <td style={{ padding: '10px 16px' }}><ScoreBar value={composite} /></td>
                        <td style={{ padding: '10px 16px', fontSize: 10, fontFamily: 'JetBrains Mono', color: 'var(--text-muted)' }}>{factorStr}</td>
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
