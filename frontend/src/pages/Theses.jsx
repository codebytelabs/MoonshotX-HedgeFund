import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { RefreshCw } from 'lucide-react';
import { useAccount } from '../context/AccountContext';

function num(v, d = 3) {
  if (v == null || v === '') return null;
  const n = Number(v);
  return Number.isNaN(n) ? null : n.toFixed(d);
}

function FactorChips({ factors }) {
  if (!factors || typeof factors !== 'object') return null;
  const entries = Array.isArray(factors)
    ? factors.map((f, i) => [f.name || f.key || `f${i}`, f.value ?? f.score ?? f])
    : Object.entries(factors);
  if (!entries.length) return null;
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 10 }}>
      {entries.map(([k, v]) => (
        <span
          key={k}
          style={{
            fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.08em',
            padding: '3px 8px', border: '1px solid var(--border)', color: 'var(--text-secondary)',
          }}
        >
          {String(k).toUpperCase()} {num(v, 2) ?? String(v)}
        </span>
      ))}
    </div>
  );
}

function ThesisCard({ item }) {
  const ticker = item.ticker || item.symbol || '—';
  const thesis = item.thesis || item.one_liner || item.summary || item.notes || item.reason || 'No thesis available';
  const composite = item.composite ?? item.composite_score ?? item.score ?? item.confidence;
  const factors = item.factors || item.factor_breakdown || item.scores;
  const compositeNum = Number(composite);
  const compositeLabel = Number.isNaN(compositeNum) ? '—' : (Math.abs(compositeNum) <= 1 ? compositeNum.toFixed(3) : compositeNum.toFixed(1));

  return (
    <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', padding: '16px 18px' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12, marginBottom: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontFamily: 'JetBrains Mono', fontWeight: 700, fontSize: 16 }}>{ticker}</span>
          {item.side && (
            <span style={{
              fontSize: 9, fontFamily: 'JetBrains Mono', letterSpacing: '0.1em',
              padding: '2px 6px', border: '1px solid',
              color: item.side === 'short' ? 'var(--danger)' : 'var(--success)',
              borderColor: item.side === 'short' ? 'rgba(255,59,48,0.3)' : 'rgba(0,255,135,0.3)',
            }}>
              {String(item.side).toUpperCase()}
            </span>
          )}
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: 9, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>COMPOSITE</div>
          <div style={{ fontFamily: 'JetBrains Mono', fontSize: 15, color: 'var(--primary)' }}>{compositeLabel}</div>
        </div>
      </div>
      <div style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.45 }}>{thesis}</div>
      <FactorChips factors={factors} />
    </div>
  );
}

function normalizeTheses(data) {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  if (Array.isArray(data.theses)) return data.theses;
  if (Array.isArray(data.candidates)) return data.candidates;
  if (Array.isArray(data.items)) return data.items;
  return [];
}

export default function Theses() {
  const { apiBase } = useAccount();
  const [theses, setTheses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [source, setSource] = useState('');

  const fetchTheses = useCallback(async () => {
    setLoading(true);
    try {
      const primary = await axios.get(`${apiBase}/fund/theses`).catch(() => null);
      let list = normalizeTheses(primary?.data);
      let src = 'theses';
      if (!list.length) {
        const pipe = await axios.get(`${apiBase}/fund/pipeline/latest`).catch(() => null);
        list = normalizeTheses(pipe?.data);
        src = 'pipeline';
      }
      setTheses(list);
      setSource(list.length ? src : '');
    } catch (e) {
      setTheses([]);
      setSource('');
    }
    setLoading(false);
  }, [apiBase]);

  useEffect(() => {
    fetchTheses();
  }, [fetchTheses]);

  const sorted = [...theses].sort(
    (a, b) => (Number(b.composite ?? b.composite_score ?? b.score) || 0)
      - (Number(a.composite ?? a.composite_score ?? a.score) || 0),
  );

  return (
    <div style={{ padding: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
        <div>
          <h1 style={{ fontFamily: 'JetBrains Mono', fontSize: 20, fontWeight: 700, letterSpacing: '0.08em' }}>
            THESES
          </h1>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
            {loading ? 'Loading…' : `${sorted.length} investment thesis${sorted.length !== 1 ? 'es' : ''}`}
            {source ? ` · source: ${source}` : ''}
          </div>
        </div>
        <button
          onClick={fetchTheses}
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
      </div>

      {loading ? (
        <div style={{ padding: 60, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
          LOADING THESES…
        </div>
      ) : !sorted.length ? (
        <div style={{ padding: 60, textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', fontSize: 12 }}>
          NO THESES YET — RUN FUND RESEARCH PIPELINE
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {sorted.map((item, i) => (
            <ThesisCard key={`${item.ticker || item.symbol || i}-${i}`} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}
