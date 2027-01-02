export const Logo = ({ size = 20 }) => (
  <svg width={size} height={size} viewBox="0 0 22 22" aria-hidden="true"><path d="M11 1 L18 20 L11 15.5 L4 20 Z" fill="#ff6719" /></svg>
);

const paths = {
  queue: <path d="M3 4h12M3 9h12M3 14h7" />,
  polish: <path d="M11.5 3.5l3 3L6 15H3v-3z" />,
  runs: <><path d="M9 5v4l3 2" /><circle cx="9" cy="9" r="6.5" /></>,
  watchlists: <><circle cx="7" cy="6" r="2.8" /><path d="M2 15c.4-3 2.3-4.5 5-4.5s4.6 1.5 5 4.5M12 3.5a2.7 2.7 0 0 1 0 5M13.5 10.8c1.5.6 2.3 2 2.5 4.2" /></>,
  keywords: <><path d="M3 3h6l6.5 6.5-6 6L3 9z" /><path d="M6.2 6.2h.01" /></>,
  schedules: <><rect x="2.5" y="3.5" width="13" height="12" rx="1.5" /><path d="M2.5 7.5h13M6 2v3M12 2v3" /></>,
};

export const NavIcon = ({ name }) => (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>
);

export const Cross = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M2 2l8 8M10 2l-8 8" /></svg>
);
