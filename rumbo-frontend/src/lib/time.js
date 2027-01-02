import { API_TIMES_ARE_UTC, TIME_ZONE } from '../config.js';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

// A "wall" date holds TIME_ZONE's clock time in its UTC fields, so the viewer's own time zone never matters.
export function toWall(instant) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
    timeZone: TIME_ZONE, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric',
  }).formatToParts(instant).map((x) => [x.type, Number(x.value)]));
  return new Date(Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second));
}

export function parseTime(value, naiveIsUtc = API_TIMES_ARE_UTC) {
  if (!value) return null;
  const iso = String(value).trim().replace(' ', 'T');
  const zoned = /(Z|[+-]\d\d:?\d\d)$/i.test(iso);
  const d = new Date(zoned ? iso : iso + 'Z');
  if (Number.isNaN(d.getTime())) return null;
  return zoned || naiveIsUtc ? toWall(d) : d;
}

export const clock = (h, m) => `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}`;
const wallClock = (d) => clock(d.getUTCHours(), d.getUTCMinutes());

// "Today, 7:03 am", "Yesterday, 9:41 pm" or "27 Dec, 8:20 pm"
export function when(value, now = toWall(new Date())) {
  const d = parseTime(value);
  if (!d) return '';
  const day = (x) => Math.floor(x.getTime() / 864e5);
  const ago = day(now) - day(d);
  const year = d.getUTCFullYear() === now.getUTCFullYear() ? '' : ` ${d.getUTCFullYear()}`;
  const date = ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}${year}`;
  return `${date}, ${wallClock(d)}`;
}

// "Fri 1 Jan, 7:00 am"
export function nextRun(wall) {
  return `${DAYS[(wall.getUTCDay() + 6) % 7]} ${wall.getUTCDate()} ${MONTHS[wall.getUTCMonth()]}, ${wallClock(wall)}`;
}
