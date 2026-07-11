import React, { createContext, useContext, useState, useCallback, useMemo } from 'react';
import {
  ACCOUNTS,
  getStoredAccountId,
  setStoredAccountId,
  getAccountById,
  apiBaseForAccount,
  wsUrlForApiBase,
} from '../lib/accounts';

const AccountContext = createContext(null);

export function AccountProvider({ children }) {
  const [accountId, setAccountIdState] = useState(getStoredAccountId);

  const setAccountId = useCallback((id) => {
    if (!ACCOUNTS.some((a) => a.id === id)) return;
    setStoredAccountId(id);
    setAccountIdState(id);
  }, []);

  const value = useMemo(() => {
    const account = getAccountById(accountId);
    const apiBase = apiBaseForAccount(accountId);
    return {
      accounts: ACCOUNTS,
      accountId,
      account,
      apiBase,
      wsUrl: wsUrlForApiBase(apiBase),
      setAccountId,
    };
  }, [accountId, setAccountId]);

  return (
    <AccountContext.Provider value={value}>
      {children}
    </AccountContext.Provider>
  );
}

export function useAccount() {
  const ctx = useContext(AccountContext);
  if (!ctx) {
    throw new Error('useAccount must be used within AccountProvider');
  }
  return ctx;
}
