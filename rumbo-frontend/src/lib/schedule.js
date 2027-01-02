import { clock, DAYS, toWall } from './time.js';

const LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const DAY_KEYS = DAYS.map((d) => d.toLowerCase());

export const joinWords = (a, word = 'and') => (a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} ${word} ${a.at(-1)}`);

const hm = (t) => (t || '00:00').split(':').map(Number);
const inOrder = (days) => DAY_KEYS.filter((d) => days.includes(d));

// Turns a saved cron value back into the choices on the form. Anything unusual opens as "Custom".
export function fromCron(cron = '') {
  const custom = { repeat: 'custom', days: [], time: '07:00', cron };
  const m = cron.trim().match(/^(\d{1,2}) (\d{1,2}) \* \* (\S+)$/);
  if (!m || Number(m[1]) > 59 || Number(m[2]) > 23) return custom;
  const base = { days: [], time: `${m[2].padStart(2, '0')}:${m[1].padStart(2, '0')}`, cron: '' };
  const dow = m[3].toLowerCase();
  if (dow === '*') return { ...base, repeat: 'daily' };
  if (dow === 'mon-fri') return { ...base, repeat: 'weekdays' };
  const days = dow.split(',');
  // Numbered days are left alone: APScheduler and standard cron count them differently.
  return days.every((d) => DAY_KEYS.includes(d)) ? { ...base, repeat: 'chosen', days: inOrder(days) } : custom;
}

export function toCron({ repeat, days, time, cron }) {
  if (repeat === 'custom') return cron.trim();
  const [h, m] = hm(time);
  return `${m} ${h} * * ${repeat === 'daily' ? '*' : repeat === 'weekdays' ? 'mon-fri' : inOrder(days).join(',') || '?'}`;
}

export function describe({ repeat, days, time }) {
  if (repeat === 'custom') return 'On a custom schedule';
  const at = ` at ${clock(...hm(time))}`;
  if (repeat === 'daily') return `Every day${at}`;
  if (repeat === 'weekdays') return `Monday to Friday${at}`;
  return (days.length ? `Every ${joinWords(inOrder(days).map((d) => LONG[DAY_KEYS.indexOf(d)]))}` : 'On the days you choose') + at;
}

export function upcoming({ repeat, days, time }, count, now = toWall(new Date())) {
  if (repeat === 'custom' || !time) return [];
  const [h, m] = hm(time);
  const out = [];
  for (let i = 0; i < 15 && out.length < count; i++) {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + i, h, m));
    const wd = (d.getUTCDay() + 6) % 7;
    if (d > now && (repeat === 'daily' || (repeat === 'weekdays' ? wd < 5 : days.includes(DAY_KEYS[wd])))) out.push(d);
  }
  return out;
}
