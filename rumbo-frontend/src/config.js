// The time zone your backend's scheduler runs in. Shown next to schedule times.
export const TIME_ZONE = 'Asia/Kolkata';

// Your API sends times with no time zone, such as "2026-01-01T09:00:00".
// false: they are already in TIME_ZONE. true: they are UTC and need converting.
// If "Created" or "Last run" times look 5 hours 30 minutes early, change this to true.
export const API_TIMES_ARE_UTC = false;
