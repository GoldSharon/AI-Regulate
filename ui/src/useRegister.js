import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchCases } from './api.js';
import { maxSnapshotAge } from './model.js';

export function useRegister(enabled = true) {
  const [snapshot, setSnapshot] = useState({ cases: null, at: null, loading: true, error: null });
  const [expired, setExpired] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const serial = useRef(0);
  const refresh = useCallback(async () => {
    const ticket = ++serial.current;
    setSnapshot((previous) => ({ ...previous, loading: true }));
    try {
      const cases = await fetchCases();
      if (ticket !== serial.current) return;
      setExpired(false);
      setSnapshot({ cases, at: Date.now(), loading: false, error: null });
    } catch (error) {
      if (ticket === serial.current) setSnapshot((previous) => ({ ...previous, loading: false, error }));
    }
  }, []);
  useEffect(() => {
    if (!enabled) return;
    refresh();
    const offline = () => {
      setOnline(false);
      setExpired(true);
    };
    const reconnect = () => {
      setOnline(true);
      refresh();
    };
    window.addEventListener('offline', offline);
    window.addEventListener('online', reconnect);
    return () => {
      ++serial.current;
      window.removeEventListener('offline', offline);
      window.removeEventListener('online', reconnect);
    };
  }, [enabled, refresh]);
  useEffect(() => {
    if (!snapshot.at) return;
    const timer = setTimeout(() => setExpired(true), Math.max(0, snapshot.at + maxSnapshotAge - Date.now()));
    return () => clearTimeout(timer);
  }, [snapshot.at]);
  const offline = !online || snapshot.error?.kind === 'offline';
  const stale = snapshot.cases !== null && (offline || expired || Boolean(snapshot.error));
  const ready = snapshot.cases !== null && !snapshot.loading && !stale;
  return { ...snapshot, offline, stale, ready, refresh, invalidate: () => setExpired(true) };
}
