import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from './auth.jsx';
import Layout from './components/Layout.jsx';
import { Failed, Loading } from './components/ui.jsx';
import KeywordLists from './pages/KeywordLists.jsx';
import Login from './pages/Login.jsx';
import Polish from './pages/Polish.jsx';
import Queue from './pages/Queue.jsx';
import Register from './pages/Register.jsx';
import Runs from './pages/Runs.jsx';
import ScheduleForm from './pages/ScheduleForm.jsx';
import Schedules from './pages/Schedules.jsx';
import Watchlists from './pages/Watchlists.jsx';

function SignedIn() {
  const { user } = useAuth();
  const from = useLocation();
  return user ? <Layout><Outlet /></Layout> : <Navigate to="/login" replace state={{ from }} />;
}

function SignedOut() {
  const { user } = useAuth();
  const { state } = useLocation();
  return user ? <Navigate to={state?.from ?? '/queue'} replace /> : <Outlet />;
}

export default function App() {
  const { user, error, check } = useAuth();
  if (error) return <Failed error={error} retry={check} />;
  if (user === undefined) return <Loading />;
  return (
    <Routes>
      <Route element={<SignedOut />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
      </Route>
      <Route element={<SignedIn />}>
        <Route path="/queue" element={<Queue />} />
        <Route path="/polish" element={<Polish />} />
        <Route path="/runs" element={<Runs />} />
        <Route path="/watchlists/new" element={<Watchlists isNew />} />
        <Route path="/watchlists/:id?" element={<Watchlists />} />
        <Route path="/keyword-lists/new" element={<KeywordLists isNew />} />
        <Route path="/keyword-lists/:id?" element={<KeywordLists />} />
        <Route path="/schedules" element={<Schedules />} />
        <Route path="/schedules/new" element={<ScheduleForm key="new" />} />
        <Route path="/schedules/:id/edit" element={<ScheduleForm key="edit" />} />
        <Route path="*" element={<Navigate to="/queue" replace />} />
      </Route>
    </Routes>
  );
}
