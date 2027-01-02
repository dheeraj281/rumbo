import { useCallback, useEffect, useState } from 'react';

// Loads data for a page and ignores answers that arrive after the page has moved on.
export function useLoad(load, deps) {
  const [state, setState] = useState({ data: null, error: null });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let current = true;
    setState({ data: null, error: null });
    load().then(
      (data) => current && setState({ data, error: null }),
      (error) => current && setState({ data: null, error }),
    );
    return () => { current = false; };
  }, [...deps, round]);
  const setData = useCallback((fn) => setState((s) => ({ ...s, data: typeof fn === 'function' ? fn(s.data) : fn })), []);
  return { ...state, setData, reload: () => setRound((r) => r + 1) };
}
