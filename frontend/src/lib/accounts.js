/** MoonshotX HedgeFund account endpoints — both on nginx :8889 (path-based) on VM4. */

const STORAGE_KEY = 'moonshotx_active_account';

function pageOrigin() {
  if (typeof window === 'undefined') return 'http://localhost:8889';
  return window.location.origin;
}

function apiFromPath(path) {
  return `${pageOrigin()}${path}`;
}

function apiFromPort(port) {
  const proto = typeof window !== 'undefined' ? window.location.protocol : 'http:';
  return `${proto}//${originHost()}:${port}/api`;
}

function originHost() {
  if (typeof window === 'undefined') return 'localhost';
  return window.location.hostname;
}

export const ACCOUNTS = [
  {
    id: 'account2',
    label: 'Account 2',
    subtitle: '~$5K paper fund',
    apiUrl: process.env.REACT_APP_API_ACCOUNT2 || apiFromPath('/api'),
  },
  {
    id: 'account3',
    label: 'Account 3',
    subtitle: '~$3K paper fund',
    // Same host/port as UI — nginx proxies /api-account3/ → backend 8003 (no EC2 port 8891 needed)
    apiUrl: process.env.REACT_APP_API_ACCOUNT3 || apiFromPath('/api-account3'),
  },
];

export function getStoredAccountId() {
  if (typeof window === 'undefined') return ACCOUNTS[0].id;
  const saved = localStorage.getItem(STORAGE_KEY);
  return ACCOUNTS.some((a) => a.id === saved) ? saved : ACCOUNTS[0].id;
}

export function setStoredAccountId(id) {
  localStorage.setItem(STORAGE_KEY, id);
}

export function getAccountById(id) {
  return ACCOUNTS.find((a) => a.id === id) || ACCOUNTS[0];
}

export function apiBaseForAccount(id) {
  return getAccountById(id).apiUrl;
}

export function wsUrlForApiBase(apiBase) {
  const root = apiBase.replace(/\/api-account3\/?$/, '').replace(/\/api\/?$/, '');
  const wsPath = apiBase.includes('/api-account3') ? '/ws-account3' : '/ws';
  return root.replace(/^https/, 'wss').replace(/^http/, 'ws') + wsPath;
}
