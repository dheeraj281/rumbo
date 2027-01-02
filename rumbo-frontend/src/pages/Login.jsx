import { useState } from 'react';
import { useAuth } from '../auth.jsx';
import { AuthPage, Field, isEmail, PasswordField } from '../components/AuthPage.jsx';
import { useTitle } from '../components/ui.jsx';

export default function Login() {
  useTitle('Log in');
  const { login } = useAuth();
  const [form, setForm] = useState({ email: '', password: '', remember_me: false });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (k, v) => { setForm({ ...form, [k]: v }); setErrors({}); };

  async function submit(e) {
    e.preventDefault();
    const found = {};
    if (!isEmail(form.email)) found.email = 'Enter an email address like name@example.com.';
    if (!form.password) found.password = 'Enter your password.';
    if (Object.keys(found).length) return setErrors(found);
    setBusy(true);
    try {
      await login({ ...form, email: form.email.trim() });
    } catch (err) {
      setErrors(err.status === 401 ? { form: 'Email or password is incorrect. Try again.' } : { ...err.fields, form: err.message });
      setBusy(false);
    }
  }

  return (
    <AuthPage question="New to Rumbo?" to="/register" link="Create account">
      <main className="login">
        <div className="login-box">
          <h1>Log in</h1>
          <p className="auth-intro">Your drafts are in the review queue.</p>
          <form onSubmit={submit} noValidate>
            {errors.form && <p role="alert" className="alert">{errors.form}</p>}
            <Field id="email" label="Email" type="email" autoComplete="email" value={form.email} onChange={(e) => set('email', e.target.value)} error={errors.email} />
            <PasswordField autoComplete="current-password" value={form.password} onChange={(e) => set('password', e.target.value)} error={errors.password} />
            <label className="check"><input type="checkbox" checked={form.remember_me} onChange={(e) => set('remember_me', e.target.checked)} />Keep me logged in on this device</label>
            <button type="submit" className="auth-submit" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
          </form>
        </div>
      </main>
    </AuthPage>
  );
}
