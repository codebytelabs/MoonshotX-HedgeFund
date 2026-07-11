import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import './App.css';
import { AccountProvider } from './context/AccountContext';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Positions from './pages/Positions';
import Allocation from './pages/Allocation';
import Theses from './pages/Theses';
import AgentBrain from './pages/AgentBrain';
import Performance from './pages/Performance';
import Universe from './pages/Universe';
import Settings from './pages/Settings';

function App() {
  return (
    <AccountProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/positions" element={<Positions />} />
            <Route path="/allocation" element={<Allocation />} />
            <Route path="/theses" element={<Theses />} />
            <Route path="/brain" element={<AgentBrain />} />
            <Route path="/performance" element={<Performance />} />
            <Route path="/universe" element={<Universe />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AccountProvider>
  );
}

export default App;
