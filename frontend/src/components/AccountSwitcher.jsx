import React from 'react';
import { useAccount } from '../context/AccountContext';
import { ChevronDown } from 'lucide-react';

export default function AccountSwitcher({ compact = false }) {
  const { accounts, accountId, account, setAccountId } = useAccount();

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      {!compact && (
        <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', letterSpacing: '0.1em' }}>
          ACCOUNT
        </span>
      )}
      <div style={{ position: 'relative' }}>
        <select
          value={accountId}
          onChange={(e) => setAccountId(e.target.value)}
          aria-label="Select fund account"
          style={{
            appearance: 'none',
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            color: 'var(--primary)',
            fontFamily: 'JetBrains Mono',
            fontSize: 11,
            fontWeight: 600,
            padding: compact ? '4px 28px 4px 10px' : '6px 32px 6px 12px',
            cursor: 'pointer',
            letterSpacing: '0.06em',
          }}
        >
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.label} ({a.subtitle})
            </option>
          ))}
        </select>
        <ChevronDown
          size={12}
          style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none', color: 'var(--text-muted)' }}
        />
      </div>
      {!compact && (
        <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
          {account.subtitle}
        </span>
      )}
    </div>
  );
}
