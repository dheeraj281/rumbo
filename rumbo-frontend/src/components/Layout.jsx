import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { Logo, NavIcon } from './Icons.jsx';

const Item = ({ to, icon, children }) => <NavLink to={to} className="nav-item"><NavIcon name={icon} />{children}</NavLink>;

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const [error, setError] = useState('');
  return (
    <div className="shell">
      <nav aria-label="Main" className="sidebar">
        <div className="sidebar-inner">
          <Link to="/queue" className="brand"><Logo /><span>Rumbo</span></Link>
          <Item to="/queue" icon="queue">Review queue</Item>
          <Item to="/polish" icon="polish">Polish a draft</Item>
          <Item to="/runs" icon="runs">Run history</Item>
          <div className="nav-rule" />
          <Item to="/watchlists" icon="watchlists">Watchlists</Item>
          <Item to="/keyword-lists" icon="keywords">Keyword lists</Item>
          <Item to="/schedules" icon="schedules">Schedules</Item>
          <div className="account">
            <span title={user.email}>{user.name}</span>
            <button type="button" className="btn-quiet" onClick={() => logout().catch((e) => setError(e.message))}>Log out</button>
            {error && <p role="alert" className="error">{error}</p>}
          </div>
        </div>
      </nav>
      <main className="main">{children}</main>
    </div>
  );
}
