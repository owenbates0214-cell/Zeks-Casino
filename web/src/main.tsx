import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { createHttpSource } from './data/httpSource';
import { createMockSource } from './data/mockSource';
import './styles.css';

const apiUrl = import.meta.env.VITE_BOT_API_URL?.trim();
const source = apiUrl ? createHttpSource(apiUrl) : createMockSource();
// Mock data is local, so poll it often to pick up sped-up minutes quickly.
const pollMs = apiUrl ? Number(import.meta.env.VITE_POLL_MS) || 10_000 : 1_000;

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App source={source} pollMs={pollMs} />
  </StrictMode>,
);
