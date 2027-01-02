import { useState } from 'react';
import { useAuth } from '../auth.jsx';
import { AuthPage, Field, isEmail, PasswordField } from '../components/AuthPage.jsx';
import { useTitle } from '../components/ui.jsx';
import { parseHandle } from '../lib/text.js';

const Step = ({ n, title, children }) => <li><span className="step-number">{n}</span><div><h3>{title}</h3><p>{children}</p></div></li>;

export default function Register() {
  useTitle('Create account');
  const { register } = useAuth();
  const [form, setForm] = useState({ name: '', email: '', password: '', substack: '' });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const bind = (k) => ({ value: form[k], onChange: (e) => { setForm({ ...form, [k]: e.target.value }); setErrors({ ...errors, [k]: '', form: '' }); } });

  async function submit(e) {
    e.preventDefault();
    const found = {};
    const handle = form.substack.trim() ? parseHandle(form.substack)?.handle.toLowerCase() : null;
    if (!form.name.trim()) found.name = 'Enter your name.';
    if (!isEmail(form.email)) found.email = 'Enter an email address like name@example.com.';
    if (form.password.length < 15) found.password = 'Use at least 15 characters.';
    if (form.substack.trim() && !/^[a-z0-9-]+$/.test(handle ?? '')) found.substack = 'Enter an address like yourname.substack.com.';
    if (Object.keys(found).length) return setErrors(found);
    setBusy(true);
    try {
      await register({ name: form.name.trim(), email: form.email.trim(), password: form.password, ...(handle && { substack_handle: handle }) });
    } catch (err) {
      const { substack_handle, ...fields } = err.fields;
      if (err.status === 409) setErrors({ email: 'This email already has an account. Log in instead.' });
      else if (Object.keys(err.fields).length) setErrors({ ...fields, substack: substack_handle });
      else setErrors({ form: err.message });
      setBusy(false);
    }
  }

  return (
    <AuthPage question="Have an account?" to="/login" link="Log in">
      <main className="register">
        <div className="register-form"><div>
          <h1>Create your account</h1>
          <form onSubmit={submit} noValidate>
            {errors.form && <p role="alert" className="alert">{errors.form}</p>}
            <Field id="name" label="Name" type="text" autoComplete="name" {...bind('name')} error={errors.name} />
            <Field id="email" label="Email" type="email" autoComplete="email" {...bind('email')} error={errors.email} />
            <PasswordField autoComplete="new-password" {...bind('password')} error={errors.password} hint="Use 15 characters or more. A short phrase works well." />
            <Field id="substack" label="Your Substack address (optional)" type="text" autoComplete="url" autoCapitalize="none" {...bind('substack')} error={errors.substack} hint="Rumbo learns your voice from your published posts." />
            <button type="submit" className="auth-submit" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</button>
          </form>
        </div></div>
        <aside aria-label="What happens next" className="register-next"><div>
          <h2>What happens next</h2>
          <ol>
            <Step n={1} title="Rumbo learns how you write">It reads your published posts and builds a voice profile.</Step>
            <Step n={2} title="You choose what to watch">Add writers, publications and keywords you care about.</Step>
            <Step n={3} title="Your first drafts arrive">Notes and replies wait in your review queue until you approve them.</Step>
          </ol>
          <p className="register-promise">Rumbo never posts for you.</p>
        </div></aside>
      </main>
    </AuthPage>
  );
}
