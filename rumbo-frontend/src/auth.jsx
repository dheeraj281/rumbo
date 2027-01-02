import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, setSignedOutHandler } from './api.js';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  // user: undefined while checking, null when signed out
  const [user, setUser] = useState(undefined);
  const [error, setError] = useState(null);

  const check = useCallback(() => {
    setError(null);
    api.me().then((r) => setUser(r.user), (e) => (e.status === 401 ? setUser(null) : setError(e)));
  }, []);

  useEffect(() => {
    setSignedOutHandler(() => setUser(null));
    check();
  }, [check]);

  const value = {
    user, error, check,
    login: async (body) => setUser((await api.login(body)).user),
    register: async (body) => setUser((await api.register(body)).user),
    logout: async () => { await api.logout(); setUser(null); },
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
